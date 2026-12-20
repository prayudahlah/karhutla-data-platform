from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from serving.main import create_app
from serving.settings import Settings

VIEWER = {"Remote-User": "viewer", "Remote-Groups": "viewer"}
OPERATOR = {"Remote-User": "ops", "Remote-Groups": "operator"}
ADMIN = {"Remote-User": "admin", "Remote-Groups": "admin"}

DATA_ENDPOINTS = (
    "/hotspots/daily",
    "/frp/daily",
    "/burn-scar/monthly",
    "/weather/daily",
    "/air-quality/daily",
    "/cells/hotspots",
    "/meta/provinces",
    "/meta/latest",
    "/predictions/daily",
)


def _client(tmp_path: Path) -> TestClient:
    return TestClient(
        create_app(
            Settings(
                gold_root=tmp_path / "gold",
                auth_required=True,
                audit_log_path=tmp_path / "audit.jsonl",
            )
        )
    )


def test_livez_public_without_auth(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/livez")
    assert response.status_code == 200


def test_readyz_public_without_auth(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/readyz")
    # Tanpa Gold, readiness melaporkan 503 (bukan 401/403).
    assert response.status_code == 503


@pytest.mark.parametrize("path", DATA_ENDPOINTS)
def test_data_api_requires_login(tmp_path: Path, path: str) -> None:
    with _client(tmp_path) as client:
        assert client.get(path).status_code == 401


@pytest.mark.parametrize("path", DATA_ENDPOINTS)
def test_data_api_allows_authenticated_viewer(tmp_path: Path, path: str) -> None:
    with _client(tmp_path) as client:
        response = client.get(path, headers=VIEWER)
    # With an empty gold root the handler may return 503, tetapi bukan 401/403:
    # autentikasi & otorisasi viewer sudah lolos.
    assert response.status_code in {200, 400, 503}
    assert response.status_code not in {401, 403}


def test_admin_matrix(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/admin").status_code == 401
        assert client.get("/admin", headers=VIEWER).status_code == 403
        assert client.get("/admin", headers=OPERATOR).status_code == 403
        assert client.get("/admin", headers=ADMIN).status_code == 200


def test_operator_status_matrix(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/ops/status").status_code == 401
        assert client.get("/ops/status", headers=VIEWER).status_code == 403
        assert client.get("/ops/status", headers=OPERATOR).status_code == 200
        assert client.get("/ops/status", headers=ADMIN).status_code == 200


def test_sensitive_access_is_audited_for_denied_and_allowed(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        client.get("/admin")
        client.get("/admin", headers=VIEWER)
        client.get("/admin", headers=ADMIN)
        client.get("/ops/status", headers=OPERATOR)
        client.get("/predictions/daily")

    records = [
        json.loads(line)
        for line in (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [(r["path"], r["status"]) for r in records] == [
        ("/admin", 401),
        ("/admin", 403),
        ("/admin", 200),
        ("/ops/status", 200),
        ("/predictions/daily", 401),
    ]
    for record in records:
        assert {"ts", "user", "groups", "method", "path", "status", "run_id"} <= set(record)
        assert record["run_id"]
    assert records[1]["user"] == "viewer"
    assert records[3]["user"] == "ops"
    assert records[3]["groups"] == "operator"
