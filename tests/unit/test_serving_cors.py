from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from serving.main import create_app
from serving.settings import Settings


def test_cors_defaults_to_empty(monkeypatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert Settings().cors_origins == ()


def test_cors_parses_comma_separated_origins(monkeypatch) -> None:
    monkeypatch.setenv(
        "CORS_ORIGINS", "https://a.example, https://b.example ,"
    )
    assert Settings().cors_origins == ("https://a.example", "https://b.example")


def _client(tmp_path: Path, origins: tuple[str, ...]) -> TestClient:
    settings = Settings(
        gold_root=tmp_path,
        catalog_root=tmp_path,
        auth_required=False,
        cors_origins=origins,
    )
    return TestClient(create_app(settings))


def test_cors_allows_listed_origin(tmp_path: Path) -> None:
    with _client(tmp_path, ("https://a.example",)) as client:
        response = client.get(
            "/openapi.json", headers={"Origin": "https://a.example"}
        )

    assert response.headers["access-control-allow-origin"] == "https://a.example"


def test_cors_rejects_unlisted_origin(tmp_path: Path) -> None:
    with _client(tmp_path, ("https://a.example",)) as client:
        response = client.get(
            "/openapi.json", headers={"Origin": "https://evil.example"}
        )

    assert "access-control-allow-origin" not in response.headers


def test_cors_absent_when_not_configured(tmp_path: Path) -> None:
    with _client(tmp_path, ()) as client:
        response = client.get("/openapi.json", headers={"Origin": "https://a.example"})

    assert "access-control-allow-origin" not in response.headers
