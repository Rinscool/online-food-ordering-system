"""Test luồng chính Restaurant Service (hợp đồng API mục 11).

Chỉ test logic thuần, không cần MySQL đang chạy:
- Phân quyền quản lý quán (_is_manager): ADMIN mọi quán, OWNER chỉ quán mình.
- Validate dữ liệu vào: giá món phải > 0, tên quán không được rỗng.
- Thiếu X-User-Id thì current_user trả 401; sai internal key thì 401.

Chạy (trong thư mục restaurant-service, sau khi pip install -r requirements.txt pytest):
    python -m pytest tests/ -v
"""
import pytest
from pydantic import ValidationError

from app.main import (
    ApiError,
    MenuItemCreate,
    RestaurantCreate,
    _is_manager,
    current_user,
    require_internal_key,
)


def test_admin_quan_ly_duoc_moi_quan():
    assert _is_manager({"id": "u1", "role": "ADMIN"}, owner_id="u2") is True
    assert _is_manager({"id": "u1", "role": "ADMIN"}, owner_id=None) is True


def test_owner_chi_quan_ly_quan_cua_minh():
    owner = {"id": "u1", "role": "RESTAURANT_OWNER"}
    assert _is_manager(owner, owner_id="u1") is True
    assert _is_manager(owner, owner_id="u2") is False
    assert _is_manager(owner, owner_id=None) is False


def test_customer_khong_quan_ly_duoc_quan():
    assert _is_manager({"id": "u1", "role": "CUSTOMER"}, owner_id="u1") is False


def test_gia_mon_phai_lon_hon_0():
    assert MenuItemCreate(name="Phở bò", price=45000).price == 45000
    with pytest.raises(ValidationError):
        MenuItemCreate(name="Phở bò", price=0)
    with pytest.raises(ValidationError):
        MenuItemCreate(name="Phở bò", price=-1000)


def test_ten_quan_khong_duoc_rong():
    with pytest.raises(ValidationError):
        RestaurantCreate(name="", address="1 Trần Phú", phone="0900000000")


def test_thieu_x_user_id_thi_401():
    with pytest.raises(ApiError) as exc:
        current_user(x_user_id=None, x_user_role=None)
    assert exc.value.status == 401


def test_current_user_chuan_hoa_role():
    user = current_user(x_user_id="u1", x_user_role="admin")
    assert user == {"id": "u1", "role": "ADMIN"}


def test_sai_internal_key_thi_401():
    with pytest.raises(ApiError) as exc:
        require_internal_key(x_internal_key="sai-key")
    assert exc.value.status == 401
    with pytest.raises(ApiError):
        require_internal_key(x_internal_key=None)
