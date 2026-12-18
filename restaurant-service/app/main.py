"""Restaurant Service — quản lý nhà hàng + menu (Final Project, CS504070).

Chạy local:  uvicorn app.main:app --port 3001
Swagger:     http://127.0.0.1:3001/docs

Public API (đi qua API Gateway, gateway gắn X-User-Id / X-User-Role):
    GET    /api/v1/restaurants
    GET    /api/v1/restaurants/{id}
    POST   /api/v1/restaurants            (ADMIN / RESTAURANT_OWNER)
    PUT    /api/v1/restaurants/{id}       (ADMIN / chủ quán)
    GET    /api/v1/restaurants/{id}/menu
    POST   /api/v1/restaurants/{id}/menu  (ADMIN / chủ quán)
    PUT    /api/v1/menu-items/{item_id}   (ADMIN / chủ quán)

Internal API (chỉ service khác gọi, header x-internal-key):
    GET    /internal/menu-items/{item_id}
"""
import hmac
import os
import uuid
from decimal import Decimal

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .db import engine

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "dev-internal-token")

app = FastAPI(title="Restaurant Service", version="1.0.0")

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


def _is_manager(user: dict, owner_id: str | None) -> bool:
    """ADMIN quản lý được mọi quán; OWNER chỉ quản lý quán của mình."""
    if user["role"] == "ADMIN":
        return True
    return user["role"] == "RESTAURANT_OWNER" and owner_id is not None and owner_id == user["id"]


# ---------------------------------------------------------------------------
# Models (JSON trả về dùng camelCase theo hợp đồng)
# ---------------------------------------------------------------------------
class RestaurantCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    address: str = Field(..., min_length=1, max_length=255)
    phone: str = Field(..., min_length=1, max_length=20)
    description: str = ""
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    owner_id: str | None = None  # ADMIN tạo hộ chủ quán thì điền; OWNER thì tự lấy theo X-User-Id


class RestaurantUpdate(BaseModel):
    name: str | None = None
    address: str | None = None
    phone: str | None = None
    description: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    is_open: bool | None = None


class MenuItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = ""
    price: int = Field(..., gt=0)  # VND, số nguyên
    category: str = Field(default="", max_length=50)
    image_url: str | None = None


class MenuItemUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    price: int | None = Field(default=None, gt=0)
    category: str | None = None
    image_url: str | None = None
    is_available: bool | None = None


class MenuItemOut(BaseModel):
    id: str
    restaurantId: str
    name: str
    description: str
    price: int
    category: str
    imageUrl: str | None
    isAvailable: bool


class RestaurantOut(BaseModel):
    id: str
    name: str
    address: str
    phone: str
    description: str
    isOpen: bool
    itemCount: int


class RestaurantDetailOut(RestaurantOut):
    latitude: float | None
    longitude: float | None
    menu: list[MenuItemOut]


def _menu_item_out(row) -> MenuItemOut:
    return MenuItemOut(
        id=row["id"],
        restaurantId=row["restaurant_id"],
        name=row["name"],
        description=row["description"] or "",
        price=int(row["price"]),
        category=row["category"] or "",
        imageUrl=row["image_url"],
        isAvailable=bool(row["is_available"]),
    )


def _restaurant_out(row) -> RestaurantOut:
    return RestaurantOut(
        id=row["id"],
        name=row["name"],
        address=row["address"],
        phone=row["phone"],
        description=row["description"] or "",
        isOpen=bool(row["is_open"]),
        itemCount=int(row["item_count"]),
    )


def _get_restaurant(conn, restaurant_id: str):
    return conn.execute(
        text(
            """SELECT r.*,
                      (SELECT COUNT(*) FROM menu_items m WHERE m.restaurant_id = r.id) AS item_count
                 FROM restaurants r WHERE r.id = :id"""
        ),
        {"id": restaurant_id},
    ).mappings().first()


def _get_menu(conn, restaurant_id: str):
    rows = conn.execute(
        text("SELECT * FROM menu_items WHERE restaurant_id = :id ORDER BY created_at"),
        {"id": restaurant_id},
    ).mappings().all()
    return [_menu_item_out(r) for r in rows]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/v1/restaurants", response_model=list[RestaurantOut])
def list_restaurants(search: str | None = None, is_open: str | None = None):
    """Danh sách nhà hàng, lọc theo tên/địa chỉ (?search=) và trạng thái mở (?is_open=true/false)."""
    sql = """SELECT r.*,
                    (SELECT COUNT(*) FROM menu_items m WHERE m.restaurant_id = r.id) AS item_count
               FROM restaurants r WHERE 1 = 1"""
    params: dict = {}
    if search:
        sql += " AND (r.name LIKE :search OR r.address LIKE :search)"
        params["search"] = f"%{search}%"
    if is_open is not None:
        sql += " AND r.is_open = :is_open"
        params["is_open"] = 1 if is_open.lower() in ("true", "1") else 0
    sql += " ORDER BY r.created_at"
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()
    return [_restaurant_out(r) for r in rows]


@app.get("/api/v1/restaurants/{restaurant_id}", response_model=RestaurantDetailOut)
def get_restaurant(restaurant_id: str):
    """Chi tiết 1 nhà hàng + toàn bộ menu."""
    with engine.connect() as conn:
        row = _get_restaurant(conn, restaurant_id)
        if row is None:
            raise ApiError(404, "RESTAURANT_NOT_FOUND", "Không tìm thấy nhà hàng")
        menu = _get_menu(conn, restaurant_id)
    out = _restaurant_out(row)
    return RestaurantDetailOut(
        **out.model_dump(),
        latitude=float(row["latitude"]) if row["latitude"] is not None else None,
        longitude=float(row["longitude"]) if row["longitude"] is not None else None,
        menu=menu,
    )


@app.post("/api/v1/restaurants", response_model=RestaurantOut, status_code=201)
def create_restaurant(body: RestaurantCreate, user: dict = Depends(current_user)):
    """Tạo nhà hàng mới (ADMIN hoặc RESTAURANT_OWNER)."""
    if user["role"] not in ("ADMIN", "RESTAURANT_OWNER"):
        raise ApiError(403, "FORBIDDEN", "Chỉ ADMIN hoặc chủ quán mới được tạo nhà hàng")
    # OWNER tạo thì quán thuộc về mình; ADMIN tạo hộ thì lấy owner_id trong body
    owner_id = user["id"] if user["role"] == "RESTAURANT_OWNER" else body.owner_id
    restaurant_id = str(uuid.uuid4())
    with engine.begin() as conn:
        conn.execute(
            text(
                """INSERT INTO restaurants
                          (id, owner_id, name, address, phone, description, latitude, longitude, is_open)
                   VALUES (:id, :owner_id, :name, :address, :phone, :description, :latitude, :longitude, 1)"""
            ),
            {
                "id": restaurant_id,
                "owner_id": owner_id,
                "name": body.name,
                "address": body.address,
                "phone": body.phone,
                "description": body.description,
                "latitude": body.latitude,
                "longitude": body.longitude,
            },
        )
    with engine.connect() as conn:
        row = _get_restaurant(conn, restaurant_id)
    return _restaurant_out(row)


@app.put("/api/v1/restaurants/{restaurant_id}", response_model=RestaurantOut)
def update_restaurant(restaurant_id: str, body: RestaurantUpdate, user: dict = Depends(current_user)):
    """Sửa nhà hàng (ADMIN hoặc chủ quán đó)."""
    with engine.begin() as conn:
        row = _get_restaurant(conn, restaurant_id)
        if row is None:
            raise ApiError(404, "RESTAURANT_NOT_FOUND", "Không tìm thấy nhà hàng")
        if not _is_manager(user, row["owner_id"]):
            raise ApiError(403, "FORBIDDEN", "Chỉ ADMIN hoặc chủ quán mới được sửa nhà hàng này")
        updates = body.model_dump(exclude_unset=True)
        if not updates:
            raise ApiError(400, "VALIDATION_ERROR", "Không có trường nào để cập nhật")
        sets = []
        params: dict = {"id": restaurant_id}
        for field, value in updates.items():
            column = "is_open" if field == "is_open" else field
            sets.append(f"{column} = :{field}")
            params[field] = 1 if field == "is_open" and value is True else (0 if field == "is_open" else value)
        conn.execute(text(f"UPDATE restaurants SET {', '.join(sets)} WHERE id = :id"), params)
    with engine.connect() as conn:
        row = _get_restaurant(conn, restaurant_id)
    return _restaurant_out(row)


@app.get("/api/v1/restaurants/{restaurant_id}/menu", response_model=list[MenuItemOut])
def get_menu(restaurant_id: str):
    """Menu của 1 nhà hàng."""
    with engine.connect() as conn:
        if _get_restaurant(conn, restaurant_id) is None:
            raise ApiError(404, "RESTAURANT_NOT_FOUND", "Không tìm thấy nhà hàng")
        return _get_menu(conn, restaurant_id)


@app.post("/api/v1/restaurants/{restaurant_id}/menu", response_model=MenuItemOut, status_code=201)
def create_menu_item(restaurant_id: str, body: MenuItemCreate, user: dict = Depends(current_user)):
    """Thêm món vào menu (ADMIN hoặc chủ quán đó)."""
    item_id = str(uuid.uuid4())
    with engine.begin() as conn:
        row = _get_restaurant(conn, restaurant_id)
        if row is None:
            raise ApiError(404, "RESTAURANT_NOT_FOUND", "Không tìm thấy nhà hàng")
        if not _is_manager(user, row["owner_id"]):
            raise ApiError(403, "FORBIDDEN", "Chỉ ADMIN hoặc chủ quán mới được thêm món")
        conn.execute(
            text(
                """INSERT INTO menu_items
                          (id, restaurant_id, name, description, price, category, image_url, is_available)
                   VALUES (:id, :restaurant_id, :name, :description, :price, :category, :image_url, 1)"""
            ),
            {
                "id": item_id,
                "restaurant_id": restaurant_id,
                "name": body.name,
                "description": body.description,
                "price": body.price,
                "category": body.category,
                "image_url": body.image_url,
            },
        )
    with engine.connect() as conn:
        item = conn.execute(
            text("SELECT * FROM menu_items WHERE id = :id"), {"id": item_id}
        ).mappings().first()
    return _menu_item_out(item)


@app.put("/api/v1/menu-items/{item_id}", response_model=MenuItemOut)
def update_menu_item(item_id: str, body: MenuItemUpdate, user: dict = Depends(current_user)):
    """Sửa món (giá, trạng thái còn hàng...) — ADMIN hoặc chủ quán đó."""
    with engine.begin() as conn:
        item = conn.execute(
            text(
                """SELECT m.*, r.owner_id FROM menu_items m
                      JOIN restaurants r ON r.id = m.restaurant_id
                     WHERE m.id = :id"""
            ),
            {"id": item_id},
        ).mappings().first()
        if item is None:
            raise ApiError(404, "MENU_ITEM_NOT_FOUND", "Không tìm thấy món ăn")
        if not _is_manager(user, item["owner_id"]):
            raise ApiError(403, "FORBIDDEN", "Chỉ ADMIN hoặc chủ quán mới được sửa món này")
        updates = body.model_dump(exclude_unset=True)
        if not updates:
            raise ApiError(400, "VALIDATION_ERROR", "Không có trường nào để cập nhật")
        sets = []
        params: dict = {"id": item_id}
        for field, value in updates.items():
            column = "is_available" if field == "is_available" else field
            sets.append(f"{column} = :{field}")
            params[field] = 1 if field == "is_available" and value is True else (0 if field == "is_available" else value)
        conn.execute(text(f"UPDATE menu_items SET {', '.join(sets)} WHERE id = :id"), params)
    with engine.connect() as conn:
        item = conn.execute(
            text("SELECT * FROM menu_items WHERE id = :id"), {"id": item_id}
        ).mappings().first()
    return _menu_item_out(item)


@app.get(
    "/internal/menu-items/{item_id}",
    dependencies=[Depends(require_internal_key)],
)
def get_menu_item_internal(item_id: str):
    """Internal API cho Order Service: lấy món theo id (kèm giá + trạng thái còn hàng)."""
    with engine.connect() as conn:
        item = conn.execute(
            text("SELECT * FROM menu_items WHERE id = :id"), {"id": item_id}
        ).mappings().first()
    if item is None:
        raise ApiError(404, "MENU_ITEM_NOT_FOUND", "Không tìm thấy món ăn")
    return {
        "id": item["id"],
        "restaurantId": item["restaurant_id"],
        "name": item["name"],
        "price": int(item["price"]),
        "isAvailable": bool(item["is_available"]),
    }
