# API Gateway · cổng 8000

Trong thư mục này, cài `python -m pip install -r requirements.txt` với Python 3.12. Đặt `JWT_SECRET` trùng với Auth (ít nhất 32 ký tự), `JWT_ISSUER` mặc định `food-ordering-auth`. Chạy `python -m uvicorn main:app --port 8000`. Mở [Swagger](http://localhost:8000/docs) để thử các API Auth và xem trạng thái dịch vụ.

## Định tuyến

Các biến URL nhận địa chỉ gốc. Khi chạy trực tiếp trên máy hãy đổi tên service thành 127.0.0.1, ví dụ `$env:AUTH_SERVICE_URL='http://127.0.0.1:3000'` trong PowerShell.

| Nhóm dưới /api/v1 | Biến | Địa chỉ Docker |
|---|---|---|
| auth | AUTH_SERVICE_URL | http://auth-service:3000 |
| restaurants, menu-items | RESTAURANT_SERVICE_URL | http://restaurant-service:3001 |
| orders | ORDER_SERVICE_URL | http://order-service:3002 |
| payments | PAYMENT_SERVICE_URL | http://payment-service:3003 |
| deliveries | DELIVERY_SERVICE_URL | http://delivery-service:3004 |
| Chỉ kiểm tra sức khỏe | NOTIFICATION_SERVICE_URL | http://notification-service:3005 |

- POST /api/v1/auth/login và POST /api/v1/auth/register cho phép truy cập công khai. Auth kiểm tra JWT của ADMIN khi cần tạo tài khoản đặc quyền.
- GET /api/v1/payments/vnpay-return và POST /api/v1/payments/vnpay-ipn được chuyển đến Payment để xác minh chữ ký.
- Các API nghiệp vụ còn lại cần Bearer JWT HS256 hợp lệ. Gateway loại bỏ header danh tính và khóa nội bộ do client gửi, rồi gắn X-User-Id và X-User-Role từ JWT. Các đường dẫn /internal bị chặn với HTTP 403.
- GET /api/v1/gateway/services cần JWT. Gateway kiểm tra song song 6 service trong tối đa 2 giây mỗi service. Phản hồi 2xx được tính là reachable.
- GET /health, /metrics, /docs và /openapi.json dùng trực tiếp tại Gateway.
- Request chuyển tiếp dùng HTTPX với timeout 5 giây. Khi mất kết nối trả HTTP 503 kèm code SERVICE_UNAVAILABLE và message. CORS cho phép mọi origin theo quy ước nhóm.
