# FoodOrder — Frontend (React + Vite)

Đồ án cuối kỳ CS504070 — Online Food Ordering System.
Hợp đồng API: `../00-kien-truc-va-hop-dong-api.md` (mục 2, 10).
Khung tái dùng từ frontend iBanking (giữa kỳ): `App.jsx`, `src/api/`
(adapter camelCase↔snake_case + mock mode), `src/context/AuthContext.jsx`,
`src/components/ProtectedRoute.jsx`, Bootstrap 5.

## Chạy dev

```bash
npm install
npm run dev        # http://localhost:5173 (proxy /api -> http://localhost:8000)
```

`.env`: `VITE_API_BASE_URL=http://localhost:8000`, `VITE_USE_MOCK=false`.
Muốn demo không cần backend: `VITE_USE_MOCK=true` (dữ liệu giả trong
`src/api/mock.js`, tài khoản demo: `customer1`/`123456`, chủ quán
`owner1`/`123456`, admin `admin`/`admin123`).

## Build & Docker

```bash
npm run build
docker build -t foodorder-frontend .
docker run -p 3000:80 foodorder-frontend
```

## Màn hình

- `/login`, `/register` — đăng nhập / đăng ký (role CUSTOMER hoặc RESTAURANT_OWNER)
- `/` — danh sách nhà hàng + tìm kiếm + lọc quán đang mở
- `/restaurants/:id` — menu + giỏ hàng + đặt đơn
- `/checkout` — nhập địa chỉ giao hàng, tạo đơn, mở payment_url / thanh toán demo MOCK
- `/orders` — đơn của tôi + chi tiết + trạng thái thanh toán + theo dõi giao hàng + hủy đơn
- `/manage` — quản lý quán/menu (RESTAURANT_OWNER / ADMIN)

## Lưu ý

- Không hardcode token/mật khẩu. Token JWT lưu ở localStorage key `foodorder_auth`.
- Màu: tông tối Ink Wash nền `#090C12`, nhấn vàng `#D9A441` (không hồng, không xanh lá).
- `GET /restaurants` không trả `owner_id` nên trang Quản lý cho chọn bất kỳ
  quán nào trong danh sách (demo); quyền chủ quán do backend kiểm tra.
