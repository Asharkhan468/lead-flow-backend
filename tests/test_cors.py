from fastapi.testclient import TestClient

from backend.main import create_app


def test_login_preflight_allows_local_frontend_origin() -> None:
    response = TestClient(create_app()).options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "POST" in response.headers["access-control-allow-methods"]


def test_cors_does_not_allow_unconfigured_origins() -> None:
    response = TestClient(create_app()).options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://untrusted.example",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert "access-control-allow-origin" not in response.headers
