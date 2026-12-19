from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from scripts.restore_mlflow import restore_mlflow_backup


def _make_backup(root: Path) -> None:
    root.mkdir(parents=True)
    db = root / "mlflow.db"
    con = sqlite3.connect(db)
    con.execute("create table experiments (experiment_id text)")
    con.execute("create table runs (run_uuid text)")
    con.execute("create table metrics (key text)")
    con.execute("create table params (key text)")
    con.execute("create table tags (key text)")
    con.execute("create table registered_models (name text)")
    con.execute(
        "create table model_versions "
        "(name text, version int, run_id text, source text, status text)"
    )
    con.execute("insert into experiments values ('1')")
    con.execute("insert into runs values ('run-1')")
    con.execute("insert into registered_models values ('model-lr')")
    con.execute(
        "insert into model_versions values "
        "('model-lr', 1, 'run-1', 'runs:/run-1/model.joblib', 'READY')"
    )
    con.commit()
    con.close()
    art = root / "artifacts" / "1" / "run-1" / "artifacts"
    art.mkdir(parents=True)
    (art / "model.joblib").write_bytes(b"model-bytes")
    (art / "metrics.json").write_text(json.dumps({"pr_auc": 0.7}), encoding="utf-8")


def test_restore_mlflow_backup_copies_and_validates(tmp_path: Path) -> None:
    backup = tmp_path / "backup" / "mlflow"
    _make_backup(backup)
    target = tmp_path / "restore" / "mlflow"

    result = restore_mlflow_backup(backup, target)

    assert result["ok"] is True
    assert result["checksum_match"] is True
    assert result["sqlite"]["integrity"] == "ok"
    assert result["sqlite"]["counts"]["runs"] == 1
    assert result["model_versions_artifact_missing"] == []
    assert (target / "artifacts" / "1" / "run-1" / "artifacts" / "model.joblib").is_file()
