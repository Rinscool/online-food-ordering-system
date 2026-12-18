"""Auth Service — Online Food Ordering System."""

import hashlib
import hmac
import os
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CollectorRegistry
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import URL, DateTime, String, create_engine, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

# --- Bien moi truong (bat buoc, KHONG hardcode) -----------------------------
JWT_SECRET = os.getenv("JWT_SECRET")
if not JWT_SECRET or len(JWT_SECRET.strip()) < 32:
    raise RuntimeError("JWT_SECRET phải có ít nhất 32 ký tự")
JWT_ALG = "HS256"
JWT_EXPIRE_SECONDS = int(os.getenv("JWT_EXPIRE_SECONDS", "3600"))
JWT_ISSUER = os.getenv("JWT_ISSUER", "food-ordering-auth")

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY")
if not INTERNAL_API_KEY or not INTERNAL_API_KEY.strip():
    raise RuntimeError("INTERNAL_API_KEY chua duoc dat trong bien moi truong")

# DB: uu tien DATABASE_URL, neu khong co thi rap tu DB_HOST/DB_PORT/...
DATABASE_URL = os.getenv("DATABASE_URL") or URL.create(
    "mysql+pymysql",
    username=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", "root"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "3306")),
    database=os.getenv("DB_NAME", "auth_db"),
    query={"charset": "utf8mb4"},
)

PBKDF2_ITERATIONS = 100_000
ROLES = ("CUSTOMER", "RESTAURANT_OWNER", "ADMIN")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    try:
        yield
    finally:
        engine.dispose()


bearer = HTTPBearer(auto_error=False)
app = FastAPI(title="Auth Service", version="1.1.0", lifespan=lifespan)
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


# --- Loi tra ve dung 1 dang {"code": ..., "message": ...} -------------------
def api_error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


@app.exception_handler(OperationalError)
@app.exception_handler(PoolTimeout)
async def database_unavailable(request: Request, exc: Exception):
    return JSONResponse(
        {"code": "SERVICE_UNAVAILABLE", "message": "Không thể truy cập auth_db"},
        status_code=503,
    )


# --- Password: PBKDF2-HMAC-SHA256 (giong pattern bai giua ky) --------------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iter_str, salt_hex, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iter_str)
        )
        return hmac.compare_digest(digest.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


# --- DB ----------------------------------------------------------------------
def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    username: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="CUSTOMER")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )


def seed_users() -> None:
    """Seed 3 tai khoan mau khi bang users dang rong (mat khau da bam)."""
    with SessionLocal() as db:
        if db.scalar(select(User).limit(1)) is not None:
            return
        db.add_all(
            [
                User(
                    username="admin",
                    password_hash=hash_password("admin123"),
                    full_name="Quan tri vien",
                    phone="0900000001",
                    email="admin@food.local",
                    address="",
                    role="ADMIN",
                ),
                User(
                    username="owner1",
                    password_hash=hash_password("123456"),
                    full_name="Chu quan mau",
                    phone="0900000002",
                    email="owner1@food.local",
                    address="",
                    role="RESTAURANT_OWNER",
                ),
                User(
                    username="customer1",
                    password_hash=hash_password("123456"),
                    full_name="Khach hang mau",
                    phone="0900000003",
                    email="customer1@food.local",
                    address="",
                    role="CUSTOMER",
                ),
            ]
        )
        db.commit()


def init_db() -> None:
    Base.metadata.create_all(engine)
    seed_users()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# --- Request / Response -------------------------------------------------------
Database = Annotated[Session, Depends(get_db)]
BearerToken = Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)

    @field_validator(
        "username", "full_name", "phone", check_fields=False, mode="before"
    )
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class RegisterReq(Credentials):
    full_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr = Field(max_length=100)
    phone: str = Field(..., min_length=1, max_length=20)
    address: str | None = Field(default=None, max_length=255)
    role: str = Field(default="CUSTOMER")


class Identity(BaseModel):
    userId: str
    username: str
    role: str


class LoginResponse(Identity):
    accessToken: str
    tokenType: str
    expiresIn: int


class UserPublic(BaseModel):
    id: str
    username: str
    fullName: str
    email: str
    phone: str
    address: str | None
    role: str


def _check_internal_key(x_internal_key: str | None) -> None:
    if not x_internal_key or not hmac.compare_digest(
        x_internal_key.encode(), INTERNAL_API_KEY.encode()
    ):
        raise api_error(403, "FORBIDDEN", "Invalid internal key")


# --- Endpoints -----------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok", "service": "auth-service"}


@app.post("/api/v1/auth/register", status_code=201, response_model=Identity)
def register(
    body: RegisterReq,
    credentials: BearerToken,
    db: Database,
):
    """Đăng ký khách hàng. Chỉ ADMIN được tạo tài khoản có quyền cao hơn."""
    if body.role not in ROLES:
        raise api_error(400, "INVALID_ROLE", f"Role phai la 1 trong {', '.join(ROLES)}")
    if body.role != "CUSTOMER" and (
        not credentials or decode_token(credentials.credentials)["role"] != "ADMIN"
    ):
        raise api_error(403, "FORBIDDEN", "Chỉ ADMIN được tạo tài khoản có quyền này")
    if db.scalar(select(User).where(User.username == body.username)):
        raise api_error(409, "USER_EXISTS", "Username da ton tai")
    if db.scalar(select(User).where(User.email == body.email)):
        raise api_error(409, "USER_EXISTS", "Email da ton tai")

    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        phone=body.phone,
        email=body.email,
        address=body.address,
        role=body.role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise api_error(409, "USER_EXISTS", "Username hoặc email đã tồn tại")
    return {"userId": user.id, "username": user.username, "role": user.role}


@app.post("/api/v1/auth/login", response_model=LoginResponse)
def login(body: Credentials, db: Database):
    """Dang nhap, tra JWT HS256 (het han sau 3600s)."""
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not verify_password(body.password, user.password_hash):
        raise api_error(401, "INVALID_CREDENTIALS", "Sai ten dang nhap hoac mat khau")

    now = datetime.now(UTC)
    claims = {
        "sub": user.id,
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "iss": JWT_ISSUER,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=JWT_EXPIRE_SECONDS)).timestamp()),
    }
    token = jwt.encode(claims, JWT_SECRET, algorithm=JWT_ALG)
    return {
        "accessToken": token,
        "tokenType": "Bearer",
        "expiresIn": JWT_EXPIRE_SECONDS,
        "userId": user.id,
        "username": user.username,
        "role": user.role,
    }


def decode_token(token: str) -> dict:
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
        raise api_error(401, "TOKEN_EXPIRED", "Token da het han")
    except jwt.PyJWTError:
        raise api_error(401, "UNAUTHORIZED", "Token khong hop le")
    return claims


@app.get("/api/v1/auth/verify", response_model=Identity)
def verify(credentials: BearerToken):
    if not credentials:
        raise api_error(401, "UNAUTHORIZED", "Thiếu Bearer token")
    claims = decode_token(credentials.credentials)
    return {
        "userId": claims.get("user_id") or claims.get("sub"),
        "username": claims.get("username", ""),
        "role": claims.get("role", "CUSTOMER"),
    }


@app.get("/internal/users/{user_id}", response_model=UserPublic)
def get_internal_user(
    user_id: str, db: Database, x_internal_key: Annotated[str | None, Header()] = None
):
    """Service khac goi de lay thong tin user (can x-internal-key)."""
    _check_internal_key(x_internal_key)
    user = db.get(User, user_id)
    if user is None:
        raise api_error(404, "USER_NOT_FOUND", "Khong tim thay nguoi dung")
    return UserPublic(
        id=user.id,
        username=user.username,
        fullName=user.full_name,
        email=user.email,
        phone=user.phone,
        address=user.address,
        role=user.role,
    )
