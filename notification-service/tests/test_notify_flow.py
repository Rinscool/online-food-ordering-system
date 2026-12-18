"""Test luong chinh Notification Service (khong gui mail that)."""
import os
import sys

os.environ["INTERNAL_API_KEY"] = "test-key"
os.environ.pop("SMTP_USER", None)
os.environ.pop("SMTP_PASS", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

KEY = {"x-internal-key": "test-key"}
BODY = {"to_email": "sv@tdtu.edu.vn", "subject": "Don hang", "body": "Da thanh toan"}
client = TestClient(main.app)


def test_chua_set_smtp_in_console_sent_false(capsys):
    r = client.post("/internal/notify", json=BODY, headers=KEY)
    assert r.status_code == 200
    assert r.json() == {"sent": False, "channel": "console"}
    assert "[DEV MAIL]" in capsys.readouterr().out


def test_smtp_loi_van_tra_200(monkeypatch):
    monkeypatch.setattr(main, "SMTP_USER", "u")
    monkeypatch.setattr(main, "SMTP_PASS", "p")

    class Hong:
        def __init__(self, *a, **k):
            raise OSError("mat mang")

    monkeypatch.setattr(main.smtplib, "SMTP", Hong)
    r = client.post("/internal/notify", json=BODY, headers=KEY)
    assert r.status_code == 200 and r.json() == {"sent": False, "channel": "smtp"}


def test_smtp_thanh_cong(monkeypatch):
    monkeypatch.setattr(main, "SMTP_USER", "u")
    monkeypatch.setattr(main, "SMTP_PASS", "p")
    sent = []

    class Gia:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, *a): pass
        def send_message(self, msg): sent.append(msg["To"])

    monkeypatch.setattr(main.smtplib, "SMTP", Gia)
    r = client.post("/internal/notify", json=BODY, headers=KEY)
    assert r.json() == {"sent": True, "channel": "smtp"} and sent == ["sv@tdtu.edu.vn"]


def test_thieu_key_401():
    r = client.post("/internal/notify", json=BODY)
    assert r.status_code == 401 and set(r.json()) == {"code", "message"}


def test_email_sai_422_dung_dinh_dang():
    r = client.post("/internal/notify", json={**BODY, "to_email": "khong-phai-email"}, headers=KEY)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
