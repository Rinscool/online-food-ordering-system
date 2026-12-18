"""Kết nối MySQL cho Restaurant Service (pattern như Tuition Service giữa kỳ)."""
import os
from urllib.parse import quote_plus

from sqlalchemy import create_engine


def _database_url() -> str:
    user = os.getenv("DB_USER", "root")
    password = quote_plus(os.getenv("DB_PASSWORD", "root"))
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "3306")
    name = os.getenv("DB_NAME", "restaurant_db")
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"


# pool_pre_ping: tự kiểm tra kết nối trước khi dùng
engine = create_engine(
    _database_url(),
    pool_size=10,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=1800,
)
