import pytest
from fastapi.testclient import TestClient
from firebase_admin import auth

from fishreview.main import Settings, create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("FIREBASE_AUTH_EMULATOR_HOST", raising=False)
    app = create_app(Settings(firebase_project_id="demo-fishreview"))
    with TestClient(app) as test_client:
        yield test_client


def test_health_does_not_require_firebase_configuration():
    with TestClient(
        create_app(Settings(firebase_project_id="", firebase_auth_emulator_host=""))
    ) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "header", [None, "Basic abc", "Bearer", "Bearer too many values"]
)
def test_me_requires_bearer_token(client, monkeypatch, header):
    def unexpected_verification(*args, **kwargs):
        pytest.fail("A missing or malformed bearer header reached Firebase")

    monkeypatch.setattr(auth, "verify_id_token", unexpected_verification)
    response = client.get(
        "/api/me", headers={"Authorization": header} if header else {}
    )
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert "Authorization bearer header" in response.json()["detail"]


@pytest.mark.parametrize(
    ("error_type", "detail"),
    [
        (auth.InvalidIdTokenError, "Invalid Firebase ID token."),
        (auth.ExpiredIdTokenError, "expired"),
    ],
)
def test_me_rejects_invalid_tokens(client, monkeypatch, error_type, detail):
    def verify(token, *, app):
        raise error_type("SDK message", None)

    monkeypatch.setattr(auth, "verify_id_token", verify)
    response = client.get("/api/me", headers={"Authorization": "Bearer invalid"})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert detail in response.json()["detail"]
    assert "SDK message" not in response.text


def test_me_returns_only_verified_account_fields(client, monkeypatch):
    def verify(token, *, app):
        assert token == "id-token"
        assert app.project_id == "demo-fishreview"
        return {
            "uid": "user-123",
            "email": "researcher@example.test",
            "email_verified": False,
        }

    monkeypatch.setattr(auth, "verify_id_token", verify)
    response = client.get("/api/me", headers={"Authorization": "Bearer id-token"})
    assert response.status_code == 200
    assert response.json() == {"uid": "user-123", "email": "researcher@example.test"}
    assert response.headers["Cache-Control"] == "no-store"


def test_me_reports_certificate_fetch_failure_as_unavailable(client, monkeypatch):
    def verify(token, *, app):
        raise auth.CertificateFetchError("SDK message", None)

    monkeypatch.setattr(auth, "verify_id_token", verify)
    response = client.get("/api/me", headers={"Authorization": "Bearer id-token"})
    assert response.status_code == 503
    assert "SDK message" not in response.text


def test_me_reports_missing_firebase_configuration():
    settings = Settings(firebase_project_id="", firebase_auth_emulator_host="")
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/me", headers={"Authorization": "Bearer id-token"})
    assert response.status_code == 503


def test_browser_can_send_authorization_header(client):
    response = client.options(
        "/api/me",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"


def test_local_frontend_accepts_both_loopback_hostnames():
    settings = Settings(frontend_origin="http://localhost:3001")
    with TestClient(create_app(settings)) as client:
        response = client.options(
            "/api/videos",
            headers={
                "Origin": "http://127.0.0.1:3001",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:3001"


def test_emulator_requires_demo_project(monkeypatch):
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", "127.0.0.1:9099")
    settings = Settings(
        firebase_project_id="real-project", firebase_auth_emulator_host="127.0.0.1:9099"
    )
    with (
        pytest.raises(RuntimeError, match=r"demo-\* project"),
        TestClient(create_app(settings)),
    ):
        pass


def test_emulator_environment_cannot_bypass_settings(monkeypatch):
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", "attacker.example:9099")
    settings = Settings(
        firebase_project_id="real-project", firebase_auth_emulator_host=""
    )
    with (
        pytest.raises(RuntimeError, match="must match"),
        TestClient(create_app(settings)),
    ):
        pass


def test_emulator_rejects_non_loopback_host(monkeypatch):
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", "localhost:9099@attacker.example")
    settings = Settings(firebase_project_id="demo-fishreview")
    with (
        pytest.raises(RuntimeError, match="loopback host"),
        TestClient(create_app(settings)),
    ):
        pass
