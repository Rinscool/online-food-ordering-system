"""API Gateway — Online Food Ordering System."""

import asyncio
import os
import uuid
from contextlib import asynccontextmanager
from typing import Annotated
from urllib.parse import quote

import httpx
import jwt
from fastapi import Body, FastAPI, Request, Response, Security
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from prometheus_client import CollectorRegistry
from prometheus_fastapi_instrumentator import Instrumentator
from starlette.exceptions import HTTPException as StarletteHTTPException

# --- Bien moi truong (bat buoc, KHONG hardcode) -----------------------------
JWT_SECRET = os.getenv("JWT_SECRET")
if not JWT_SECRET or len(JWT_SECRET.strip()) < 32:
    raise RuntimeError("JWT_SECRET phải có ít nhất 32 ký tự")
JWT_ALG = "HS256"
JWT_ISSUER = os.getenv("JWT_ISSUER", "food-ordering-auth")

# Upstream URL: trong Docker dung ten service, chay local thi set env ve 127.0.0.1
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:3000").rstrip("/")
RESTAURANT_SERVICE_URL = os.getenv(
    "RESTAURANT_SERVICE_URL", "http://restaurant-service:3001"
).rstrip("/")
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://order-service:3002").rstrip(
    "/"
)
PAYMENT_SERVICE_URL = os.getenv(
    "PAYMENT_SERVICE_URL", "http://payment-service:3003"
).rstrip("/")
DELIVERY_SERVICE_URL = os.getenv(
    "DELIVERY_SERVICE_URL", "http://delivery-service:3004"
).rstrip("/")
NOTIFICATION_SERVICE_URL = os.getenv(
    "NOTIFICATION_SERVICE_URL", "http://notification-service:3005"
).rstrip("/")

# Header client gui len thi bo (chong gia mao danh tinh), gateway tu gan lai
STRIP_REQ_HEADERS = {
    "host",
    "content-length",
    "connection",
    "transfer-encoding",
    "x-request-id",
    "x-user-id",
    "x-user-role",
    "x-internal-key",
}
STRIP_RES_HEADERS = {
    "content-length",
    "transfer-encoding",
    "connection",
    "content-encoding",
}
bearer = HTTPBearer(auto_error=False)
ALL_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
        fastapi_app.state.http = client
        yield


app = FastAPI(title="Food Ordering API Gateway", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
Instrumentator(registry=CollectorRegistry()).instrument(app).expose(app)


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    if isinstance(exc.detail, dict):
        body = exc.detail
    else:
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(
            exc.status_code, "ERROR"
        )
        body = {"code": code, "message": str(exc.detail)}
    return JSONResponse(body, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    error = exc.errors()[0]
    field = ".".join(str(part) for part in error["loc"])
    return JSONResponse(
        {"code": "VALIDATION_ERROR", "message": f"{field}: {error['msg']}"},
        status_code=422,
    )


def _json_error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": code, "message": message})


def _verify_jwt(request: Request) -> tuple[str, str]:
    """Giai ma Bearer JWT, tra (user_id, role). Sai thi raise ValueError."""
    auth = request.headers.get("authorization")
    if not auth or not auth.lower().startswith("bearer "):
        raise ValueError("UNAUTHORIZED:Thieu Bearer token")
    token = auth.split(" ", 1)[1].strip()
    try:
        claims = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALG],
            issuer=JWT_ISSUER,
            options={"require": ["exp", "iss", "role"]},
        )
        if claims["role"] not in ("ADMIN", "CUSTOMER", "RESTAURANT_OWNER"):
            raise jwt.InvalidTokenError("Invalid role")
        if not (claims.get("user_id") or claims.get("sub")):
            raise jwt.InvalidTokenError("Missing user identifier")
    except jwt.ExpiredSignatureError:
        raise ValueError("TOKEN_EXPIRED:Token da het han")
    except jwt.PyJWTError:
        raise ValueError("UNAUTHORIZED:Token khong hop le")

    uid = claims.get("user_id") or claims.get("sub")
    if (
        not isinstance(uid, str)
        or not uid.strip()
        or not uid.isascii()
        or not uid.isprintable()
    ):
        raise ValueError("UNAUTHORIZED:Token khong co user")
    return str(uid), str(claims.get("role", "CUSTOMER"))


async def _forward(request: Request, base_url: str, require_auth: bool) -> Response:
    """Proxy request sang service dich, kem header dinh danh neu can auth."""
    extra_headers: dict[str, str] = {"X-Request-Id": str(uuid.uuid4())}
    if require_auth:
        try:
            uid, role = _verify_jwt(request)
        except ValueError as err:
            code, msg = str(err).split(":", 1)
            return _json_error(401, code, msg)
        extra_headers["X-User-Id"] = uid
        extra_headers["X-User-Role"] = role

    fwd_headers = {
        k: v for k, v in request.headers.items() if k.lower() not in STRIP_REQ_HEADERS
    }
    fwd_headers.update(extra_headers)

    path = request.url.path
    if any(part in (".", "..") for part in path.split("/")) or "\\" in path:
        return _json_error(400, "INVALID_PATH", "Đường dẫn không hợp lệ")
    target_url = base_url + quote(path, safe="/-._~")
    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"
    body = await request.body()

    try:
        client: httpx.AsyncClient = request.app.state.http
        # Không dùng cookie lưu trong client chung cho các người dùng khác nhau.
        outgoing = httpx.Request(
            request.method, target_url, headers=fwd_headers, content=body
        )
        upstream = await client.send(outgoing)
    except httpx.HTTPError as e:
        return _json_error(
            503,
            "SERVICE_UNAVAILABLE",
            f"Service dich khong phan hoi: {e.__class__.__name__}",
        )

    if upstream.is_error:
        try:
            error = upstream.json()
        except ValueError:
            error = None
        if not isinstance(error, dict) or not {"code", "message"} <= error.keys():
            return _json_error(
                upstream.status_code,
                "UPSTREAM_ERROR",
                f"Service trả về HTTP {upstream.status_code}",
            )

    res_headers = {
        k: v for k, v in upstream.headers.items() if k.lower() not in STRIP_RES_HEADERS
    }
    return Response(
        content=upstream.content, status_code=upstream.status_code, headers=res_headers
    )


@app.get("/health")
async def health():
    return {"status": "ok", "service": "api-gateway"}


@app.get("/api/v1/gateway/services", dependencies=[Security(bearer)])
async def gateway_services(request: Request):
    try:
        _verify_jwt(request)
    except ValueError as err:
        code, message = str(err).split(":", 1)
        return _json_error(401, code, message)

    targets = {
        "auth": AUTH_SERVICE_URL,
        "restaurant": RESTAURANT_SERVICE_URL,
        "order": ORDER_SERVICE_URL,
        "payment": PAYMENT_SERVICE_URL,
        "delivery": DELIVERY_SERVICE_URL,
        "notification": NOTIFICATION_SERVICE_URL,
    }

    async def probe(name: str, base: str) -> tuple[str, dict]:
        try:
            async with asyncio.timeout(2):
                response = await request.app.state.http.get(
                    f"{base}/health", timeout=2.0
                )
            return name, {
                "url": base,
                "reachable": response.is_success,
                "status": response.status_code,
            }
        except (httpx.HTTPError, TimeoutError) as e:
            return name, {
                "url": base,
                "reachable": False,
                "error": e.__class__.__name__,
            }

    results = await asyncio.gather(*(probe(k, v) for k, v in targets.items()))
    return {"gateway": "ok", "services": dict(results)}


@app.api_route("/internal/{path:path}", methods=ALL_METHODS, include_in_schema=False)
@app.api_route("/internal", methods=ALL_METHODS, include_in_schema=False)
async def block_internal():
    return _json_error(
        403, "FORBIDDEN", "Internal endpoints are not accessible via API Gateway"
    )


# Chỉ miễn JWT đúng phương thức và đường dẫn của từng callback.
# Payment Service chịu trách nhiệm kiểm tra chữ ký VNPAY.
PUBLIC_ROUTES = {
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/register"),
    ("GET", "/api/v1/payments/vnpay-return"),
    # VNPAY gửi IPN bằng GET; giữ cả POST cho trường hợp gọi thử bằng tay.
    ("GET", "/api/v1/payments/vnpay-ipn"),
    ("POST", "/api/v1/payments/vnpay-ipn"),
}

UPSTREAMS = {
    "auth": AUTH_SERVICE_URL,
    "restaurants": RESTAURANT_SERVICE_URL,
    "menu-items": RESTAURANT_SERVICE_URL,
    "orders": ORDER_SERVICE_URL,
    "payments": PAYMENT_SERVICE_URL,
    "deliveries": DELIVERY_SERVICE_URL,
}


async def proxy(request: Request, resource: str):
    base_url = UPSTREAMS.get(resource)
    if not base_url:
        return _json_error(404, "NOT_FOUND", "Không tìm thấy dịch vụ")
    route = (request.method, request.url.path.rstrip("/"))
    return await _forward(request, base_url, require_auth=route not in PUBLIC_ROUTES)


# Cho phép thử trực tiếp luồng xác thực từ Swagger của Gateway.
@app.post("/api/v1/auth/login", tags=["Auth"])
async def login(
    request: Request,
    body: Annotated[
        dict, Body(examples=[{"username": "customer1", "password": "123456"}])
    ],
):
    return await proxy(request, "auth")


@app.post(
    "/api/v1/auth/register",
    tags=["Auth"],
    status_code=201,
    dependencies=[Security(bearer)],
)
async def register(
    request: Request,
    body: Annotated[
        dict,
        Body(
            examples=[
                {
                    "username": "hao",
                    "password": "demo123",
                    "full_name": "Đức Hảo",
                    "email": "hao@example.com",
                    "phone": "0900000000",
                }
            ]
        ),
    ],
):
    """Đăng ký CUSTOMER công khai. Cần JWT của ADMIN để tạo tài khoản có quyền cao hơn."""
    return await proxy(request, "auth")


@app.get("/api/v1/auth/verify", tags=["Auth"], dependencies=[Security(bearer)])
async def verify(request: Request):
    return await proxy(request, "auth")


async def proxy_subpath(request: Request, resource: str, path: str):
    return await proxy(request, resource)


# Khai báo từng method để OpenAPI có operationId riêng biệt.
for method in ALL_METHODS:
    for route_path in ("/api/v1/{resource}", "/api/v1/{resource}/{path:path}"):
        app.add_api_route(
            route_path,
            proxy_subpath if "{path:path}" in route_path else proxy,
            methods=[method],
            dependencies=[Security(bearer)],
            tags=["Proxy"],
            description="Các nhóm API: " + ", ".join(UPSTREAMS),
            include_in_schema=method != "OPTIONS",
        )
