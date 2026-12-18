"""Order Service — tạo đơn hàng + Saga thanh toán (Final Project, CS504070).

Chạy local:  uvicorn app.main:app --port 3002
Swagger:     http://127.0.0.1:3002/docs

Luồng tạo đơn (Saga đơn giản, thứ tự bắt buộc theo hợp đồng mục 6):
  1. Gọi GET /internal/menu-items/{id} từng món (Restaurant Service):
     không tồn tại -> 404, isAvailable=0 -> 400 ITEM_UNAVAILABLE.
     Giá lấy từ Restaurant Service, không tin giá client gửi.
  2. Gọi POST /internal/deliveries/quote (Delivery Service) lấy phí ship.
  3. Tạo order PENDING_PAYMENT (subtotal + fee = total).
  4. Gọi POST /internal/payments (Payment Service) -> payment_id + payment_url.
     Payment lỗi -> order -> CANCELLED + failure_reason, trả 502.
  5. Gọi POST /internal/notify (fire-and-forget, lỗi chỉ log, không fail đơn).

Public API (đi qua API Gateway, gateway gắn X-User-Id / X-User-Role):
    POST   /api/v1/orders
    GET    /api/v1/orders
    GET    /api/v1/orders/{id}
    POST   /api/v1/orders/{id}/cancel

Internal API (chỉ service khác gọi, header x-internal-key):
    PUT    /internal/orders/{id}/status
"""
import hmac
import os
import uuid
from decimal import Decimal

import httpx
from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field
from sqlalchemy import text

from .db import engine

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "dev-internal-token")
RESTAURANT_SERVICE_URL = os.getenv("RESTAURANT_SERVICE_URL", "http://restaurant-service:3001").rstrip("/")
PAYMENT_SERVICE_URL = os.getenv("PAYMENT_SERVICE_URL", "http://payment-service:3003").rstrip("/")
DELIVERY_SERVICE_URL = os.getenv("DELIVERY_SERVICE_URL", "http://delivery-service:3004").rstrip("/")
NOTIFICATION_SERVICE_URL = os.getenv("NOTIFICATION_SERVICE_URL", "http://notification-service:3005").rstrip("/")
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:3000").rstrip("/")

app = FastAPI(title="Order Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["*"],
)

# /metrics cho Prometheus (hợp đồng mục 11)
Instrumentator().instrument(app).expose(app)


# ---------------------------------------------------------------------------
# Lỗi: mọi lỗi trả về đúng 1 dạng {"code": "...", "message": "..."}
# ---------------------------------------------------------------------------
class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


@app.exception_handler(ApiError)
async def api_error_handler(_: Request, exc: ApiError):
    return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={"code": "VALIDATION_ERROR", "message": "Dữ liệu đầu vào không hợp lệ"},
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(_: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"code": "INTERNAL_ERROR", "message": f"Lỗi hệ thống: {exc}"},
    )


# ---------------------------------------------------------------------------
# Auth: gateway verify JWT rồi gắn X-User-Id / X-User-Role khi proxy xuống
# ---------------------------------------------------------------------------
def current_user(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    x_user_role: str | None = Header(default=None, alias="X-User-Role"),
):
    if not x_user_id:
        raise ApiError(401, "UNAUTHENTICATED", "Thiếu X-User-Id (chưa qua gateway xác thực)")
    return {"id": x_user_id, "role": (x_user_role or "CUSTOMER").upper()}


def require_internal_key(x_internal_key: str | None = Header(default=None, alias="x-internal-key")):
    if not x_internal_key or not hmac.compare_digest(x_internal_key, INTERNAL_API_KEY):
        raise ApiError(401, "UNAUTHORIZED", "Thiếu hoặc sai internal key")


# Thứ tự trạng thái hợp lệ (chuyển sai thứ tự -> 409)
ALLOWED_NEXT = {
    "PENDING_PAYMENT": {"PAID", "CANCELLED"},
    "PAID": {"PREPARING", "CANCELLED"},
    "PREPARING": {"DELIVERING"},
    "DELIVERING": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}


# ---------------------------------------------------------------------------
# Models (JSON trả về dùng camelCase theo hợp đồng)
# ---------------------------------------------------------------------------
class OrderItemCreate(BaseModel):
    menu_item_id: str
    quantity: int = Field(..., ge=1)


class OrderCreate(BaseModel):
    restaurant_id: str
    items: list[OrderItemCreate] = Field(..., min_length=1)
    delivery_address: str = Field(..., min_length=1, max_length=255)
    note: str = ""


class OrderItemOut(BaseModel):
    menuItemId: str
    itemName: str
    unitPrice: int
    quantity: int
    lineTotal: int


class OrderOut(BaseModel):
    orderId: str
    restaurantId: str
    userId: str
    deliveryAddress: str
    note: str
    subtotal: int
    deliveryFee: int
    total: int
    status: str
    paymentId: str | None
    failureReason: str | None
    createdAt: str


class OrderDetailOut(OrderOut):
    items: list[OrderItemOut]


class CreateOrderResponse(BaseModel):
    orderId: str
    restaurantId: str
    items: list[OrderItemOut]
    subtotal: int
    deliveryFee: int
    total: int
    status: str
    paymentId: str | None
    paymentUrl: str | None
    method: str | None = None  # MOCK / VNPAY — frontend dựa vào đây chọn cách thanh toán


class UpdateStatusRequest(BaseModel):
    status: str
    failure_reason: str | None = None


def _order_out(row, items: list[OrderItemOut] | None = None) -> OrderDetailOut:
    return OrderDetailOut(
        orderId=row["id"],
        restaurantId=row["restaurant_id"],
        userId=row["user_id"],
        deliveryAddress=row["delivery_address"],
        note=row["note"] or "",
        subtotal=int(row["subtotal"]),
        deliveryFee=int(row["delivery_fee"]),
        total=int(row["total"]),
        status=row["status"],
        paymentId=row["payment_id"],
        failureReason=row["failure_reason"],
        createdAt=str(row["created_at"]),
        items=items or [],
    )


def _get_order(conn, order_id: str):
    return conn.execute(
        text("SELECT * FROM orders WHERE id = :id"), {"id": order_id}
    ).mappings().first()


def _get_order_items(conn, order_id: str) -> list[OrderItemOut]:
    rows = conn.execute(
        text("SELECT * FROM order_items WHERE order_id = :id ORDER BY id"),
        {"id": order_id},
    ).mappings().all()
    return [
        OrderItemOut(
            menuItemId=r["menu_item_id"],
            itemName=r["item_name"],
            unitPrice=int(r["unit_price"]),
            quantity=int(r["quantity"]),
            lineTotal=int(r["line_total"]),
        )
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Gọi service khác (timeout 3-5s, lỗi kết nối -> 503, không crash)
# ---------------------------------------------------------------------------
def _http(method: str, url: str, timeout: float, **kw) -> httpx.Response:
    try:
        return httpx.request(method, url, timeout=timeout, **kw)
    except httpx.ConnectError:
        raise ApiError(503, "SERVICE_UNAVAILABLE", f"Không kết nối được {url}")
    except httpx.TimeoutException:
        raise ApiError(503, "SERVICE_UNAVAILABLE", f"Hết thời gian chờ khi gọi {url}")


def _internal_headers() -> dict:
    return {"x-internal-key": INTERNAL_API_KEY}


def _get_user_email(user_id: str) -> str:
    """Lấy email để gửi notify (best-effort, lỗi thì trả rỗng, không fail đơn)."""
    try:
        r = httpx.get(
            f"{AUTH_SERVICE_URL}/internal/users/{user_id}",
            headers=_internal_headers(),
            timeout=2.0,
        )
        if r.status_code == 200:
            return r.json().get("email") or ""
    except Exception as e:
        print(f"[notify] khong lay duoc email user {user_id} (bo qua): {e}")
    return ""


def _notify(to_email: str, subject: str, body: str):
    """Fire-and-forget: lỗi chỉ log, không fail luồng chính."""
    try:
        httpx.post(
            f"{NOTIFICATION_SERVICE_URL}/internal/notify",
            json={"to_email": to_email, "subject": subject, "body": body},
            headers=_internal_headers(),
            timeout=3.0,
        )
    except Exception as e:
        print(f"[notify] loi (bo qua): {e}")


def _cancel_order(order_id: str, reason: str):
    with engine.begin() as conn:
        conn.execute(
            text(
                """UPDATE orders
                      SET status = 'CANCELLED', failure_reason = :reason
                    WHERE id = :id AND status = 'PENDING_PAYMENT'"""
            ),
            {"id": order_id, "reason": reason},
        )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/api/v1/orders", response_model=CreateOrderResponse, status_code=201)
def create_order(body: OrderCreate, user: dict = Depends(current_user)):
    """Tạo đơn hàng (Saga 5 bước theo hợp đồng mục 6)."""
    # -- Bước 1: kiểm tra từng món ở Restaurant Service (giá lấy từ đó) --
    checked_items: list[dict] = []
    for item in body.items:
        r = _http(
            "GET",
            f"{RESTAURANT_SERVICE_URL}/internal/menu-items/{item.menu_item_id}",
            timeout=3.0,
            headers=_internal_headers(),
        )
        if r.status_code == 404:
            raise ApiError(404, "MENU_ITEM_NOT_FOUND", f"Không tìm thấy món {item.menu_item_id}")
        if r.status_code != 200:
            raise ApiError(502, "RESTAURANT_ERROR", "Restaurant Service trả lỗi không mong đợi")
        dish = r.json()
        if dish.get("restaurantId") != body.restaurant_id:
            raise ApiError(400, "ITEM_RESTAURANT_MISMATCH", f"Món {dish.get('name')} không thuộc nhà hàng này")
        if not dish.get("isAvailable"):
            raise ApiError(400, "ITEM_UNAVAILABLE", f"Món {dish.get('name')} hiện đã hết hàng")
        checked_items.append(
            {
                "menu_item_id": dish["id"],
                "name": dish["name"],
                "price": int(dish["price"]),
                "quantity": item.quantity,
            }
        )

    # -- Bước 2: lấy phí ship ở Delivery Service --
    r = _http(
        "POST",
        f"{DELIVERY_SERVICE_URL}/internal/deliveries/quote",
        timeout=3.0,
        headers=_internal_headers(),
        json={"restaurant_id": body.restaurant_id, "delivery_address": body.delivery_address},
    )
    if r.status_code != 200:
        raise ApiError(502, "DELIVERY_ERROR", "Delivery Service không báo giá được")
    delivery_fee = int(r.json().get("fee", 0))

    subtotal = sum(Decimal(item["price"]) * item["quantity"] for item in checked_items)
    total = subtotal + delivery_fee

    # -- Bước 3: tạo order PENDING_PAYMENT (order + items trong 1 transaction) --
    order_id = str(uuid.uuid4())
    with engine.begin() as conn:
        conn.execute(
            text(
                """INSERT INTO orders
                          (id, user_id, restaurant_id, delivery_address, note,
                           subtotal, delivery_fee, total, status)
                   VALUES (:id, :user_id, :restaurant_id, :delivery_address, :note,
                           :subtotal, :delivery_fee, :total, 'PENDING_PAYMENT')"""
            ),
            {
                "id": order_id,
                "user_id": user["id"],
                "restaurant_id": body.restaurant_id,
                "delivery_address": body.delivery_address,
                "note": body.note,
                "subtotal": int(subtotal),
                "delivery_fee": delivery_fee,
                "total": int(total),
            },
        )
        for item in checked_items:
            conn.execute(
                text(
                    """INSERT INTO order_items
                              (order_id, menu_item_id, item_name, unit_price, quantity, line_total)
                       VALUES (:order_id, :menu_item_id, :item_name, :unit_price, :quantity, :line_total)"""
                ),
                {
                    "order_id": order_id,
                    "menu_item_id": item["menu_item_id"],
                    "item_name": item["name"],
                    "unit_price": item["price"],
                    "quantity": item["quantity"],
                    "line_total": item["price"] * item["quantity"],
                },
            )

    # -- Bước 4: tạo giao dịch ở Payment Service --
    try:
        r = _http(
            "POST",
            f"{PAYMENT_SERVICE_URL}/internal/payments",
            timeout=5.0,
            headers=_internal_headers(),
            json={
                "order_id": order_id,
                "user_id": user["id"],
                "amount": int(total),
                # Payment cần 3 field này để sau khi SUCCESS thì tạo shipment
                # (delivery) + gửi mail — nếu thiếu, đơn vẫn thanh toán được
                # nhưng không tạo shipment/không gửi mail (xem hợp đồng mục 6/7).
                "restaurant_id": body.restaurant_id,
                "delivery_address": body.delivery_address,
                "customer_email": _get_user_email(user["id"]),
            },
        )
    except ApiError as e:
        # Payment Service chết -> hủy đơn + 502 (không giữ đơn treo)
        _cancel_order(order_id, "Payment Service không khả dụng")
        raise ApiError(502, "PAYMENT_FAILED", "Payment Service không khả dụng, đơn đã bị hủy")
    if r.status_code not in (200, 201):
        _cancel_order(order_id, f"Payment Service trả lỗi HTTP {r.status_code}")
        raise ApiError(502, "PAYMENT_FAILED", "Tạo giao dịch thanh toán thất bại, đơn đã bị hủy")
    payment = r.json()
    if payment.get("status") not in ("PENDING", "SUCCESS"):
        _cancel_order(order_id, f"Giao dịch thanh toán ở trạng thái {payment.get('status')}")
        raise ApiError(502, "PAYMENT_FAILED", "Tạo giao dịch thanh toán thất bại, đơn đã bị hủy")
    payment_id = payment.get("transactionId")
    payment_url = payment.get("paymentUrl")

    with engine.begin() as conn:
        conn.execute(
            text("UPDATE orders SET payment_id = :payment_id WHERE id = :id"),
            {"payment_id": payment_id, "id": order_id},
        )

    # -- Bước 5: notify fire-and-forget (lỗi chỉ log) --
    _notify(
        _get_user_email(user["id"]),
        f"Đơn hàng {order_id} đã được tạo",
        f"Đơn hàng của bạn tại nhà hàng {body.restaurant_id} đã được tạo, "
        f"tổng tiền {int(total)} VND. Vui lòng thanh toán để quán chuẩn bị món.",
    )

    items_out = [
        OrderItemOut(
            menuItemId=item["menu_item_id"],
            itemName=item["name"],
            unitPrice=item["price"],
            quantity=item["quantity"],
            lineTotal=item["price"] * item["quantity"],
        )
        for item in checked_items
    ]
    return CreateOrderResponse(
        orderId=order_id,
        restaurantId=body.restaurant_id,
        items=items_out,
        subtotal=int(subtotal),
        deliveryFee=delivery_fee,
        total=int(total),
        status="PENDING_PAYMENT",
        paymentId=payment_id,
        paymentUrl=payment_url,
        method=payment.get("method"),
    )


@app.get("/api/v1/orders", response_model=list[OrderOut])
def list_orders(user: dict = Depends(current_user)):
    """Đơn của mình (CUSTOMER); ADMIN xem hết."""
    sql = "SELECT * FROM orders"
    params: dict = {}
    if user["role"] != "ADMIN":
        sql += " WHERE user_id = :user_id"
        params["user_id"] = user["id"]
    sql += " ORDER BY created_at DESC"
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()
    return [_order_out(r) for r in rows]


@app.get("/api/v1/orders/{order_id}", response_model=OrderDetailOut)
def get_order(order_id: str, user: dict = Depends(current_user)):
    """Chi tiết đơn + items (chủ đơn hoặc ADMIN)."""
    with engine.connect() as conn:
        row = _get_order(conn, order_id)
        if row is None:
            raise ApiError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng")
        if user["role"] != "ADMIN" and row["user_id"] != user["id"]:
            raise ApiError(403, "FORBIDDEN", "Bạn không có quyền xem đơn hàng này")
        items = _get_order_items(conn, order_id)
    return _order_out(row, items)


@app.post("/api/v1/orders/{order_id}/cancel")
def cancel_order(order_id: str, user: dict = Depends(current_user)):
    """Hủy đơn — chỉ khi PENDING_PAYMENT hoặc PAID (chưa sang PREPARING)."""
    with engine.begin() as conn:
        row = _get_order(conn, order_id)
        if row is None:
            raise ApiError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng")
        # Kiểm tra quyền TRƯỚC khi cập nhật (không để người lạ hủy đơn của người khác)
        if row["user_id"] != user["id"] and user["role"] != "ADMIN":
            raise ApiError(403, "FORBIDDEN", "Bạn không có quyền hủy đơn hàng này")
        # Cập nhật có điều kiện (pattern như mark-paid giữa kỳ): 2 request cùng lúc
        # thì chỉ 1 hủy được, request còn lại thấy rowcount = 0 -> 409.
        result = conn.execute(
            text(
                """UPDATE orders SET status = 'CANCELLED'
                    WHERE id = :id AND status IN ('PENDING_PAYMENT', 'PAID')"""
            ),
            {"id": order_id},
        )
        if result.rowcount == 1:
            return {"orderId": order_id, "status": "CANCELLED"}
    raise ApiError(
        409,
        "ORDER_CANNOT_CANCEL",
        f"Đơn đang ở trạng thái {row['status']} nên không thể hủy",
    )


@app.put(
    "/internal/orders/{order_id}/status",
    dependencies=[Depends(require_internal_key)],
)
def update_order_status(order_id: str, body: UpdateStatusRequest):
    """Internal API cho Payment/Delivery Service chuyển trạng thái đơn.

    PAID -> PREPARING -> DELIVERING -> DELIVERED (payment/delivery gọi).
    Chuyển sai thứ tự -> 409.
    """
    new_status = body.status.upper()
    if new_status not in ALLOWED_NEXT:
        raise ApiError(400, "INVALID_STATUS", f"Trạng thái {body.status} không hợp lệ")
    with engine.begin() as conn:
        row = _get_order(conn, order_id)
        if row is None:
            raise ApiError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng")
        current = row["status"]
        # Gọi lại cùng trạng thái (delivery retry đồng bộ) -> 200, không lỗi.
        if new_status == current:
            return _order_out(row)
        if new_status not in ALLOWED_NEXT[current]:
            raise ApiError(
                409,
                "INVALID_STATUS_TRANSITION",
                f"Không thể chuyển đơn từ {current} sang {new_status}",
            )
        # Cập nhật có điều kiện theo trạng thái hiện tại (an toàn khi 2 request cùng lúc)
        result = conn.execute(
            text(
                """UPDATE orders
                      SET status = :new_status, failure_reason = :failure_reason
                    WHERE id = :id AND status = :current"""
            ),
            {
                "new_status": new_status,
                "failure_reason": body.failure_reason,
                "id": order_id,
                "current": current,
            },
        )
        if result.rowcount != 1:
            raise ApiError(409, "INVALID_STATUS_TRANSITION", "Trạng thái đơn đã thay đổi, thử lại")
    # Giao xong -> gửi mail báo khách (fire-and-forget, lỗi chỉ log).
    # Mail "thanh toán xong" do Payment gửi, tránh trùng.
    if new_status == "DELIVERED":
        _notify(
            _get_user_email(row["user_id"]),
            f"Đơn hàng {order_id} đã giao thành công",
            "Đơn hàng của bạn đã được giao. Cảm ơn bạn đã đặt món!",
        )
    with engine.connect() as conn:
        row = _get_order(conn, order_id)
    return _order_out(row)
