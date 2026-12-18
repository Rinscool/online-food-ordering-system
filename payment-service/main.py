"""Payment Service - dich vu thanh toan (port 3003).

Nhan tao giao dich tu Order Service, tao URL thanh toan:
- Co du VNPAY_TMN_CODE + VNPAY_HASH_SECRET trong env -> dung VNPAY
  sandbox that (ky HMAC-SHA512 theo dung spec VNPAY).
- Chua co credentials -> chay MOCK: payment_url tro ve
  POST /api/v1/payments/mock-pay/{transaction_id} de demo.

Sau khi thanh toan xong: cap nhat don hang -> PAID, tao shipment o
Delivery Service, gui mail qua Notification Service.
"""

import hashlib
import hmac
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import quote_plus

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import DateTime, Enum, Numeric, String, Text, create_engine, select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

# ---------------------------------------------------------------------------
# Cau hinh (tat ca tu env, KHONG hardcode secret hay URL)
# ---------------------------------------------------------------------------
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "root")
DB_NAME = os.getenv("DB_NAME", "payment_db")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4",
)

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY") or None
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://order-service:3002").rstrip("/")
DELIVERY_SERVICE_URL = os.getenv("DELIVERY_SERVICE_URL", "http://delivery-service:3004").rstrip("/")
NOTIFICATION_SERVICE_URL = os.getenv("NOTIFICATION_SERVICE_URL", "http://notification-service:3005").rstrip("/")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")

VNPAY_TMN_CODE = os.getenv("VNPAY_TMN_CODE", "").strip()
VNPAY_HASH_SECRET = os.getenv("VNPAY_HASH_SECRET", "").strip()
VNPAY_URL = os.getenv("VNPAY_URL", "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html").rstrip("/")
VNPAY_RETURN_URL = os.getenv(
    "VNPAY_RETURN_URL", "http://localhost:8000/api/v1/payments/vnpay-return"
)

# Dung VNPAY that chi khi co du ma TMN + secret; khong thi chay MOCK.
USE_VNPAY = bool(VNPAY_TMN_CODE and VNPAY_HASH_SECRET)


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def gio_viet_nam() -> datetime:
    """VNPAY yeu cau vnp_CreateDate theo gio GMT+7; container chay UTC nen
    khong dung datetime.now() (lech 7 tieng -> VNPAY bao giao dich het han)."""
    return datetime.now(timezone(timedelta(hours=7)))


# ---------------------------------------------------------------------------
# Database (SQLAlchemy, giong pattern payment-service giua ky)
# ---------------------------------------------------------------------------
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 0), nullable=False)
    method: Mapped[str] = mapped_column(
        Enum("VNPAY", "MOCK", name="pay_method"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        Enum("PENDING", "SUCCESS", "FAILED", name="tx_status"), nullable=False
    )
    vnpay_txn_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    provider_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 3 cot phu (ngoai bang hop dong): can de mock-pay/return/ipn goi tiep
    # delivery + notify vi luc do khong con thong tin don hang trong tay.
    restaurant_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    delivery_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )


def init_db() -> None:
    Base.metadata.create_all(engine)


try:
    init_db()
except Exception as e:
    # DB chua chay thi service van khoi dong, loi se bao 503 khi goi API.
    print(f"[Payment] canh bao: khong tao duoc bang ({e})")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# App + tra loi dung 1 dang {"code": ..., "message": ...}
# ---------------------------------------------------------------------------
app = FastAPI(title="Payment Service")
Instrumentator().instrument(app).expose(app)


@app.exception_handler(HTTPException)
async def http_exc_handler(_req, exc: HTTPException):
    body = exc.detail if isinstance(exc.detail, dict) else {"code": "ERROR", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=body)


@app.exception_handler(RequestValidationError)
async def validation_exc_handler(_req, exc: RequestValidationError):
    errors = exc.errors()
    message = errors[0]["msg"] if errors else "Du lieu khong hop le"
    return JSONResponse(status_code=422, content={"code": "VALIDATION_ERROR", "message": message})


@app.exception_handler(OperationalError)
async def db_exc_handler(_req, _exc: OperationalError):
    return JSONResponse(
        status_code=503,
        content={"code": "DATABASE_UNAVAILABLE", "message": "Khong ket noi duoc database"},
    )


def loi(status: int, code: str, message: str):
    raise HTTPException(status, {"code": code, "message": message})


def require_internal_key(x_internal_key: str | None = Header(default=None)) -> None:
    """Kiem tra key noi bo khi da cau hinh (pattern giong otp-service)."""
    if INTERNAL_API_KEY and not (
        x_internal_key and hmac.compare_digest(x_internal_key, INTERNAL_API_KEY)
    ):
        loi(401, "UNAUTHORIZED", "Internal key khong hop le")


class Actor:
    def __init__(self, uid: str, role: str | None):
        self.uid, self.role = uid, role


def lay_actor(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    x_user_role: str | None = Header(default=None, alias="X-User-Role"),
) -> Actor:
    """Nguoi goi do gateway gan sau khi verify JWT; thieu header -> 401."""
    if not x_user_id:
        loi(401, "UNAUTHORIZED", "Thieu X-User-Id (goi qua gateway)")
    return Actor(x_user_id, x_user_role)


def kiem_tra_chu_giao_dich(tx: Transaction, a: Actor) -> None:
    """Chi chu giao dich hoac ADMIN duoc xem / thanh toan giao dich."""
    if a.role != "ADMIN" and tx.user_id != a.uid:
        loi(403, "FORBIDDEN", "Ban khong co quyen voi giao dich nay")


def lay_user_id(x_user_id: str | None = Header(default=None, alias="X-User-Id")) -> str:
    """User id do gateway gan sau khi verify JWT."""
    if not x_user_id:
        loi(401, "UNAUTHORIZED", "Thieu X-User-Id (goi qua gateway)")
    return x_user_id


# ---------------------------------------------------------------------------
# Goi service khac (timeout 5s, loi ket noi -> 503, khong crash)
# ---------------------------------------------------------------------------
class UpstreamError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message
        super().__init__(f"{status} {code} {message}")


def goi_service(method: str, url: str, json_data: dict | None = None) -> dict:
    try:
        r = httpx.request(
            method,
            url,
            headers={"x-internal-key": INTERNAL_API_KEY or ""},
            json=json_data,
            timeout=5.0,
        )
    except httpx.HTTPError as e:
        raise UpstreamError(503, "SERVICE_UNAVAILABLE", f"Khong goi duoc {url}: {e.__class__.__name__}")
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.status_code >= 400:
        raise UpstreamError(
            r.status_code,
            body.get("code", "UPSTREAM_ERROR"),
            body.get("message") or f"Upstream HTTP {r.status_code}",
        )
    return body


# ---------------------------------------------------------------------------
# VNPAY (theo spec: sort param, hash data = key=quote_plus(value) noi bang &,
# ky HMAC-SHA512; verify thi bo vnp_SecureHash / vnp_SecureHashType ra)
# ---------------------------------------------------------------------------
def _ky_vnpay(params: dict) -> str:
    hash_data = "&".join(
        f"{k}={quote_plus(str(v))}" for k, v in sorted(params.items())
    )
    return hmac.new(
        VNPAY_HASH_SECRET.encode(), hash_data.encode(), hashlib.sha512
    ).hexdigest()


def _url_thanh_toan_vnpay(tx: Transaction) -> str:
    params = {
        "vnp_Version": "2.1.0",
        "vnp_Command": "pay",
        "vnp_TmnCode": VNPAY_TMN_CODE,
        "vnp_Amount": str(int(tx.amount) * 100),
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": tx.vnpay_txn_ref,
        "vnp_OrderInfo": f"Thanh toan don hang {tx.order_id}",
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_ReturnUrl": VNPAY_RETURN_URL,
        "vnp_IpAddr": "127.0.0.1",
        "vnp_CreateDate": gio_viet_nam().strftime("%Y%m%d%H%M%S"),
        "vnp_ExpireDate": (gio_viet_nam() + timedelta(minutes=15)).strftime("%Y%m%d%H%M%S"),
    }
    query = "&".join(
        f"{k}={quote_plus(str(v))}" for k, v in sorted(params.items())
    )
    return f"{VNPAY_URL}?{query}&vnp_SecureHash={_ky_vnpay(params)}"


def _kiem_tra_chu_ky_vnpay(params: dict) -> bool:
    params = dict(params)
    nhan_duoc = params.pop("vnp_SecureHash", None)
    params.pop("vnp_SecureHashType", None)
    if not nhan_duoc:
        return False
    return hmac.compare_digest(nhan_duoc, _ky_vnpay(params))


def _doc_so_nguyen(raw: str | None) -> int | None:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Hoan tat thanh toan: SUCCESS roi goi order -> PAID, tao shipment, gui mail.
# Cac buoc goi service khac chi log loi, khong lam fail giao dich.
# ---------------------------------------------------------------------------
def _cap_nhat_don_paid(order_id: str) -> None:
    try:
        goi_service(
            "PUT",
            f"{ORDER_SERVICE_URL}/internal/orders/{order_id}/status",
            {"status": "PAID"},
        )
    except UpstreamError as e:
        print(f"[Payment] khong cap nhat duoc don {order_id} -> PAID: {e.status} {e.message}")


def _tao_shipment(tx: Transaction):
    if not tx.restaurant_id or not tx.delivery_address:
        print("[Payment] thieu restaurant_id/delivery_address, bo qua tao shipment")
        return None
    try:
        res = goi_service(
            "POST",
            f"{DELIVERY_SERVICE_URL}/internal/deliveries",
            {
                "order_id": tx.order_id,
                "restaurant_id": tx.restaurant_id,
                "delivery_address": tx.delivery_address,
            },
        )
        return res.get("deliveryId")
    except UpstreamError as e:
        print(f"[Payment] khong tao duoc shipment cho don {tx.order_id}: {e.status} {e.message}")
        return None


def _gui_mail_thanh_toan(tx: Transaction) -> None:
    if not tx.customer_email:
        return
    try:
        goi_service(
            "POST",
            f"{NOTIFICATION_SERVICE_URL}/internal/notify",
            {
                "to_email": tx.customer_email,
                "subject": f"Thanh toan don hang {tx.order_id} thanh cong",
                "body": f"Don hang {tx.order_id} da thanh toan {int(tx.amount):,} VND.",
            },
        )
    except UpstreamError as e:
        print(f"[Payment] khong gui duoc mail cho don {tx.order_id}: {e.status} {e.message}")


def _hoan_tat_thanh_toan(tx: Transaction, provider_response: str, db) -> str | None:
    """Chuyen giao dich sang SUCCESS dung 1 lan. Tra deliveryId neu co.

    UPDATE co dieu kien (status != SUCCESS) de khi vnpay-return va vnpay-ipn
    toi cung luc, chi 1 request thang -> khong tao shipment / gui mail 2 lan.
    """
    if tx.status == "SUCCESS":
        return None
    res = db.execute(
        update(Transaction)
        .where(Transaction.id == tx.id, Transaction.status != "SUCCESS")
        .values(status="SUCCESS", provider_response=provider_response, updated_at=utcnow())
    )
    db.commit()
    if res.rowcount == 0:  # request khac da hoan tat truoc
        return None
    tx.status = "SUCCESS"
    _cap_nhat_don_paid(tx.order_id)
    delivery_id = _tao_shipment(tx)
    _gui_mail_thanh_toan(tx)
    return delivery_id


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class TaoGiaoDichReq(BaseModel):
    model_config = {"populate_by_name": True}
    order_id: str = Field(..., alias="orderId", min_length=1, max_length=36)
    user_id: str | None = Field(default=None, alias="userId", max_length=36)
    amount: int = Field(..., gt=0)
    restaurant_id: str | None = Field(default=None, alias="restaurantId", max_length=36)
    delivery_address: str | None = Field(default=None, alias="deliveryAddress", max_length=255)
    customer_email: str | None = Field(default=None, alias="customerEmail", max_length=255)


class TaoGiaoDichCongKhaiReq(BaseModel):
    model_config = {"populate_by_name": True}
    order_id: str = Field(..., alias="orderId", min_length=1, max_length=36)
    amount: int = Field(..., gt=0)
    restaurant_id: str | None = Field(default=None, alias="restaurantId", max_length=36)
    delivery_address: str | None = Field(default=None, alias="deliveryAddress", max_length=255)
    customer_email: str | None = Field(default=None, alias="customerEmail", max_length=255)


def _payment_url(tx: Transaction) -> str:
    if tx.method == "VNPAY":
        return _url_thanh_toan_vnpay(tx)
    return f"{PUBLIC_BASE_URL}/api/v1/payments/mock-pay/{tx.id}"


def _to_dict(tx: Transaction) -> dict:
    return {
        "transactionId": tx.id,
        "orderId": tx.order_id,
        "userId": tx.user_id,
        "amount": int(tx.amount),
        "method": tx.method,
        "status": tx.status,
        "paymentUrl": _payment_url(tx) if tx.status == "PENDING" else None,
        "vnpayTxnRef": tx.vnpay_txn_ref,
        "createdAt": tx.created_at.isoformat() if tx.created_at else None,
        "updatedAt": tx.updated_at.isoformat() if tx.updated_at else None,
    }


def _lay_giao_dich(transaction_id: str, db):
    tx = db.scalar(select(Transaction).where(Transaction.id == transaction_id))
    if not tx:
        loi(404, "TRANSACTION_NOT_FOUND", "Khong tim thay giao dich")
    return tx


def _tao_giao_dich(order_id, user_id, amount, restaurant_id, delivery_address, customer_email, db):
    # 1 don chi co 1 giao dich: goi lai thi tra giao dich cu (idempotent).
    cu = db.scalar(select(Transaction).where(Transaction.order_id == order_id))
    if cu:
        return cu, False
    method = "VNPAY" if USE_VNPAY else "MOCK"
    tx = Transaction(
        id=str(uuid.uuid4()),
        order_id=order_id,
        user_id=user_id,
        amount=Decimal(amount),
        method=method,
        status="PENDING",
        vnpay_txn_ref=uuid.uuid4().hex if method == "VNPAY" else None,
        restaurant_id=restaurant_id,
        delivery_address=delivery_address,
        customer_email=customer_email,
    )
    db.add(tx)
    try:
        db.commit()
    except IntegrityError:  # 2 request cung order_id toi cung luc -> UNIQUE bat, tra giao dich da co
        db.rollback()
        cu = db.scalar(select(Transaction).where(Transaction.order_id == order_id))
        if cu:
            return cu, False
        raise
    db.refresh(tx)
    return tx, True


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok", "provider": "VNPAY" if USE_VNPAY else "MOCK"}


@app.post("/internal/payments", status_code=201, dependencies=[Depends(require_internal_key)])
def tao_giao_dich_noi_bo(req: TaoGiaoDichReq, db=Depends(get_db)):
    """Order Service goi khi tao don (user_id co the khong co)."""
    tx, moi = _tao_giao_dich(
        req.order_id, req.user_id, req.amount,
        req.restaurant_id, req.delivery_address, req.customer_email, db,
    )
    if not moi:
        return JSONResponse(status_code=200, content=_to_dict(tx))
    return JSONResponse(status_code=201, content=_to_dict(tx))


@app.post("/api/v1/payments", status_code=201)
def tao_giao_dich_cong_khai(
    req: TaoGiaoDichCongKhaiReq,
    db=Depends(get_db),
    user_id: str = Depends(lay_user_id),
):
    tx, moi = _tao_giao_dich(
        req.order_id, user_id, req.amount,
        req.restaurant_id, req.delivery_address, req.customer_email, db,
    )
    if not moi:
        return JSONResponse(status_code=200, content=_to_dict(tx))
    return JSONResponse(status_code=201, content=_to_dict(tx))


@app.get("/api/v1/payments/order/{order_id}")
def lay_giao_dich_theo_don(order_id: str, a: Actor = Depends(lay_actor), db=Depends(get_db)):
    tx = db.scalar(select(Transaction).where(Transaction.order_id == order_id))
    if not tx:
        loi(404, "TRANSACTION_NOT_FOUND", "Don hang chua co giao dich")
    kiem_tra_chu_giao_dich(tx, a)
    return _to_dict(tx)


@app.post("/api/v1/payments/mock-pay/{transaction_id}")
def mock_pay(transaction_id: str, a: Actor = Depends(lay_actor), db=Depends(get_db)):
    """Gia lap thanh toan thanh cong (chi khi method=MOCK, chi chu giao dich/ADMIN)."""
    tx = _lay_giao_dich(transaction_id, db)
    kiem_tra_chu_giao_dich(tx, a)
    if tx.method != "MOCK":
        loi(400, "MOCK_NOT_AVAILABLE", "Giao dich nay dung VNPAY, khong dung mock-pay")
    if tx.status == "SUCCESS":
        return {"transactionId": tx.id, "orderId": tx.order_id, "status": "SUCCESS"}
    if tx.status != "PENDING":
        loi(409, "INVALID_STATUS", f"Giao dich dang o trang thai {tx.status}")
    delivery_id = _hoan_tat_thanh_toan(tx, "mock-pay", db)
    return {
        "transactionId": tx.id,
        "orderId": tx.order_id,
        "status": "SUCCESS",
        "deliveryId": delivery_id,
    }


@app.get("/api/v1/payments/vnpay-return")
def vnpay_return(request: Request, db=Depends(get_db)):
    """VNPAY redirect ve sau khi khach thanh toan (query params, verify hash)."""
    params = dict(request.query_params)
    if not _kiem_tra_chu_ky_vnpay(params):
        loi(400, "INVALID_SIGNATURE", "Chu ky VNPAY khong hop le")
    tx = db.scalar(
        select(Transaction).where(Transaction.vnpay_txn_ref == params.get("vnp_TxnRef"))
    )
    if not tx:
        loi(404, "TRANSACTION_NOT_FOUND", "Khong tim thay giao dich")
    if tx.status == "SUCCESS":
        return {"transactionId": tx.id, "status": "SUCCESS"}
    so_tien = _doc_so_nguyen(params.get("vnp_Amount"))
    if params.get("vnp_ResponseCode") == "00" and so_tien == int(tx.amount) * 100:
        _hoan_tat_thanh_toan(
            tx, f"vnpay-return TransactionNo={params.get('vnp_TransactionNo', '')}", db
        )
        return {"transactionId": tx.id, "status": "SUCCESS"}
    tx.status = "FAILED"
    tx.provider_response = f"vnpay-return ResponseCode={params.get('vnp_ResponseCode')}"
    tx.updated_at = utcnow()
    db.commit()
    return {"transactionId": tx.id, "status": "FAILED"}


@app.api_route("/api/v1/payments/vnpay-ipn", methods=["GET", "POST"])
def vnpay_ipn(request: Request, db=Depends(get_db)):
    """VNPAY server callback (query params, verify hash)."""
    params = dict(request.query_params)
    if not _kiem_tra_chu_ky_vnpay(params):
        return {"RspCode": "97", "Message": "Invalid Checksum"}
    tx = db.scalar(
        select(Transaction).where(Transaction.vnpay_txn_ref == params.get("vnp_TxnRef"))
    )
    if not tx:
        return {"RspCode": "01", "Message": "Order not found"}
    if tx.status == "SUCCESS":
        return {"RspCode": "02", "Message": "Order already confirmed"}
    so_tien = _doc_so_nguyen(params.get("vnp_Amount"))
    if so_tien != int(tx.amount) * 100:
        return {"RspCode": "04", "Message": "Invalid amount"}
    if params.get("vnp_ResponseCode") == "00":
        _hoan_tat_thanh_toan(
            tx, f"vnpay-ipn TransactionNo={params.get('vnp_TransactionNo', '')}", db
        )
    else:
        tx.status = "FAILED"
        tx.provider_response = f"vnpay-ipn ResponseCode={params.get('vnp_ResponseCode')}"
        tx.updated_at = utcnow()
        db.commit()
    return {"RspCode": "00", "Message": "Confirm Success"}


# Phai khai bao CUOI CUNG: neu dat truoc vnpay-return / vnpay-ipn thi GET
# /api/v1/payments/vnpay-return bi khop nham thanh {transaction_id}.
@app.get("/api/v1/payments/{transaction_id}")
def lay_giao_dich(transaction_id: str, a: Actor = Depends(lay_actor), db=Depends(get_db)):
    tx = _lay_giao_dich(transaction_id, db)
    kiem_tra_chu_giao_dich(tx, a)
    return _to_dict(tx)
