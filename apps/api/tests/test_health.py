from fastapi.testclient import TestClient

from mira.main import create_app


def test_health() -> None:
    client = TestClient(create_app())
    for path in ("/health", "/healthz"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
