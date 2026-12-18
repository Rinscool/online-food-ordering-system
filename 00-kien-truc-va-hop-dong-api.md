# Final Project — Online Food Ordering System: Kiến trúc & Hợp đồng API

Nhóm 3 người (CS504070, HK1 2026-2027). Deadline: **thứ Bảy 19/12/2026**.
Tài liệu này là chuẩn duy nhất mọi service phải theo. Code mẫu tham khảo (pattern đã chạy
thật ở bài giữa kỳ): `~/workspace/ibanking/nhan-bai/full/` (gateway, auth, payment, otp)
và `~/workspace/soa-lab07/main.py`, `~/workspace/soa-lab08/main.py` (Lab 7/8).

## 1. Services & ports

| Service | Container / local port | DB (MySQL 8.0, 1 container, DB logic riêng) |
|---|---|---|
| api-gateway | 8000 | — |
| auth-service | 3000 | auth_db |
| restaurant-service | 3001 | restaurant_db |
| order-service | 3002 | order_db |
| payment-service | 3003 | payment_db |
| delivery-service | 3004 | delivery_db |
| notification-service | 3005 | — (stateless) |
| frontend (React + nginx) | 80 (host 3000) | — |
| mysql | 3306 (host 3307) | 5 DB trên |
| prometheus / grafana | 9090 / 3000 (host 9090 / 3006) | — |

Host chỉ map: gateway 8000, frontend 3000, mysql 3307, prometheus 9090, grafana 3006.
Service gọi nhau trong Docker qua tên service (`http://auth-service:3000`...).
Chạy local bằng uvicorn thì set env URL về `http://127.0.0.1:<port>`.

## 2. Quy ước chung (bắt buộc)

- Stack: Python 3.12 + FastAPI + httpx + SQLAlchemy (hoặc mysql-connector + SQL thuần
  như bài giữa kỳ — chọn 1, ghi rõ trong README của service).
- Lỗi trả về đúng 1 dạng: `{"code": "TEN_LOI", "message": "..."}` (KHÔNG dùng
  `{"detail": ...}` — đó là lỗi đã mắc ở bản nháp giữa kỳ).
- Auth: JWT HS256. Gateway verify JWT, gắn header `X-User-Id` + `X-User-Role`
  khi proxy xuống service. Các route `/api/v1/auth/login`, `/register`, `/health`,
  `/docs` không cần JWT. Role: `CUSTOMER`, `RESTAURANT_OWNER`, `ADMIN`.
- Internal API: header `x-internal-key: ${INTERNAL_API_KEY}` (chung cho mọi service).
  Tuition-service giữa kỳ dùng `X-Internal-Token` riêng — KHÔNG lặp lại, chuẩn hóa
  thành `x-internal-key` cho đồ án này.
- Env chung: `JWT_SECRET` (chung mọi service, >= 32 ký tự), `INTERNAL_API_KEY` (chung),
  `DB_HOST=mysql`, `DB_PORT=3306`, `DB_USER=root`, `DB_PASSWORD=${MYSQL_ROOT_PASSWORD}`,
  `DB_NAME=<db của service>`. Mỗi service đọc upstream URL từ env, vd:
  `AUTH_SERVICE_URL`, `RESTAURANT_SERVICE_URL`, `ORDER_SERVICE_URL`,
  `PAYMENT_SERVICE_URL`, `DELIVERY_SERVICE_URL`, `NOTIFICATION_SERVICE_URL`,
  default = tên service Docker, vd `http://auth-service:3000`.
- Timeout gọi service khác: 3–5s. Lỗi kết nối/timeout → 503 `SERVICE_UNAVAILABLE`
  với message rõ ràng, KHÔNG để crash. Dùng `Decimal` cho tiền, JSON trả số.
- Mỗi service có: `main.py`, `requirements.txt`, `Dockerfile`, `db/init.sql`
  (tạo DB + bảng + seed tối thiểu), `README.md` ngắn (cách chạy + endpoint).

## 3. Auth Service (Hảo) — auth_db

Bảng `users` (id VARCHAR(36) PK, username UNIQUE, password_hash PBKDF2-HMAC-SHA256,
full_name, phone, email UNIQUE, address, role ENUM CUSTOMER/RESTAURANT_OWNER/ADMIN,
created_at) + `auth_accounts` gộp chung vào `users` (không tách 2 bảng như giữa kỳ).
Seed: admin/admin123 (ADMIN), owner1/123456 (RESTAURANT_OWNER),
customer1/123456 (CUSTOMER). Mật khẩu mẫu đều băm, KHÔNG lưu plaintext.

- `POST /api/v1/auth/register` {username, password, full_name, email, phone,
  address?, role?=CUSTOMER} → 201 {userId, username, role}
- `POST /api/v1/auth/login` {username, password} → 200
  {accessToken, tokenType: "Bearer", expiresIn: 3600, userId, username, role}
- `GET /api/v1/auth/verify` (Bearer) → 200 {userId, username, role}
- `GET /internal/users/{user_id}` (x-internal-key) →
  {id, username, fullName, email, phone, address, role} (404 nếu không có)

## 4. API Gateway (Hảo) — port 8000

Proxy bằng httpx, prefix: `/api/v1/auth` → auth-service, `/api/v1/restaurants`
→ restaurant-service, `/api/v1/orders` → order-service, `/api/v1/payments`
→ payment-service, `/api/v1/deliveries` → delivery-service.
Verify JWT (trừ login/register/health/docs), gắn `X-User-Id`, `X-User-Role`.
`GET /health` → {status: "ok"}. `GET /api/v1/gateway/services` → trạng thái
từng service (gọi /health từng service, timeout 2s, service chết thì báo down
chứ không crash gateway). CORS `*`. JWT_SECRET lấy từ env, KHÔNG hardcode.

## 5. Restaurant Service (Bảo) — restaurant_db

Bảng `restaurants` (id VARCHAR(36) PK, owner_id, name, address, phone,
description, latitude DECIMAL(10,7), longitude DECIMAL(10,7), is_open TINYINT,
created_at) + `menu_items` (id VARCHAR(36) PK, restaurant_id FK→restaurants.id,
name, description, price DECIMAL(12,0), category, image_url, is_available TINYINT,
created_at). Seed: 3 nhà hàng (Cơm Gà Bà Buội, Bún Chả Hà Nội, Trà Sữa Toco),
mỗi quán 4 món (tổng 12 món, giá 15000–65000, 1 món is_available=0 để test).

- `GET /api/v1/restaurants` (?search=, ?is_open=) → [{id, name, address, phone,
  description, isOpen, itemCount}]
- `GET /api/v1/restaurants/{id}` → chi tiết + menu
- `POST /api/v1/restaurants` (ADMIN/OWNER) {name, address, phone, description,
  latitude, longitude} → 201
- `PUT /api/v1/restaurants/{id}` (ADMIN/chủ quán) {is_open, ...} → 200
- `GET /api/v1/restaurants/{id}/menu` → [menu items]
- `POST /api/v1/restaurants/{id}/menu` (ADMIN/chủ quán) {name, description,
  price, category, image_url?} → 201
- `PUT /api/v1/menu-items/{item_id}` (ADMIN/chủ quán) {price?, is_available?,
  name?, description?} → 200
- `GET /internal/menu-items/{item_id}` (x-internal-key) → {id, restaurantId,
  name, price, isAvailable} (404 nếu không có)

## 6. Order Service (Bảo) — order_db

Bảng `orders` (id VARCHAR(36) PK, user_id, restaurant_id, delivery_address,
note, subtotal DECIMAL(12,0), delivery_fee DECIMAL(12,0), total DECIMAL(12,0),
status ENUM PENDING_PAYMENT/PAID/PREPARING/DELIVERING/DELIVERED/CANCELLED,
payment_id, failure_reason, created_at, updated_at) + `order_items`
(id, order_id FK, menu_item_id, item_name, unit_price DECIMAL(12,0),
quantity, line_total DECIMAL(12,0)).
Luồng tạo đơn (Saga đơn giản, thứ tự bắt buộc):
1. Gọi `GET /internal/menu-items/{id}` từng món: không tồn tại → 404,
   isAvailable=0 → 400 `ITEM_UNAVAILABLE`. Giá lấy từ Restaurant Service.
2. Gọi `POST /internal/deliveries/quote` lấy delivery_fee.
3. Tạo order PENDING_PAYMENT (subtotal + fee = total).
4. Gọi `POST /internal/payments` {order_id, user_id, amount: total,
   restaurant_id, delivery_address, customer_email} → payment_id +
   payment_url. 3 field cuối bắt buộc gửi kèm: Payment Service cần chúng để
   sau khi SUCCESS thì tạo shipment (delivery) + gửi mail; thiếu thì đơn vẫn
   thanh toán được nhưng không tạo shipment/không gửi mail. Nếu payment-service
   lỗi → order → CANCELLED + failure_reason, trả 502.
5. Gọi `POST /internal/notify` (fire-and-forget, lỗi thì chỉ log, không fail đơn).

- `POST /api/v1/orders` (auth) {restaurant_id, items: [{menu_item_id, quantity}],
  delivery_address, note?} → 201 {orderId, restaurantId, items, subtotal,
  deliveryFee, total, status: "PENDING_PAYMENT", paymentId, paymentUrl}
- `GET /api/v1/orders` (auth, đơn của mình; ADMIN xem hết) → [orders]
- `GET /api/v1/orders/{id}` (auth, chủ đơn hoặc ADMIN) → chi tiết + items
- `POST /api/v1/orders/{id}/cancel` (auth, chỉ khi PENDING_PAYMENT hoặc PAID
  chưa sang PREPARING) → 200 {status: "CANCELLED"} (sai trạng thái → 409)
- `PUT /internal/orders/{id}/status` (x-internal-key) {status, failure_reason?}
  — payment/delivery gọi để chuyển PAID → PREPARING → DELIVERING → DELIVERED.
  Chuyển trạng thái sai thứ tự → 409.

## 7. Payment Service (Trí) — payment_db

Bảng `transactions` (id VARCHAR(36) PK, order_id UNIQUE, user_id,
amount DECIMAL(12,0), method ENUM VNPAY/MOCK, status ENUM PENDING/SUCCESS/FAILED,
vnpay_txn_ref, provider_response TEXT, created_at, updated_at).
Provider abstraction: `VNPAY_TMN_CODE` + `VNPAY_HASH_SECRET` + `VNPAY_URL`
(sandbox `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html`) có đủ trong env
thì dùng VNPAY thật (tạo URL thanh toán có chữ ký HMAC-SHA512 theo đúng spec
VNPAY, verify hash ở return/IPN). Chưa có credentials thì chạy MOCK:
payment_url trỏ về `POST /api/v1/payments/mock-pay/{transaction_id}` để demo.

- `POST /internal/payments` (x-internal-key) {order_id, user_id, amount} → 201
  {transactionId, orderId, amount, status: "PENDING", paymentUrl, method}
- `POST /api/v1/payments` (auth) {order_id, amount} → như trên (user_id lấy
  từ X-User-Id)
- `GET /api/v1/payments/{transaction_id}` → chi tiết giao dịch
- `GET /api/v1/payments/order/{order_id}` → giao dịch của đơn
- `POST /api/v1/payments/mock-pay/{transaction_id}` (chỉ khi method=MOCK) →
  SUCCESS, gọi order-service `PUT /internal/orders/{id}/status` {status: PAID},
  gọi delivery `POST /internal/deliveries` tạo shipment, gọi notify.
- `GET /api/v1/payments/vnpay-return` (VNPAY redirect, query params, verify
  hash) → cập nhật SUCCESS/FAILED + gọi order/delivery/notify như mock-pay,
  trả JSON {transactionId, status} (demo không cần trang HTML).
- `POST /api/v1/payments/vnpay-ipn` (VNPAY server callback, verify hash) →
  {RspCode: "00", Message: "Confirm Success"} hoặc "97" khi sai hash.

## 8. Delivery Service (Trí) — delivery_db

Bảng `deliveries` (id VARCHAR(36) PK, order_id UNIQUE, restaurant_id,
delivery_address, courier_name, fee DECIMAL(12,0), distance_km DECIMAL(5,2),
estimated_minutes INT, status ENUM CREATED/PICKED_UP/DELIVERING/DELIVERED/CANCELLED,
created_at, updated_at).
Phí mock (ghi rõ trong README là mock, GHN thật là việc tương lai):
distance_km = 2 + (hash(order_id) % 8), fee = 15000 + 5000 * distance_km,
estimated = 15 + 5 * distance_km. Courier: chọn xoay vòng trong
["Anh Tuấn", "Chị Lan", "Anh Minh"].

- `POST /internal/deliveries/quote` (x-internal-key) {restaurant_id,
  delivery_address} → {fee, distanceKm, estimatedMinutes}
- `POST /internal/deliveries` (x-internal-key) {order_id, restaurant_id,
  delivery_address} → 201 {deliveryId, orderId, status: "CREATED", fee,
  courierName, estimatedMinutes}
- `GET /api/v1/deliveries/order/{order_id}` (auth) → trạng thái giao hàng
- `PUT /api/v1/deliveries/{id}/status` (auth ADMIN/courier, hoặc x-internal-key)
  {status} → 200; DELIVERED thì gọi order-service
  `PUT /internal/orders/{id}/status` {status: DELIVERED}. Sai thứ tự → 409.

## 9. Notification Service (Trí) — stateless, port 3005

- `POST /internal/notify` (x-internal-key) {to_email, subject, body} → 200
  {sent: true/false, channel: "smtp"|"console"}. SMTP env: `SMTP_HOST`
  (default smtp.gmail.com), `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASS`
  (app password). Chưa set SMTP_* thì in ra console dạng `[DEV MAIL]`
  (pattern như OTP DEV_MAIL ở giữa kỳ) và trả sent=false, KHÔNG fail request.
- Order Service gọi notify ở 3 điểm: đơn tạo xong, thanh toán xong, giao xong.
  Lỗi notify không được làm fail luồng chính.

## 10. Frontend (Bảo) — React + Vite (tái dùng khung iBanking)

Tái dùng cấu trúc frontend iBanking (`~/workspace/ibanking/nhan-bai/full/`,
thư mục frontend): `src/api/index.js` (adapter camelCase↔snake_case, giữ mock
mode), `src/pages/`, `src/App.jsx`. Các màn: Đăng nhập/Đăng ký, Danh sách nhà
hàng, Chi tiết quán + menu + giỏ hàng, Thanh toán (mở payment_url), Đơn của tôi
+ theo dõi giao hàng, Quản lý quán/menu (OWNER/ADMIN). `.env`:
`VITE_API_BASE_URL=http://localhost:8000`, `VITE_USE_MOCK=false`.
KHÔNG làm tính năng ngoài danh sách này.

## 11. DevOps & giám sát (Bảo — Muse ráp sau khi có code service)

- `docker-compose.yml`: mysql + 7 service + gateway + frontend + prometheus
  + grafana (tham khảo `~/workspace/ibanking/compose/docker-compose.yml`).
- Mỗi service expose `/metrics` (dùng `prometheus-fastapi-instrumentator`)
  + `/health`. Prometheus scrape tất cả, Grafana dashboard mẫu
  (request count, latency, error rate theo service).
- ngrok: demo chạy `ngrok http 8000`, ghi URL vào README, KHÔNG commit token.
- GitHub repo riêng cho đồ án cuối kỳ (KHÔNG dùng chung repo iBanking).
- Kiểm thử: mỗi service tối thiểu 1 file test cho luồng chính
  (vd `tests/test_order_flow.py`); chạy bằng pytest, ghi kết quả vào báo cáo.
