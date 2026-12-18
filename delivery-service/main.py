"""Delivery Service - dich vu giao hang (port 3004).

Tinh phi ship + tao shipment + cap nhat trang thai giao hang.
PHI SHIP LA MOCK (ghi ro trong README): GHN that la viec tuong lai.
Cong thuc mock theo hop dong:
  distance_km = 2 + (hash(order_id) % 8)
  fee = 15000 + 5000 * distance_km
  estimated = 15 + 5 * distance_km (phut)
Shipper chon xoay vong trong ["Anh Tuấn", "Chị Lan", "Anh Minh"].
"""

import hashlib
import hmac
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import DateTime, Enum, Numeric, String, create_engine, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

# ---------------------------------------------------------------------------
# Cau hinh (tat ca tu env, KHONG hardcode secret hay URL)
# ---------------------------------------------------------------------------
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "root")
DB_NAME = os.getenv("DB_NAME", "delivery_db")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4",
)

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY") or None
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://order-service:3002").rstrip("/")

SHIPPERS = ["Anh Tuấn", "Chị Lan", "Anh Minh"]

# Thu tu trang thai hop le. DELIVERED va CANCELLED la trang thai cuoi.
CHO_PHEP_CHUYEN = {
    "CREATED": {"PICKED_UP", "CANCELLED"},
    "PICKED_UP": {"DELIVERING", "CANCELLED"},
    "DELIVERING": {"DELIVERED", "CANCELLED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash_on_dinh(text: str) -> int:
    """Hash on dinh giua cac lan chay (hash() cua Python thay doi moi lan
    chay tien trinh, khong dung duoc)."""
    return int(hashlib.md5(text.encode()).hexdigest(), 16)


def _tinh_phi(khoa: str) -> tuple[int, int, int]:
    """Tra (distance_km, fee, estimated_minutes) theo cong thuc mock."""
    distance_km = 2 + (_hash_on_dinh(khoa) % 8)  # 2..9 km
    fee = 15000 + 5000 * distance_km
    estimated_minutes = 15 + 5 * distance_km
    return distance_km, fee, estimated_minutes


# ---------------------------------------------------------------------------
# Database (SQLAlchemy, giong pattern payment-service giua ky)
# ---------------------------------------------------------------------------
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Delivery(Base):
    __tablename__ = "deliveries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    restaurant_id: Mapped[str] = mapped_column(String(36), nullable=False)
    delivery_address: Mapped[str] = mapped_column(String(255), nullable=False)
    courier_name: Mapped[str] = mapped_column(String(100), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(12, 0), nullable=False)
    distance_km: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("CREATED", "PICKED_UP", "DELIVERING", "DELIVERED", "CANCELLED", name="dlv_status"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )


def init_db() -> None:
    Base.metadata.create_all(engine)


try:
    init_db()
except Exception as e:
    print(f"[Delivery] canh bao: khong tao duoc bang ({e})")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# App + tra loi dung 1 dang {"code": ..., "message": ...}
# ---------------------------------------------------------------------------
app = FastAPI(title="Delivery Service")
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
    if INTERNAL_API_KEY and not (
        x_internal_key and hmac.compare_digest(x_internal_key, INTERNAL_API_KEY)
    ):
        loi(401, "UNAUTHORIZED", "Internal key khong hop le")


def quyen_doi_trang_thai(
    x_internal_key: str | None = Header(default=None),
    x_user_role: str | None = Header(default=None, alias="X-User-Role"),
) -> None:
    """Doi trang thai: key noi bo dung, hoac role ADMIN (gateway gan)."""
    if INTERNAL_API_KEY and x_internal_key and hmac.compare_digest(
        x_internal_key, INTERNAL_API_KEY
    ):
        return
    if x_user_role == "ADMIN":
        return
    if x_user_role is None and not x_internal_key:
        loi(401, "UNAUTHORIZED", "Thieu thong tin xac thuc")
    loi(403, "FORBIDDEN", "Chi ADMIN moi duoc doi trang thai giao hang")


# ---------------------------------------------------------------------------
# Goi Order Service (timeout 5s, loi ket noi -> 503, khong crash)
# ---------------------------------------------------------------------------
# Trang thai shipment -> trang thai don tuong ung. Order Service bat buoc di
# dung thu tu PAID -> PREPARING -> DELIVERING -> DELIVERED (sai thu tu = 409),
# nen phai dong bo tung buoc chu khong the chi bao DELIVERED o cuoi.
TRANG_THAI_DON_TUONG_UNG = {
    "PICKED_UP": "PREPARING",
    "DELIVERING": "DELIVERING",
    "DELIVERED": "DELIVERED",
}


def _dong_bo_trang_thai_don(order_id: str, trang_thai_don: str) -> None:
    try:
        r = httpx.request(
            "PUT",
            f"{ORDER_SERVICE_URL}/internal/orders/{order_id}/status",
            headers={"x-internal-key": INTERNAL_API_KEY or ""},
            json={"status": trang_thai_don},
            timeout=5.0,
        )
        if r.status_code >= 400:
            print(f"[Delivery] order-service tra {r.status_code} khi cap nhat don {order_id} -> {trang_thai_don}")
    except httpx.HTTPError as e:
        print(f"[Delivery] khong cap nhat duoc don {order_id} -> {trang_thai_don}: {e.__class__.__name__}")


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class QuoteReq(BaseModel):
    model_config = {"populate_by_name": True}
    restaurant_id: str = Field(..., alias="restaurantId", min_length=1, max_length=36)
    delivery_address: str = Field(..., alias="deliveryAddress", min_length=1, max_length=255)


class TaoShipmentReq(BaseModel):
    model_config = {"populate_by_name": True}
    order_id: str = Field(..., alias="orderId", min_length=1, max_length=36)
    restaurant_id: str = Field(..., alias="restaurantId", min_length=1, max_length=36)
    delivery_address: str = Field(..., alias="deliveryAddress", min_length=1, max_length=255)


class DoiTrangThaiReq(BaseModel):
    status: str = Field(..., min_length=1, max_length=20)


def _to_dict(d: Delivery) -> dict:
    return {
        "deliveryId": d.id,
        "orderId": d.order_id,
        "restaurantId": d.restaurant_id,
        "deliveryAddress": d.delivery_address,
        "courierName": d.courier_name,
        "fee": int(d.fee),
        "distanceKm": int(d.distance_km),
        "estimatedMinutes": d.estimated_minutes,
        "status": d.status,
        "createdAt": d.created_at.isoformat() if d.created_at else None,
        "updatedAt": d.updated_at.isoformat() if d.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok", "pricing": "MOCK"}


@app.post("/internal/deliveries/quote", dependencies=[Depends(require_internal_key)])
def bao_gia(req: QuoteReq):
    """Bao gia phi ship. Luc bao gia chua co order_id nen dung hash cua
    (restaurant_id + dia chi) — phi chot luc tao shipment co the lech
    vai nghin so voi bao gia (xem README)."""
    distance_km, fee, estimated = _tinh_phi(f"{req.restaurant_id}|{req.delivery_address}")
    return {"fee": fee, "distanceKm": distance_km, "estimatedMinutes": estimated}


@app.post("/internal/deliveries", status_code=201, dependencies=[Depends(require_internal_key)])
def tao_shipment(req: TaoShipmentReq, db=Depends(get_db)):
    """Payment Service goi sau khi thanh toan xong."""
    cu = db.scalar(select(Delivery).where(Delivery.order_id == req.order_id))
    if cu:
        return JSONResponse(status_code=200, content=_to_dict(cu))
    distance_km, fee, estimated = _tinh_phi(req.order_id)
    d = Delivery(
        id=str(uuid.uuid4()),
        order_id=req.order_id,
        restaurant_id=req.restaurant_id,
        delivery_address=req.delivery_address,
        courier_name=SHIPPERS[_hash_on_dinh(req.order_id) % len(SHIPPERS)],
        fee=Decimal(fee),
        distance_km=Decimal(distance_km),
        estimated_minutes=estimated,
        status="CREATED",
    )
    db.add(d)
    try:
        db.commit()
    except IntegrityError:  # 2 request cung order_id toi cung luc -> UNIQUE bat, tra shipment da co
        db.rollback()
        cu = db.scalar(select(Delivery).where(Delivery.order_id == req.order_id))
        if cu:
            return JSONResponse(status_code=200, content=_to_dict(cu))
        raise
    db.refresh(d)
    return JSONResponse(status_code=201, content=_to_dict(d))


@app.get("/api/v1/deliveries/order/{order_id}")
def lay_giao_hang_theo_don(order_id: str, db=Depends(get_db)):
    d = db.scalar(select(Delivery).where(Delivery.order_id == order_id))
    if not d:
        loi(404, "DELIVERY_NOT_FOUND", "Don hang chua co shipment")
    return _to_dict(d)


@app.put("/api/v1/deliveries/{delivery_id}/status", dependencies=[Depends(quyen_doi_trang_thai)])
def doi_trang_thai(delivery_id: str, req: DoiTrangThaiReq, db=Depends(get_db)):
    d = db.scalar(select(Delivery).where(Delivery.id == delivery_id))
    if not d:
        loi(404, "DELIVERY_NOT_FOUND", "Khong tim thay shipment")
    trang_thai_moi = req.status.strip().upper()
    if trang_thai_moi not in CHO_PHEP_CHUYEN:
        loi(400, "INVALID_STATUS", f"Trang thai khong hop le: {req.status}")
    if trang_thai_moi not in CHO_PHEP_CHUYEN[d.status]:
        loi(
            409,
            "INVALID_STATUS_TRANSITION",
            f"Khong chuyen duoc tu {d.status} sang {trang_thai_moi}",
        )
    d.status = trang_thai_moi
    d.updated_at = utcnow()
    db.commit()
    if trang_thai_moi in TRANG_THAI_DON_TUONG_UNG:
        _dong_bo_trang_thai_don(d.order_id, TRANG_THAI_DON_TUONG_UNG[trang_thai_moi])
    return _to_dict(d)
