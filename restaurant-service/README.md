# Restaurant Service — Final Project CS504070

Quản lý nhà hàng + menu. Stack: Python 3.12 + FastAPI + SQLAlchemy + MySQL 8.0
(theo hợp đồng `00-kien-truc-va-hop-dong-api.md` mục 5).

## Chạy local

```bash
pip install -r requirements.txt
# MySQL chạy local ở 127.0.0.1:3306, tạo DB bằng db/init.sql trước
# (hoặc chạy bằng docker-compose ở thư mục gốc của đồ án)
DB_HOST=127.0.0.1 DB_NAME=restaurant_db uvicorn app.main:app --port 3001
```

Swagger: http://127.0.0.1:3001/docs — Health: `/health` — Metrics: `/metrics`.

## Env

| Biến | Mặc định | Ghi chú |
|---|---|---|
| `DB_HOST` / `DB_PORT` / `DB_USER` / `DB_PASSWORD` / `DB_NAME` | localhost / 3306 / root / root / restaurant_db | |
| `INTERNAL_API_KEY` | dev-internal-token | Header `x-internal-key` cho API nội bộ |
| `CORS_ORIGINS` | `*` | |

## Endpoints

| Method | Path | Quyền |
|---|---|---|
| GET | `/api/v1/restaurants?search=&is_open=` | ai cũng được (qua gateway) |
| GET | `/api/v1/restaurants/{id}` | chi tiết + menu |
| POST | `/api/v1/restaurants` | ADMIN / RESTAURANT_OWNER |
| PUT | `/api/v1/restaurants/{id}` | ADMIN / chủ quán đó |
| GET | `/api/v1/restaurants/{id}/menu` | — |
| POST | `/api/v1/restaurants/{id}/menu` | ADMIN / chủ quán đó |
| PUT | `/api/v1/menu-items/{item_id}` | ADMIN / chủ quán đó |
| GET | `/internal/menu-items/{item_id}` | `x-internal-key` (Order Service gọi) |

Lỗi trả về 1 dạng duy nhất: `{"code": "...", "message": "..."}`.

## Seed data

3 nhà hàng (Cơm Gà Bà Buội, Bún Chả Hà Nội, Trà Sữa Toco), mỗi quán 4 món
(tổng 12 món, giá 15000–65000). Món `Chả cốm` có `is_available=0` để test
luồng `ITEM_UNAVAILABLE` ở Order Service. Id món/nhà hàng cố định trong
`db/init.sql` để test tham chiếu được. `owner_id` seed là `'owner1'`
(demo); tạo quán mới qua API thì `owner_id` lấy theo `X-User-Id` của chủ quán.
