"""Test luong chinh Delivery Service (SQLite tam + gia lap httpx)."""
import os
import sys
import tempfile

import pytest

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/delivery_test.db"
os.environ["INTERNAL_API_KEY"] = "test-key"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

KEY = {"x-internal-key": "test-key"}
ADMIN = {"X-User-Role": "ADMIN"}
client = TestClient(main.app)


class FakeResp:
    status_code = 200


@pytest.fixture(autouse=True)
def goi_order(monkeypatch):
    calls = []
    monkeypatch.setattr(
        main.httpx, "request",
        lambda method, url, **kw: calls.append((url, kw.get("json"))) or FakeResp(),
    )
    return calls


def tao(order_id="o-1"):
    return client.post("/internal/deliveries", headers=KEY, json={
        "order_id": order_id, "restaurant_id": "r1", "delivery_address": "19 Nguyen Huu Tho"})


def test_bao_gia_on_dinh_va_trong_khoang():
    body = {"restaurant_id": "r1", "delivery_address": "TDTU"}
    a = client.post("/internal/deliveries/quote", json=body, headers=KEY).json()
    b = client.post("/internal/deliveries/quote", json=body, headers=KEY).json()
    assert a == b
    assert 2 <= a["distanceKm"] <= 9
    assert a["fee"] == 15000 + 5000 * a["distanceKm"]
    assert a["estimatedMinutes"] == 15 + 5 * a["distanceKm"]


def test_tao_shipment_va_idempotent():
    r1 = tao("o-10")
    assert r1.status_code == 201 and r1.json()["status"] == "CREATED"
    assert r1.json()["courierName"] in main.SHIPPERS
    r2 = tao("o-10")
    assert r2.status_code == 200 and r2.json()["deliveryId"] == r1.json()["deliveryId"]


def test_thieu_key_401_va_dinh_dang_loi():
    r = client.post("/internal/deliveries/quote", json={"restaurant_id": "r", "delivery_address": "a"})
    assert r.status_code == 401 and set(r.json()) == {"code", "message"}


def test_chuyen_trang_thai_dung_thu_tu_va_dong_bo_don(goi_order):
    d = tao("o-11").json()
    path = f"/api/v1/deliveries/{d['deliveryId']}/status"
    for moi in ("PICKED_UP", "DELIVERING", "DELIVERED"):
        r = client.put(path, headers=ADMIN, json={"status": moi})
        assert r.status_code == 200 and r.json()["status"] == moi
    gui = [b["status"] for u, b in goi_order if "/o-11/" in u]
    assert gui == ["PREPARING", "DELIVERING", "DELIVERED"]


def test_sai_thu_tu_409_va_trang_thai_la_400():
    d = tao("o-12").json()
    path = f"/api/v1/deliveries/{d['deliveryId']}/status"
    r = client.put(path, headers=ADMIN, json={"status": "DELIVERED"})
    assert r.status_code == 409 and r.json()["code"] == "INVALID_STATUS_TRANSITION"
    assert client.put(path, headers=ADMIN, json={"status": "ABC"}).status_code == 400


def test_phan_quyen_doi_trang_thai():
    d = tao("o-13").json()
    path = f"/api/v1/deliveries/{d['deliveryId']}/status"
    assert client.put(path, json={"status": "PICKED_UP"}).status_code == 401
    assert client.put(path, headers={"X-User-Role": "CUSTOMER"}, json={"status": "PICKED_UP"}).status_code == 403
    assert client.put(path, headers=KEY, json={"status": "PICKED_UP"}).status_code == 200


def test_tra_cuu_theo_don_va_404():
    tao("o-14")
    assert client.get("/api/v1/deliveries/order/o-14").json()["orderId"] == "o-14"
    r = client.get("/api/v1/deliveries/order/khong-co")
    assert r.status_code == 404 and r.json()["code"] == "DELIVERY_NOT_FOUND"


def test_tao_trung_order_id_race_tra_shipment_cu_khong_500(monkeypatch):
    """Select dau khong thay nhung UNIQUE(order_id) bat luc commit -> 200 shipment cu."""
    first = tao("o-race").json()
    from sqlalchemy.orm import Session
    orig, n = Session.scalar, {"i": 0}

    def scalar(self, *a, **k):
        n["i"] += 1
        return None if n["i"] == 1 else orig(self, *a, **k)

    monkeypatch.setattr(Session, "scalar", scalar)
    r = tao("o-race")
    assert r.status_code == 200 and r.json()["deliveryId"] == first["deliveryId"]
