"""Test luong chinh Payment Service (SQLite tam + gia lap httpx, khong can MySQL)."""
import hashlib
import hmac
import os
import sys
import tempfile
from urllib.parse import quote_plus

import httpx
import pytest

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/payment_test.db"
os.environ["INTERNAL_API_KEY"] = "test-key"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

KEY = {"x-internal-key": "test-key"}
U1 = {"X-User-Id": "u1", "X-User-Role": "CUSTOMER"}  # nguoi dat don (tao() dung user_id u1)
U2 = {"X-User-Id": "u2", "X-User-Role": "CUSTOMER"}
ADMIN = {"X-User-Id": "a", "X-User-Role": "ADMIN"}
client = TestClient(main.app)


class FakeResp:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


@pytest.fixture(autouse=True)
def goi_ra_ngoai(monkeypatch):
    calls = []

    def fake(method, url, **kw):
        calls.append((method, url, kw.get("json")))
        if url.endswith("/internal/deliveries"):
            return FakeResp(201, {"deliveryId": "dlv-1"})
        return FakeResp(200, {})

    monkeypatch.setattr(main.httpx, "request", fake)
    return calls


def tao(order_id, **extra):
    body = {"order_id": order_id, "user_id": "u1", "amount": 85000,
            "restaurant_id": "r1", "delivery_address": "TDTU", "customer_email": "a@b.vn", **extra}
    return client.post("/internal/payments", json=body, headers=KEY)


def test_tao_giao_dich_va_idempotent():
    r1 = tao("o-1")
    assert r1.status_code == 201
    d = r1.json()
    assert d["status"] == "PENDING" and d["method"] == "MOCK"
    assert d["paymentUrl"].endswith(f"/mock-pay/{d['transactionId']}")
    r2 = tao("o-1")
    assert r2.status_code == 200 and r2.json()["transactionId"] == d["transactionId"]


def test_thieu_internal_key_tra_401_dung_dinh_dang():
    r = client.post("/internal/payments", json={"order_id": "x", "amount": 1})
    assert r.status_code == 401
    assert set(r.json()) == {"code", "message"}


def test_loi_validate_dung_dinh_dang_code_message():
    r = client.post("/internal/payments", json={"order_id": "x", "amount": 0}, headers=KEY)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


def test_mock_pay_goi_order_delivery_notify(goi_ra_ngoai):
    tid = tao("o-2").json()["transactionId"]
    goi_ra_ngoai.clear()
    r = client.post(f"/api/v1/payments/mock-pay/{tid}", headers=U1)
    assert r.status_code == 200
    assert r.json()["status"] == "SUCCESS" and r.json()["deliveryId"] == "dlv-1"
    urls = [u for _, u, _ in goi_ra_ngoai]
    assert any(u.endswith("/internal/orders/o-2/status") for u in urls)
    assert any(u.endswith("/internal/deliveries") for u in urls)
    assert any(u.endswith("/internal/notify") for u in urls)
    paid = next(b for _, u, b in goi_ra_ngoai if "/orders/" in u)
    assert paid == {"status": "PAID"}
    # goi lai khong goi service ngoai them lan nua
    goi_ra_ngoai.clear()
    assert client.post(f"/api/v1/payments/mock-pay/{tid}", headers=U1).json()["status"] == "SUCCESS"
    assert goi_ra_ngoai == []


def test_thieu_thong_tin_don_van_success_nhung_bo_qua_shipment_va_mail(goi_ra_ngoai):
    r = client.post("/internal/payments", headers=KEY,
                    json={"order_id": "o-3", "user_id": "u1", "amount": 50000})
    tid = r.json()["transactionId"]
    goi_ra_ngoai.clear()
    assert client.post(f"/api/v1/payments/mock-pay/{tid}", headers=U1).json()["status"] == "SUCCESS"
    urls = [u for _, u, _ in goi_ra_ngoai]
    assert not any("deliveries" in u or "notify" in u for u in urls)


def test_service_khac_chet_khong_lam_fail_giao_dich(monkeypatch):
    tid = tao("o-4").json()["transactionId"]

    def chet(*a, **k):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(main.httpx, "request", chet)
    assert client.post(f"/api/v1/payments/mock-pay/{tid}", headers=U1).json()["status"] == "SUCCESS"


def test_giao_dich_khong_ton_tai_404():
    r = client.get("/api/v1/payments/khong-co", headers=U1)
    assert r.status_code == 404 and r.json()["code"] == "TRANSACTION_NOT_FOUND"


# ---- VNPAY ----------------------------------------------------------------
def ky(params, secret):
    data = "&".join(f"{k}={quote_plus(str(v))}" for k, v in sorted(params.items()))
    return hmac.new(secret.encode(), data.encode(), hashlib.sha512).hexdigest()


@pytest.fixture
def vnpay(monkeypatch):
    monkeypatch.setattr(main, "USE_VNPAY", True)
    monkeypatch.setattr(main, "VNPAY_TMN_CODE", "TMN")
    monkeypatch.setattr(main, "VNPAY_HASH_SECRET", "secret")


def test_vnpay_return_hop_le_va_sai_chu_ky(vnpay):
    d = tao("o-5").json()
    assert d["method"] == "VNPAY" and "vnp_SecureHash=" in d["paymentUrl"]
    ref = d["vnpayTxnRef"]
    p = {"vnp_TxnRef": ref, "vnp_Amount": str(85000 * 100), "vnp_ResponseCode": "00",
         "vnp_TransactionNo": "123"}
    p["vnp_SecureHash"] = ky(p, "secret")
    bad = {**p, "vnp_Amount": "1"}  # sua du lieu nhung giu hash cu
    assert client.get("/api/v1/payments/vnpay-return", params=bad).status_code == 400
    ok = client.get("/api/v1/payments/vnpay-return", params=p)
    assert ok.status_code == 200 and ok.json()["status"] == "SUCCESS"


def test_vnpay_ipn_sai_hash_tra_97(vnpay):
    r = client.get("/api/v1/payments/vnpay-ipn", params={"vnp_TxnRef": "x", "vnp_SecureHash": "sai"})
    assert r.json()["RspCode"] == "97"


def test_vnpay_ipn_thanh_cong_roi_trung_lap_tra_02(vnpay):
    ref = tao("o-6").json()["vnpayTxnRef"]
    p = {"vnp_TxnRef": ref, "vnp_Amount": str(85000 * 100), "vnp_ResponseCode": "00"}
    p["vnp_SecureHash"] = ky(p, "secret")
    assert client.post("/api/v1/payments/vnpay-ipn", params=p).json()["RspCode"] == "00"
    assert client.post("/api/v1/payments/vnpay-ipn", params=p).json()["RspCode"] == "02"


# ---- phan quyen + chong race --------------------------------------------
def test_chi_chu_giao_dich_hoac_admin_xem_va_thanh_toan():
    tid = tao("o-7").json()["transactionId"]
    assert client.get(f"/api/v1/payments/{tid}").status_code == 401  # khong qua gateway
    assert client.get(f"/api/v1/payments/{tid}", headers=U2).status_code == 403
    assert client.get("/api/v1/payments/order/o-7", headers=U2).status_code == 403
    assert client.post(f"/api/v1/payments/mock-pay/{tid}", headers=U2).status_code == 403
    assert client.get(f"/api/v1/payments/{tid}", headers=U1).status_code == 200
    assert client.get("/api/v1/payments/order/o-7", headers=ADMIN).status_code == 200


def test_hoan_tat_chi_chay_mot_lan_khi_hai_request_cung_thay_PENDING(goi_ra_ngoai):
    """Gia lap IPN + return toi cung luc: 2 session cung doc PENDING roi cung hoan tat."""
    tid = tao("o-8").json()["transactionId"]
    with main.SessionLocal() as s1, main.SessionLocal() as s2:
        t1, t2 = s1.get(main.Transaction, tid), s2.get(main.Transaction, tid)
        assert t1.status == "PENDING" and t2.status == "PENDING"
        goi_ra_ngoai.clear()
        main._hoan_tat_thanh_toan(t1, "a", s1)
        main._hoan_tat_thanh_toan(t2, "b", s2)
    urls = [u for _, u, _ in goi_ra_ngoai]
    assert sum(u.endswith("/internal/deliveries") for u in urls) == 1
    assert sum(u.endswith("/internal/notify") for u in urls) == 1
    assert sum("/orders/o-8/status" in u for u in urls) == 1


def test_tao_trung_order_id_race_tra_giao_dich_cu_khong_500():
    """Select dau tra None (chua thay) nhung UNIQUE(order_id) bat luc commit."""
    first = tao("o-9").json()
    with main.SessionLocal() as db:
        real, n = db.scalar, {"i": 0}

        def scalar(*a, **k):
            n["i"] += 1
            return None if n["i"] == 1 else real(*a, **k)

        db.scalar = scalar
        tx, created = main._tao_giao_dich("o-9", "u1", 85000, "r1", "TDTU", "a@b.vn", db)
    assert created is False and tx.id == first["transactionId"]
