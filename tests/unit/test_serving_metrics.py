from __future__ import annotations

from fastapi.testclient import TestClient

from serving.main import create_app
from serving.settings import Settings


def test_metrics_endpoint_exposes_request_count(tmp_path) -> None:
    app = create_app(Settings(gold_root=tmp_path))
    with TestClient(app) as client:
        client.get("/openapi.json")
        response = client.get("/metrics")

    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "api_requests_total" in response.text
    assert 'path="/openapi.json"' in response.text


def test_metrics_endpoint_is_not_counted(tmp_path) -> None:
    app = create_app(Settings(gold_root=tmp_path))
    with TestClient(app) as client:
        client.get("/metrics")
        response = client.get("/metrics")

    assert 'path="/metrics"' not in response.text
