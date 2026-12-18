# Ghi chú gửi Bảo — phần Trí: payment-service, delivery-service, notification-service

Mỗi service có `main.py`, `Dockerfile`, `requirements.txt` (đã ghim phiên bản), `README.md`, `tests/` (pytest: 13 + 8 + 5 test, đều pass). Port 3003 / 3004 / 3005. DB: `payment_db`, `delivery_db` (có `db/init.sql`); notification không dùng DB.

## Các thay đổi so với bản trước (cần biết khi ráp)
1. Route `GET /api/v1/payments/{id}` đã chuyển xuống cuối file để không nuốt `vnpay-return` / `vnpay-ipn`.
2. `vnp_CreateDate` giờ GMT+7 + `vnp_ExpireDate` 15 phút.
3. Delivery đồng bộ trạng thái sang Order: PICKED_UP → PREPARING, DELIVERING → DELIVERING, DELIVERED → DELIVERED (Order phải chấp nhận các bước này; gọi lại cùng trạng thái phải trả 200).
4. `GET /api/v1/payments/{id}`, `/payments/order/{id}` và `POST /payments/mock-pay/{id}` chỉ cho chủ giao dịch hoặc ADMIN, dựa `X-User-Id` / `X-User-Role` → **gateway phải verify JWT rồi gắn 2 header này** (thiếu header → 401).
5. Thêm `cryptography` vào requirements (pymysql cần để đăng nhập MySQL 8).
6. Chống race: SUCCESS chuyển nguyên tử (IPN + return cùng lúc không tạo shipment/mail 2 lần); tạo trùng `order_id` trả bản cũ thay vì 500.

## Việc phía Order / Gateway cần làm
- Order gọi `POST /internal/payments` kèm đủ `order_id, user_id, amount, restaurant_id, delivery_address, customer_email`. Thiếu 3 field cuối thì vẫn SUCCESS nhưng không tạo shipment/mail.
- Payment trả `transactionId` → Order lưu thành `payment_id`.
- Gateway: để `/api/v1/payments/vnpay-return` và `vnpay-ipn` **không cần JWT** (VNPAY gọi, không có token).
- Mail "thanh toán xong" do Payment gửi; Order chỉ cần gửi mail "đã nhận đơn" và "giao xong" để khỏi trùng.

## Env
Chung: `INTERNAL_API_KEY`, `DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME`, `ORDER_SERVICE_URL`, `DELIVERY_SERVICE_URL`, `NOTIFICATION_SERVICE_URL`.
- VNPAY thật: `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_RETURN_URL`, `PUBLIC_BASE_URL` (ngrok). Bỏ trống → MOCK.
- Mail thật: `SMTP_USER`, `SMTP_PASS` (Gmail app password). Bỏ trống → in `[DEV MAIL]`.
- Không commit key lên repo.
