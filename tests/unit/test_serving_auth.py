from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from serving.main import create_app
from serving.settings import Settings


def test_auth_required_defaults_to_true(monkeypatch) -> None:
    """Tanpa AUTH_REQUIRED, API harus menolak request anonim."""
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    assert Settings().auth_required is True


def _client(tmp_path: Path, *, auth_required: bool = True) -> TestClient:
    app = create_app(
        Settings(
            gold_root=tmp_path,
            auth_required=auth_required,
            audit_log_path=tmp_path / "audit.jsonl",
        )
    )
    return TestClient(app)


def test_admin_requires_login_when_auth_enabled(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/admin")

    assert response.status_code == 401
    assert "login" in response.json()["detail"].lower()


def test_admin_forbids_viewer(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get(
            "/admin",
            headers={"Remote-User": "viewer", "Remote-Groups": "viewer"},
        )

    assert response.status_code == 403


def test_admin_allows_admin(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get(
            "/admin",
            headers={"Remote-User": "admin", "Remote-Groups": "admin"},
        )

    assert response.status_code == 200
    # Halaman admin kini dirender portal React; cukup pastikan HTML benar.
    assert "JAGAHUTAN" in response.text


def test_auth_disabled_keeps_local_demo_open(tmp_path: Path) -> None:
    with _client(tmp_path, auth_required=False) as client:
        response = client.get("/admin")

    assert response.status_code == 200


def test_audit_log_records_admin_access(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        client.get(
            "/admin",
            headers={"Remote-User": "viewer", "Remote-Groups": "viewer"},
        )
        client.get(
            "/admin",
            headers={"Remote-User": "admin", "Remote-Groups": "admin"},
        )

    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines]
    assert [record["status"] for record in records] == [403, 200]
    assert records[0]["user"] == "viewer"
    assert records[0]["groups"] == "viewer"
    assert records[1]["user"] == "admin"
    assert records[1]["groups"] == "admin"


def test_predictions_require_login_when_auth_enabled(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/predictions/daily")

    assert response.status_code == 401


def test_ops_requires_login_when_auth_enabled(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/ops/status")

    assert response.status_code == 401


def test_ops_forbids_viewer(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get(
            "/ops/status",
            headers={"Remote-User": "viewer", "Remote-Groups": "viewer"},
        )

    assert response.status_code == 403


def test_ops_allows_operator_and_admin(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        operator = client.get(
            "/ops/status",
            headers={"Remote-User": "ops", "Remote-Groups": "operator"},
        )
        admin = client.get(
            "/ops/status",
            headers={"Remote-User": "admin", "Remote-Groups": "admin"},
        )

    assert operator.status_code == 200
    assert operator.json()["role"] == "operator"
    assert admin.status_code == 200
    assert admin.json()["role"] == "admin"


def test_audit_log_records_ops_access(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        client.get(
            "/ops/status",
            headers={"Remote-User": "ops", "Remote-Groups": "operator"},
        )

    records = [
        json.loads(line)
        for line in (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert records[-1]["path"] == "/ops/status"
    assert records[-1]["status"] == 200
    assert records[-1]["user"] == "ops"
