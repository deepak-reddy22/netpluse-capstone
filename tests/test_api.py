from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint() -> None:
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_uses_release_version() -> None:
    version = Path(__file__).resolve().parents[1].joinpath("VERSION")
    assert app.version == version.read_text(encoding="utf-8").strip()


def test_vite_origin_can_send_preflight_request() -> None:
    response = TestClient(app).options(
        "/devices",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
