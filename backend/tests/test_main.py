from fastapi.testclient import TestClient

from app.main import create_app

client = TestClient(create_app(frontend_dir=None))


def test_health_endpoint() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_hello_endpoint() -> None:
    response = client.get("/api/hello")

    assert response.status_code == 200
    assert response.json() == {"message": "Hello from FastAPI"}


def test_root_serves_sample_page() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Kanban API Scaffold" in response.text
    assert "/assets/app.js" in response.text


def test_static_asset_is_served() -> None:
    response = client.get("/assets/app.js")

    assert response.status_code == 200
    assert 'fetch("/api/hello")' in response.text


def test_exported_frontend_is_served(tmp_path) -> None:
    (tmp_path / "_next" / "static").mkdir(parents=True)
    (tmp_path / "index.html").write_text("<h1>Kanban Studio</h1>", encoding="utf-8")
    (tmp_path / "_next" / "static" / "app.js").write_text(
        "export const ready = true;",
        encoding="utf-8",
    )
    static_client = TestClient(create_app(frontend_dir=tmp_path))

    root = static_client.get("/")
    asset = static_client.get("/_next/static/app.js")

    assert root.status_code == 200
    assert "Kanban Studio" in root.text
    assert asset.status_code == 200
    assert asset.text == "export const ready = true;"
