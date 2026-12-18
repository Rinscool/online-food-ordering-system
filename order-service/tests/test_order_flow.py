"""Test luồng chính Order Service (hợp đồng API mục 11).

Chỉ test logic thuần, không cần MySQL đang chạy:
- Máy trạng thái đơn (ALLOWED_NEXT): đi đúng thứ tự, trạng thái cuối không đi tiếp.
- Validate đơn tạo mới: phải có ít nhất 1 món, số lượng >= 1, địa chỉ không rỗng.
- _order_out map đúng row DB sang JSON camelCase theo hợp đồng.
- Thiếu X-User-Id thì current_user trả 401.

Chạy (trong thư mục order-service, sau khi pip install -r requirements.txt pytest):
    python -m pytest tests/ -v
"""
import pytest
from pydantic import ValidationError

from app.main import ALLOWED_NEXT, ApiError, OrderCreate, _order_out, current_user


def test_trang_thai_don_di_dung_thu_tu():
    assert ALLOWED_NEXT["PENDING_PAYMENT"] == {"PAID", "CANCELLED"}
    assert ALLOWED_NEXT["PAID"] == {"PREPARING", "CANCELLED"}
    assert ALLOWED_NEXT["PREPARING"] == {"DELIVERING"}
    assert ALLOWED_NEXT["DELIVERING"] == {"DELIVERED"}


def test_trang_thai_cuoi_khong_di_tiep_duoc():
    assert ALLOWED_NEXT["DELIVERED"] == set()
    assert ALLOWED_NEXT["CANCELLED"] == set()
    # Không nhảy cóc: chưa thanh toán thì không được giao hàng luôn
    assert "DELIVERING" not in ALLOWED_NEXT["PENDING_PAYMENT"]
    assert "DELIVERED" not in ALLOWED_NEXT["PAID"]


def test_don_hop_le():
    order = OrderCreate(
        restaurant_id="r1",
        items=[{"menu_item_id": "m1", "quantity": 2}],
        delivery_address="12 Trần Phú, Nha Trang",
    )
    assert order.items[0].quantity == 2


def test_don_phai_co_it_nhat_1_mon():
    with pytest.raises(ValidationError):
        OrderCreate(restaurant_id="r1", items=[], delivery_address="12 Trần Phú")


def test_so_luong_phai_tu_1_tro_len():
    with pytest.raises(ValidationError):
        OrderCreate(
            restaurant_id="r1",
            items=[{"menu_item_id": "m1", "quantity": 0}],
            delivery_address="12 Trần Phú",
        )


def test_dia_chi_giao_khong_duoc_rong():
    with pytest.raises(ValidationError):
        OrderCreate(
            restaurant_id="r1",
            items=[{"menu_item_id": "m1", "quantity": 1}],
            delivery_address="",
        )


def test_order_out_map_camel_case():
    row = {
        "id": "o1",
        "restaurant_id": "r1",
        "user_id": "u1",
        "delivery_address": "12 Trần Phú",
        "note": None,
        "subtotal": 90000,
        "delivery_fee": 15000,
        "total": 105000,
        "status": "PENDING_PAYMENT",
        "payment_id": None,
        "failure_reason": None,
        "created_at": "2026-12-12 12:00:00",
    }
    out = _order_out(row)
    assert out.orderId == "o1"
    assert out.total == out.subtotal + out.deliveryFee
    assert out.note == ""
    assert out.items == []


def test_thieu_x_user_id_thi_401():
    with pytest.raises(ApiError) as exc:
        current_user(x_user_id=None, x_user_role=None)
    assert exc.value.status == 401
