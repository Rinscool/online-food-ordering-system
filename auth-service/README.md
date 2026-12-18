# Auth Service · cổng 3000

FastAPI, SQLAlchemy và PyMySQL. Bảng `auth_db.users` lưu UUID, tên đăng nhập, mật khẩu băm PBKDF2-HMAC-SHA256 với salt riêng, họ tên, điện thoại, email, địa chỉ, quyền và ngày tạo. Username và email có ràng buộc duy nhất.

## Chạy riêng

Với MySQL 8, chạy `db/init.sql` trong MySQL Workbench trước. Trong thư mục này dùng Python 3.12, cài `python -m pip install -r requirements.txt` và chạy `python -m uvicorn main:app --port 3000` sau khi đặt biến môi trường. Swagger ở [localhost:3000/docs](http://localhost:3000/docs).

| Biến | Giá trị |
|---|---|
| JWT_SECRET | Bắt buộc, ít nhất 32 ký tự, trùng với Gateway |
| INTERNAL_API_KEY | Bắt buộc, khóa giữa các service |
| JWT_ISSUER | food-ordering-auth |
| JWT_EXPIRE_SECONDS | 3600 |
| DB_HOST, DB_PORT | localhost, 3306. Từ máy host vào MySQL của Compose nhóm dùng 3307 |
| DB_USER, DB_PASSWORD, DB_NAME | Mặc định root, root, auth_db. Đặt theo tài khoản thực tế |
| DATABASE_URL | Nếu đặt sẽ được ưu tiên hơn DB_*. Có thể dùng sqlite:///./auth.db để thử nhanh |

## API

| Phương thức và đường dẫn | Yêu cầu và kết quả |
|---|---|
| POST /api/v1/auth/register | username, password, full_name, email, phone, address và role tùy chọn. Trả 201 với userId, username, role |
| POST /api/v1/auth/login | username, password. Trả accessToken, tokenType, expiresIn, userId, username, role |
| GET /api/v1/auth/verify | Authorization Bearer. Trả userId, username, role |
| GET /internal/users/{user_id} | x-internal-key. Trả id, username, fullName, email, phone, address, role |
| GET /health, GET /metrics | Trạng thái ứng dụng và dữ liệu Prometheus |

Khách tự đăng ký với quyền CUSTOMER. Để tạo RESTAURANT_OWNER hoặc ADMIN, gửi kèm Bearer token của ADMIN. Dùng JWT HS256. Các service nghiệp vụ kiểm tra quyền sở hữu tài nguyên theo ID và role do Gateway chuyển đến.

| Tài khoản demo | Mật khẩu | Quyền |
|---|---|---|
| admin | admin123 | ADMIN |
| owner1 | 123456 | RESTAURANT_OWNER |
| customer1 | 123456 | CUSTOMER |

Lỗi trả về hai trường `code` và `message`. Các trường hợp chính gồm 400 sai role, 401 đăng nhập hoặc token sai, 403 thiếu quyền, 404 thiếu người dùng, 409 trùng tài khoản, 422 dữ liệu không hợp lệ và 503 lỗi kết nối DB.
