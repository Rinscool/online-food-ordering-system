import re
import runpy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
VERIFY = "/api/v1/auth/verify"
USER = {
    "username": "hao",
    "password": "demo123",
    "full_name": "Đức Hảo",
    "email": "hao@example.com",
    "phone": "0900000000",
}


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("auth") / "test.db"
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
        patch.setenv("JWT_SECRET", "test-secret-" * 4)
        patch.setenv("JWT_EXPIRE_SECONDS", "3600")
        patch.setenv("INTERNAL_API_KEY", "test-internal")
        yield runpy.run_path(str(ROOT / "main.py"))


@pytest.fixture
def client(service):
    with TestClient(service["app"]) as client:
        yield client


def login(client, name="customer1", password="123456"):
    response = client.post(LOGIN, json={"username": name, "password": password})
    assert response.status_code == 200
    return response.json()


def bearer(account):
    return {"Authorization": "Bearer " + account["accessToken"]}


def test_register_login_verify(client):
    created = client.post(REGISTER, json=USER)
    assert created.status_code == 201
    assert created.json()["role"] == "CUSTOMER"
    account = login(client, USER["username"], USER["password"])
    assert account["expiresIn"] == 3600 and account["tokenType"] == "Bearer"
    assert client.get(VERIFY, headers=bearer(account)).json() == created.json()
    for field in ("username", "email"):
        duplicate = client.post(REGISTER, json={**USER, field: "new" + USER[field]})
        assert duplicate.status_code == 409
        assert duplicate.json()["code"] == "USER_EXISTS"


@pytest.mark.parametrize("role", ["ADMIN", "RESTAURANT_OWNER"])
def test_role_restrictions(client, role):
    data = {
        **USER,
        "role": role,
        "username": role + "2",
        "email": role + "@example.org",
    }
    for headers in ({}, bearer(login(client))):
        assert client.post(REGISTER, headers=headers, json=data).status_code == 403
    admin = login(client, "admin", "admin123")
    response = client.post(REGISTER, headers=bearer(admin), json=data)
    assert response.status_code == 201 and response.json()["role"] == role


@pytest.mark.parametrize(
    "fields",
    [
        {"email": "bad"},
        {"phone": " "},
        {"username": "   "},
        {"full_name": ""},
        {"password": ""},
    ],
)
def test_validation(client, fields):
    response = client.post(REGISTER, json={**USER, **fields})
    assert response.status_code == 422
    assert set(response.json()) == {"code", "message"}


def test_login_errors(client):
    assert (
        client.post(LOGIN, json={"username": "owner1", "password": "wrong"}).status_code
        == 401
    )
    assert client.get(VERIFY).status_code == 401
    assert (
        client.get(VERIFY, headers={"Authorization": "Bearer invalid"}).status_code
        == 401
    )
    assert client.post(REGISTER, json={**USER, "role": "unknown"}).status_code == 400


def test_internal_lookup(client):
    owner = login(client, "owner1")
    path = "/internal/users/" + owner["userId"]
    headers = {"x-internal-key": "test-internal"}
    assert client.get(path).status_code == 403
    assert client.get(path, headers={"x-internal-key": "bad"}).status_code == 403
    data = client.get(path, headers=headers).json()
    assert data["role"] == "RESTAURANT_OWNER" and "password_hash" not in data
    assert client.get("/internal/users/missing", headers=headers).status_code == 404


def test_mysql_seed_hashes(service):
    sql = (ROOT / "db/init.sql").read_text(encoding="utf-8")
    hashes = re.findall(r"'(pbkdf2_sha256[^']+)'", sql)
    assert len(hashes) == 3
    for password, digest in zip(["admin123", "123456", "123456"], hashes):
        assert service["verify_password"](password, digest)


def test_observability(client):
    assert client.get("/health").json()["status"] == "ok"
    assert "http_requests_total" in client.get("/metrics").text
    assert VERIFY in client.get("/openapi.json").json()["paths"]
    assert client.get("/missing").json()["code"] == "NOT_FOUND"
