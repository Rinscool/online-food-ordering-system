# Delivery Service (port 3004)

Dịch vụ giao hàng: báo giá phí ship, tạo shipment sau khi thanh toán,
cập nhật trạng thái giao hàng (CREATED → PICKED_UP → DELIVERING →
DELIVERED; CANCELLED từ CREATED/PICKED_UP/DELIVERING).

## Chạy local

```bash
pip install -r requirements.txt
uvicorn main:app --port 3004
```

Cần MySQL chạy trước (mặc định `localhost:3306`, DB `delivery_db`, xem
`db/init.sql`). Chạy bằng Docker thì set `DB_HOST=mysql`.

## Env

| Biến | Mặc định | Ghi chú |
|---|---|---|
| DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME | localhost:3306 / root / root / delivery_db | Có thể dùng `DATABASE_URL` thay |
| INTERNAL_API_KEY | (trống) | Key nội bộ, phải trùng các service khác |
| ORDER_SERVICE_URL | http://order-service:3002 | Để báo DELIVERED về đơn hàng |

## Endpoints

| Method | Path | Ghi chú |
|---|---|---|
| POST | /internal/deliveries/quote | x-internal-key; body {restaurant_id, delivery_address} → {fee, distanceKm, estimatedMinutes} |
| POST | /internal/deliveries | x-internal-key; body {order_id, restaurant_id, delivery_address} → 201 shipment CREATED; 1 đơn chỉ có 1 shipment |
| GET | /api/v1/deliveries/order/{order_id} | Trạng thái giao hàng của đơn |
| PUT | /api/v1/deliveries/{id}/status | ADMIN (header X-User-Role) hoặc x-internal-key; DELIVERED → gọi order-service cập nhật đơn; sai thứ tự → 409 |
| GET | /health, /metrics | |

## Lưu ý — phí ship là MOCK

Công thức mock theo hợp đồng (GHN thật là việc tương lai):

```
distance_km = 2 + (hash(order_id) % 8)        # 2..9 km
fee         = 15000 + 5000 * distance_km      # VND
estimated   = 15 + 5 * distance_km            # phút
```

Hash dùng MD5 (hash() của Python thay đổi mỗi lần chạy, không dùng được).
Shipper chọn xoay vòng trong ["Anh Tuấn", "Chị Lan", "Anh Minh"] theo hash
của order_id nên cùng 1 đơn luôn ra cùng 1 shipper.

**Lệch nhỏ so với hợp đồng:** lúc báo giá (quote) chưa có order_id nên
dùng hash của (restaurant_id + địa chỉ) để tính khoảng cách; lúc tạo
shipment mới dùng hash(order_id) đúng công thức. Vì vậy phí chốt có thể
lệch vài nghìn so với phí báo giá — tiền khách trả vẫn theo phí báo giá
lúc tạo đơn, phí trong shipment chỉ để hiển thị.

## Chạy test

```bash
pip install pytest
python -m pytest tests -q
```

## Đồng bộ trạng thái sang Order Service

Mỗi lần đổi trạng thái shipment, delivery gọi `PUT /internal/orders/{id}/status`
để order đi đúng thứ tự PAID → PREPARING → DELIVERING → DELIVERED:

| Shipment | Đơn hàng |
|---|---|
| PICKED_UP | PREPARING |
| DELIVERING | DELIVERING |
| DELIVERED | DELIVERED |

## Ghi chú thay đổi
- Tạo shipment trùng `order_id` đồng thời: bắt `IntegrityError` → trả shipment cũ (200), không 500.
- Tên shipper có dấu theo hợp đồng.
