# Chạy toàn bộ hệ thống Food Ordering bằng Docker Compose

Chuẩn duy nhất: `00-kien-truc-va-hop-dong-api.md`. File compose và
`.env.example` nằm ở thư mục gốc của đồ án (`final-project/`).

## 1. Chuẩn bị

1. Cài **Docker Desktop** (bật WSL 2) rồi mở Docker Desktop lên.
2. Trong thư mục gốc `final-project/`, copy `.env.example` thành `.env`:
   `Copy-Item .env.example .env` (PowerShell). Giá trị mặc định đủ chạy
   demo; trước khi demo công khai thì đổi `JWT_SECRET`,
   `INTERNAL_API_KEY`, `MYSQL_ROOT_PASSWORD`.
3. Kiểm tra trong thư mục gốc có đủ: `auth-service`, `api-gateway`,
   `restaurant-service`, `order-service`, `payment-service`,
   `delivery-service`, `notification-service`, `frontend`, `monitoring`,
   `docker-compose.yml`, `.env`.

## 2. Chạy

Trong thư mục gốc `final-project/`:

```
docker compose up --build
```

Lần đầu build hơi lâu (tải image Python/MySQL/node + cài thư viện).
Khi thấy các service đều lên thì mở:

| Mở ở | Địa chỉ | Để làm gì |
|---|---|---|
| Frontend | http://localhost:3000 | Đăng nhập, xem quán, đặt món, theo dõi đơn |
| API Gateway | http://localhost:8000/docs | Swagger của toàn hệ thống |
| Prometheus | http://localhost:9090 | Kiểm tra target nào đang scrape được |
| Grafana | http://localhost:3006 (admin / mật khẩu trong `.env`) | Dashboard "Food Ordering — Services" |

Dừng: `Ctrl + C`, rồi `docker compose down`.
Chạy lại sau khi sửa code: `docker compose up --build`.
Xóa sạch dữ liệu để seed lại từ đầu: `docker compose down -v`
(MySQL chỉ chạy `db/init.sql` khi volume `mysql-data` chưa tồn tại).

## 3. Tài khoản demo (đã seed sẵn, không cần đăng ký)

| Tài khoản | Mật khẩu | Quyền |
|---|---|---|
| `admin` | `admin123` | ADMIN |
| `owner1` | `123456` | RESTAURANT_OWNER |
| `customer1` | `123456` | CUSTOMER |

## 4. Luồng demo end-to-end (5 phút)

1. Đăng nhập `customer1 / 123456` → danh sách nhà hàng (3 quán seed, 12 món).
2. Chọn quán → thêm món vào giỏ → đặt đơn (nhập địa chỉ giao hàng) →
   đơn ở trạng thái `PENDING_PAYMENT`, kèm `paymentUrl`.
3. Thanh toán: chưa có credentials VNPAY Sandbox thì hệ thống chạy **MOCK**
   — gọi `POST /api/v1/payments/mock-pay/{transaction_id}` (hoặc mở
   `paymentUrl`) → đơn chuyển `PAID`, shipment được tạo, mail gửi (hoặc
   in `[DEV MAIL]` ra log `notification-service` nếu chưa cấu hình SMTP).
   Xem mail log: `docker compose logs -f notification-service`.
4. Theo dõi giao hàng ở màn "Đơn của tôi"
   (`GET /api/v1/deliveries/order/{order_id}`).
5. Mở Grafana xem request rate, latency p95, tỉ lệ lỗi 5xx và trạng thái
   up/down từng service trong lúc demo.

## 5. Demo qua Internet (rubric: triển khai 1,0)

```bash
ngrok http 8000
```

Lấy URL ngrok (vd `https://xxxx.ngrok-free.app`) ghi vào README khi nộp.
Nếu muốn frontend gọi qua ngrok thì đổi `VITE_API_BASE_URL` trong `.env`
thành URL ngrok rồi build lại: `docker compose up --build frontend`.
**Không commit token ngrok, không commit file `.env`.**

## 6. Khắc phục nhanh

- Service báo thiếu `JWT_SECRET` / `INTERNAL_API_KEY` lúc khởi động:
  kiểm tra file `.env` đã copy từ `.env.example` chưa.
- MySQL báo lỗi bảng đã tồn tại / seed không chạy: volume cũ còn dữ liệu
  → `docker compose down -v` rồi chạy lại.
- Frontend trắng trang sau khi đổi API: `VITE_*` được nhúng lúc build,
  đổi `.env` xong phải `docker compose up --build frontend`.
- Muốn chạy 1 service riêng để debug: `docker compose up <tên-service>`
  (vd `docker compose up order-service`), xem log:
  `docker compose logs -f <tên-service>`.
