# Order Service — Final Project CS504070

Tạo đơn hàng + Saga thanh toán. Stack: Python 3.12 + FastAPI + SQLAlchemy +
MySQL 8.0 (theo hợp đồng `00-kien-truc-va-hop-dong-api.md` mục 6).

## Chạy local

```bash
pip install -r requirements.txt
# MySQL chạy local ở 127.0.0.1:3306, tạo DB bằng db/init.sql trước
# (hoặc chạy bằng docker-compose ở thư mục gốc của đồ án)
DB_HOST=127.0.0.1 DB_NAME=order_db uvicorn app.main:app --port 3002
```

Swagger: http://127.0.0.1:3002/docs — Health: `/health` — Metrics: `/metrics`.

## Env

| Biến | Mặc định | Ghi chú |
|---|---|---|
| `DB_HOST` / `DB_PORT` / `DB_USER` / `DB_PASSWORD` / `DB_NAME` | localhost / 3306 / root / root / order_db | |
| `INTERNAL_API_KEY` | dev-internal-token | Header `x-internal-key` (gọi service khác + nhận API nội bộ) |
| `RESTAURANT_SERVICE_URL` | http://restaurant-service:3001 | Bước 1 Saga: check món |
| `DELIVERY_SERVICE_URL` | http://delivery-service:3004 | Bước 2 Saga: báo giá ship |
| `PAYMENT_SERVICE_URL` | http://payment-service:3003 | Bước 4 Saga: tạo giao dịch |
| `NOTIFICATION_SERVICE_URL` | http://notification-service:3005 | Bước 5 Saga: notify |
| `AUTH_SERVICE_URL` | http://auth-service:3000 | Lấy email user để notify (best-effort) |
| `CORS_ORIGINS` | `*` | |

Chạy local bằng uvicorn thì set các `*_SERVICE_URL` về `http://127.0.0.1:<port>`.

## Endpoints

| Method | Path | Ghi chú |
|---|---|---|
| POST | `/api/v1/orders` | Tạo đơn (Saga 5 bước), 201 |
| GET | `/api/v1/orders` | Đơn của mình; ADMIN xem hết |
| GET | `/api/v1/orders/{id}` | Chủ đơn hoặc ADMIN |
| POST | `/api/v1/orders/{id}/cancel` | Chỉ khi PENDING_PAYMENT / PAID, sai trạng thái → 409 |
| PUT | `/internal/orders/{id}/status` | `x-internal-key`; sai thứ tự trạng thái → 409 |

Lỗi trả về 1 dạng duy nhất: `{"code": "...", "message": "..."}`.

## Luồng tạo đơn (Saga)

1. Check từng món qua Restaurant Service (giá lấy từ đó, không tin giá client gửi;
   món không tồn tại → 404, hết hàng → 400 `ITEM_UNAVAILABLE`).
2. Lấy phí ship qua Delivery Service.
3. Tạo order `PENDING_PAYMENT` (order + items trong 1 transaction).
4. Tạo giao dịch qua Payment Service → `paymentId` + `paymentUrl`.
   Payment lỗi → order → `CANCELLED` + `failure_reason`, trả 502.
5. Notify fire-and-forget (lỗi chỉ log, không fail đơn).
   Email lấy qua Auth Service `GET /internal/users/{id}` (best-effort).

## Trạng thái đơn

`PENDING_PAYMENT → PAID → PREPARING → DELIVERING → DELIVERED`.
Hủy được từ `PENDING_PAYMENT` và `PAID`. `DELIVERED` / `CANCELLED` là trạng thái cuối.
Chuyển trạng thái dùng UPDATE có điều kiện theo trạng thái hiện tại
(pattern như `mark-paid` giữa kỳ) nên 2 request cùng lúc không làm sai thứ tự.
