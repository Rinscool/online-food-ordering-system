import runpy
import time
from pathlib import Path

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SECRET = "gateway-test-" * 4


def authorization(**claims):
    payload = {
        "sub": "test-user",
        "role": "CUSTOMER",
        "iss": "food-ordering-auth",
        "exp": int(time.time()) + 60,
    }
    token = jwt.encode({**payload, **claims}, SECRET, algorithm="HS256")
    return {"Authorization": "Bearer " + token}


def upstream(request):
    if request.url.path == "/health":
        if request.url.host == "delivery-service":
            raise httpx.ConnectError("offline")
        return httpx.Response(404 if request.url.host == "payment-service" else 200)
    if request.url.path.endswith("/timeout"):
        raise httpx.ReadTimeout("timeout")
    return httpx.Response(
        200,
        json={
            "host": request.url.host,
            "path": request.url.path,
            "method": request.method,
            "query": request.url.query.decode(),
            "body": request.content.decode(),
            "headers": dict(request.headers),
        },
    )


@pytest.fixture(scope="module")
def client():
    with pytest.MonkeyPatch.context() as patch:
        for name in (
            "AUTH",
            "RESTAURANT",
            "ORDER",
            "DELIVERY",
            "PAYMENT",
            "NOTIFICATION",
        ):
            patch.delenv(name + "_SERVICE_URL", raising=False)
        patch.setenv("JWT_SECRET", SECRET)
        patch.setenv("JWT_ISSUER", "food-ordering-auth")
        app = runpy.run_path(str(ROOT / "main.py"))["app"]
        with TestClient(app) as client:
            app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(upstream))
            try:
                yield client
            finally:
                client.portal.call(app.state.http.aclose)


@pytest.mark.parametrize(
    "resource,host",
    [
        ("auth/verify", "auth-service"),
        ("orders", "order-service"),
        ("payments/order/1", "payment-service"),
        ("deliveries/order/1", "delivery-service"),
        ("restaurants/3/menu", "restaurant-service"),
        ("menu-items/4", "restaurant-service"),
    ],
)
def test_forwarding(client, resource, host):
    path = "/api/v1/" + resource
    headers = {
        **authorization(),
        "X-User-Id": "ignore",
        "X-User-Role": "ADMIN",
        "x-internal-key": "ignore",
    }
    data = client.put(path + "?a=1&a=2", headers=headers, content="demo").json()
    assert data["host"] == host and data["path"] == path
    assert (
        data["method"] == "PUT"
        and data["body"] == "demo"
        and data["query"] == "a=1&a=2"
    )
    assert data["headers"]["x-user-id"] == "test-user"
    assert data["headers"]["x-user-role"] == "CUSTOMER"
    assert "x-internal-key" not in data["headers"]


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "auth/login"),
        ("POST", "auth/register"),
        ("GET", "payments/vnpay-return"),
        # VNPAY gửi IPN bằng GET nên route này public, không qua JWT.
        ("GET", "payments/vnpay-ipn"),
        ("POST", "payments/vnpay-ipn"),
    ],
)
def test_public_routes(client, method, path):
    data = client.request(method, "/api/v1/" + path, json={}).json()
    assert data["method"] == method
    assert "x-user-id" not in data["headers"]


@pytest.mark.parametrize(
    "path",
    [
        "auth/verify",
        "payments/order/1",
        "gateway/services",
        "orders",
        "payments/vnpay-return/extra",
    ],
)
def test_protected(client, path):
    assert client.get("/api/v1/" + path).status_code == 401


def test_failures(client):
    assert client.get("/internal/users/1").status_code == 403
    assert client.get("/api/v1/unknown").status_code == 404
    for headers in (
        authorization(exp=1),
        authorization(iss="wrong"),
        {"Authorization": "Bearer bad"},
    ):
        assert client.get("/api/v1/orders", headers=headers).status_code == 401
    response = client.get("/api/v1/orders/timeout", headers=authorization())
    assert (
        response.status_code == 503 and response.json()["code"] == "SERVICE_UNAVAILABLE"
    )


def test_status(client):
    services = client.get("/api/v1/gateway/services", headers=authorization()).json()[
        "services"
    ]
    assert len(services) == 6
    assert services["auth"]["reachable"]
    assert not services["delivery"]["reachable"]
    assert not services["payment"]["reachable"]
    assert client.get("/health").status_code == 200
    assert "http_requests_total" in client.get("/metrics").text
    assert "/api/v1/gateway/services" in client.get("/openapi.json").json()["paths"]


def test_short_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "short")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        runpy.run_path(str(ROOT / "main.py"))
