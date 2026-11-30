import base64
import json
from http.cookies import SimpleCookie

import httpx
import pytest
from fastapi.testclient import TestClient
from jose import jwt

from uois_bridge import main as bridge
from spa_catalog.main import app as catalog


@pytest.fixture
def client(monkeypatch):
    requests = []
    real_async_client = httpx.AsyncClient
    catalog_transport = httpx.ASGITransport(app=catalog)

    class Transport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            requests.append(request)
            if request.url.host == "spa_catalog":
                return await catalog_transport.handle_async_request(request)
            if request.url.host == "apollo":
                return httpx.Response(200, json={"data": {"ok": True}})
            raise AssertionError(f"Unexpected upstream: {request.url}")

    def async_client(*args, **kwargs):
        return real_async_client(*args, transport=Transport(), **kwargs)

    test_client = TestClient(bridge.app)
    monkeypatch.setattr(bridge, "SPA_CATALOG_URL", "http://spa_catalog:8000")
    monkeypatch.setattr(bridge, "LOGOUT_URL", "/fake-logout")
    monkeypatch.setattr(bridge.httpx, "AsyncClient", async_client)
    return test_client, requests


def test_catalog_index_spa_and_assets_through_bridge(client):
    test_client, requests = client
    response = test_client.get("/index")
    assert response.status_code == 200
    assert 'href="/ug/"' in response.text

    response = test_client.get("/ug", follow_redirects=False)
    assert response.headers["location"] == "/ug/"
    response = test_client.get("/ug/deep/link?test=1")
    assert response.status_code == 200
    assert "/generic/es/StandaloneEntry.js" in response.text
    assert requests[-1].url.query == b"test=1"
    assert test_client.get("/generic/es/StandaloneEntry.js").status_code == 200
    assert test_client.get("/generic/client/route").status_code == 200


def test_graphql_keeps_identity_bridge_and_oauth_endpoints(client):
    test_client, requests = client
    principal = base64.b64encode(json.dumps({"claims": [{"typ": "oid", "val": "user-1"}]}).encode()).decode()
    response = test_client.post(
        "/api/gql",
        headers={"x-ms-client-principal": principal},
        json={"query": "{ me { id } }"},
    )
    assert response.json() == {"data": {"ok": True}}
    assert requests[-1].url.host == "apollo"
    assert requests[-1].headers["cookie"].startswith("authorization=")
    assert test_client.get("/oauth/publickey").status_code == 200
    assert test_client.post("/api/gql", json={"query": "{ me { id } }"}).status_code == 401
    assert test_client.get("/logout", follow_redirects=False).headers["location"] == "/fake-logout"


def test_bridge_token_is_signed_for_local_user(client, monkeypatch):
    test_client, requests = client
    user_id = "51d101a0-81f1-44ca-8366-6cf51432e8d6"
    monkeypatch.setattr(bridge, "LOCAL_USER_MAP", {"user-1": user_id})
    principal = base64.b64encode(json.dumps({"claims": [{"typ": "oid", "val": "user-1"}]}).encode()).decode()

    response = test_client.post(
        "/api/gql",
        headers={"x-ms-client-principal": principal},
        json={"query": "{ me { id } }"},
    )
    assert response.status_code == 200
    cookies = SimpleCookie(requests[-1].headers["cookie"])
    token = cookies["authorization"].value
    public_key = test_client.get("/oauth/publickey").text
    claims = jwt.decode(token, public_key, algorithms=["RS256"])
    assert claims["sub"] == user_id
    assert claims["user_id"] == user_id


def test_catalog_serves_applications_outside_repository_cwd(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    test_client = TestClient(catalog)
    assert 'href="/ug/"' in test_client.get("/index").text
    assert "/api/gql" in test_client.get("/ug/").text
    assert test_client.get("/generic/es/StandaloneEntry.js").status_code == 200


def test_catalog_does_not_receive_identity_or_credentials(client):
    test_client, requests = client
    response = test_client.get(
        "/index",
        headers={
            "x-ms-client-principal": "principal",
            "authorization": "Bearer token",
            "cookie": "authorization=token",
        },
    )
    assert response.status_code == 200
    headers = requests[-1].headers
    assert "x-ms-client-principal" not in headers
    assert "authorization" not in headers
    assert "cookie" not in headers


def test_unavailable_catalog_returns_502(monkeypatch):
    class Transport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            raise httpx.ConnectError("Catalog unavailable", request=request)

    real_async_client = httpx.AsyncClient
    test_client = TestClient(bridge.app)
    monkeypatch.setattr(bridge, "SPA_CATALOG_URL", "http://spa_catalog:8000")
    monkeypatch.setattr(
        bridge.httpx, "AsyncClient",
        lambda *args, **kwargs: real_async_client(*args, transport=Transport(), **kwargs),
    )
    response = test_client.get("/index")
    assert response.status_code == 502
    assert "Catalog unavailable" in response.json()["detail"]
