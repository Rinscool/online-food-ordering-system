# Final Project — Online Food Ordering System

Đồ án cuối kỳ môn Kiến trúc hướng dịch vụ (CS504070, HK1 2026–2027).
Nhóm 3 người: **Hoàng Trần Gia Bảo — 52400093** (Restaurant + Order +
Frontend + DevOps), **Phạm Nguyễn Đức Hảo — 52400187** (Auth + API Gateway),
**Nguyễn Đức Trí — 52400339** (Payment + Delivery + Notification).
Hợp đồng API chung của nhóm:
[`00-kien-truc-va-hop-dong-api.md`](00-kien-truc-va-hop-dong-api.md).

Hệ thống gồm 7 service (API Gateway, Auth, Restaurant, Order, Payment,
Delivery, Notification), frontend React, MySQL 8.0 (mỗi service một database
logic riêng), Prometheus + Grafana giám sát. Đã chạy thật bằng Docker Compose
ngày 18/12/2026: đăng nhập → xem quán → đặt đơn → thanh toán MOCK → đơn
chuyển Đã thanh toán, shipment được tạo (shipper, khoảng cách, thời gian dự
kiến hiện ở chi tiết đơn).

## Chạy thử

```bash
cp .env.example .env        # rồi đổi JWT_SECRET / INTERNAL_API_KEY / MYSQL_ROOT_PASSWORD
docker compose up --build   # chạy lần đầu: build 8 image + seed 5 database
```

| Mở ở | Địa chỉ | Để làm gì |
|---|---|---|
| Frontend | http://localhost:3000 | Đăng nhập, xem quán, đặt món, theo dõi đơn |
| API Gateway | http://localhost:8000/docs | Swagger của toàn hệ thống |
| Prometheus | http://localhost:9090 | Kiểm tra target nào đang scrape được |
| Grafana | http://localhost:3006 (admin / mật khẩu trong `.env`) | Dashboard "Food Ordering — Services" |

Tài khoản seed (đăng nhập ở frontend hoặc `POST /api/v1/auth/login` qua gateway):
`admin / admin123` (ADMIN), `owner1 / 123456` (RESTAURANT_OWNER),
`customer1 / 123456` (CUSTOMER). Mật khẩu seed đã băm, không lưu plaintext.

## Luồng demo (5 phút)

1. Đăng nhập `customer1 / 123456` → mở danh sách nhà hàng (3 quán seed, 12 món).
2. Chọn quán → thêm món vào giỏ → đặt đơn (địa chỉ giao hàng) → đơn ở trạng
   thái `PENDING_PAYMENT`, kèm `paymentUrl`.
3. Thanh toán: chưa có credentials VNPAY Sandbox thì hệ thống chạy **MOCK**
   (hợp đồng §7) — bấm nút "Thanh toán ngay (demo MOCK)" ở trang checkout
   (hoặc nút Thanh toán ở màn "Đơn của tôi") → đơn chuyển `PAID`, shipment
   được tạo, mail gửi (hoặc in `[DEV MAIL]` ra console nếu chưa cấu hình
   SMTP). Khi điền `VNPAY_TMN_CODE` / `VNPAY_HASH_SECRET` vào `.env`, cùng
   luồng này chuyển sang VNPAY Sandbox thật, không cần sửa code.
4. Theo dõi giao hàng ở màn "Đơn của tôi" (`GET /api/v1/deliveries/order/{order_id}`).
5. Mở Grafana xem request rate, latency p95 và tỉ lệ lỗi 5xx theo từng service
   trong lúc demo.

Dừng: `docker compose down` (giữ dữ liệu). Xóa sạch để seed lại từ đầu:
`docker compose down -v` (lưu ý: init.sql chỉ chạy khi volume mysql-data
chưa tồn tại).

## Demo qua Internet

```bash
ngrok http 8000
```

Lấy URL ngrok (vd `https://xxxx.ngrok-free.app`) — mở `<url>/docs` là Swagger
của gateway truy cập được từ Internet. **Không commit token ngrok.** Nếu chạy
VNPAY Sandbox qua ngrok thì đặt thêm `PUBLIC_BASE_URL` và
`VNPAY_RETURN_URL` trong `.env` theo URL ngrok này.

## Kiểm thử

Cả 7 service đều có test trong thư mục `tests/` của từng service (tổng 55
test, test logic thuần không cần MySQL). Chạy trong từng thư mục service:

```bash
python -m pip install -r requirements.txt pytest
python -m pytest tests/ -v
```

## Ghi chú phạm vi

- Payment: VNPAY Sandbox khi có credentials trong `.env`, ngược lại chạy
  MOCK (hợp đồng §7).
- Delivery: phí giao hàng tính theo công thức mock trong hợp đồng §8, chưa
  nối GHN/GHTK thật.
- Notification: gửi mail thật qua SMTP khi cấu hình `SMTP_USER` /
  `SMTP_PASS`, ngược lại in `[DEV MAIL]` ra console.
