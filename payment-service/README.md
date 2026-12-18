# Payment Service (port 3003)

Dịch vụ thanh toán: tạo giao dịch từ Order Service, tạo URL thanh toán
VNPAY sandbox hoặc MOCK để demo. Sau khi thanh toán xong: cập nhật đơn
→ PAID, tạo shipment ở Delivery Service, gửi mail qua Notification Service.

## Chạy local

```bash
pip install -r requirements.txt
uvicorn main:app --port 3003
```

Cần MySQL chạy trước (mặc định `localhost:3306`, DB `payment_db`, xem
`db/init.sql`). Chạy bằng Docker thì set `DB_HOST=mysql`.

## Env

| Biến | Mặc định | Ghi chú |
|---|---|---|
| DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME | localhost:3306 / root / root / payment_db | Có thể dùng `DATABASE_URL` thay |
| INTERNAL_API_KEY | (trống) | Key nội bộ, phải trùng các service khác |
| ORDER_SERVICE_URL | http://order-service:3002 | |
| DELIVERY_SERVICE_URL | http://delivery-service:3004 | |
| NOTIFICATION_SERVICE_URL | http://notification-service:3005 | |
| PUBLIC_BASE_URL | http://localhost:8000 | Gốc URL cho mock payment_url |
| VNPAY_TMN_CODE / VNPAY_HASH_SECRET | (trống) | Có đủ 2 cái → dùng VNPAY thật, không thì MOCK |
| VNPAY_URL | https://sandbox.vnpayment.vn/paymentv2/vpcpay.html | |
| VNPAY_RETURN_URL | http://localhost:8000/api/v1/payments/vnpay-return | |

## Endpoints

| Method | Path | Ghi chú |
|---|---|---|
| POST | /internal/payments | x-internal-key; body {order_id, user_id?, amount, restaurant_id?, delivery_address?, customer_email?}; 1 đơn chỉ có 1 giao dịch (gọi lại trả giao dịch cũ) |
| POST | /api/v1/payments | Như trên, user_id lấy từ header X-User-Id (gateway gắn) |
| GET | /api/v1/payments/{transaction_id} | Chi tiết giao dịch |
| GET | /api/v1/payments/order/{order_id} | Giao dịch của đơn |
| POST | /api/v1/payments/mock-pay/{transaction_id} | Chỉ khi method=MOCK → SUCCESS + gọi order/delivery/notify |
| GET | /api/v1/payments/vnpay-return | VNPAY redirect về, verify hash HMAC-SHA512 |
| GET/POST | /api/v1/payments/vnpay-ipn | VNPAY server callback, trả RspCode 00/01/02/04/97 |
| GET | /health, /metrics | |

## Lưu ý

- Lỗi trả đúng 1 dạng `{"code": "...", "message": "..."}`.
- Tiền dùng `Decimal`, JSON trả số nguyên (VND).
- VNPAY: `vnp_TxnRef` là mã hex duy nhất của giao dịch; `vnp_Amount` =
  số tiền × 100; chữ ký HMAC-SHA512 trên chuỗi param đã sort, giá trị
  encode bằng `quote_plus`.
- Để mock-pay tạo được shipment và gửi được mail, Order Service nên gửi
  kèm `restaurant_id`, `delivery_address`, `customer_email` khi gọi
  POST /internal/payments (xem thêm trong báo cáo — khoảng trống hợp đồng).
  Thiếu thì payment vẫn SUCCESS, chỉ log cảnh báo và bỏ qua bước đó.

## Chạy test

```bash
pip install pytest email-validator
python -m pytest tests -q
```

Test dùng SQLite tạm và giả lập các service khác, không cần MySQL/Docker.

## Ghi chú thay đổi

- `GET /api/v1/payments/{transaction_id}` khai báo cuối file để không nuốt route `vnpay-return` / `vnpay-ipn`.
- `vnp_CreateDate` tính theo GMT+7 và có `vnp_ExpireDate` (15 phút).
- Chuyển `SUCCESS` bằng `UPDATE ... WHERE status != 'SUCCESS'` (nguyên tử): `vnpay-return` và `vnpay-ipn` tới cùng lúc chỉ 1 request tạo shipment/gửi mail.
- Tạo trùng `order_id` đồng thời: bắt `IntegrityError` (UNIQUE) → trả giao dịch cũ, không 500.
- `GET /api/v1/payments/{id}`, `GET /api/v1/payments/order/{id}`, `POST /api/v1/payments/mock-pay/{id}` chỉ cho **chủ giao dịch hoặc ADMIN** (dựa `X-User-Id`/`X-User-Role` do gateway gắn; thiếu header → 401, người khác → 403).
