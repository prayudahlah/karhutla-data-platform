"""Restore dan verifikasi backup MLflow (SQLite + artifacts) ke target terisolasi.

Script tidak menimpa volume produksi; target default harus diberikan lewat
``--target`` (mis. folder sementara). Validasi yang dilakukan:
- copy folder backup MLflow ke target;
- checksum sha256 + jumlah file/byte sebelum vs sesudah copy;
- ``PRAGMA integrity_check`` SQLite dan jumlah baris tabel utama;
- keberadaan file artifact untuk setiap model version terdaftar.

Jalankan::

    python scripts/restore_mlflow.py --backup-dir backups/<stamp>/mlflow \
        --target backups/mlflow-restore --out backups/mlflow-restore-report.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

MAIN_TABLES = (
    "experiments",
    "runs",
    "metrics",
    "params",
    "tags",
    "registered_models",
    "model_versions",
)


def _tree_checksums(root: Path) -> dict[str, Any]:
    files: dict[str, dict[str, Any]] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rel = path.relative_to(root).as_posix()
        files[rel] = {"bytes": path.stat().st_size, "sha256": digest}
    return {
        "files": len(files),
        "bytes": sum(item["bytes"] for item in files.values()),
        "items": files,
    }


def _sqlite_report(db_path: Path) -> dict[str, Any]:
    connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        cursor = connection.cursor()
        integrity = cursor.execute("pragma integrity_check").fetchone()
        counts: dict[str, int | None] = {}
        for table in MAIN_TABLES:
            try:
                counts[table] = int(cursor.execute(f"select count(*) from {table}").fetchone()[0])
            except sqlite3.Error:
                counts[table] = None
        versions: list[dict[str, Any]] = []
        try:
            rows = cursor.execute(
                "select name, version, run_id, source, status from model_versions"
            ).fetchall()
            for name, version, run_id, source, status in rows:
                versions.append(
                    {
                        "name": name,
                        "version": str(version),
                        "run_id": run_id,
                        "source": source,
                        "status": status,
                    }
                )
        except sqlite3.Error:
            versions = []
        return {
            "integrity": integrity[0] if integrity else None,
            "counts": counts,
            "model_versions": versions,
        }
    finally:
        connection.close()


def restore_mlflow_backup(backup_dir: Path, target: Path) -> dict[str, Any]:
    if not backup_dir.is_dir():
        raise FileNotFoundError(f"Folder backup MLflow tidak ditemukan: {backup_dir}")
    db_source = backup_dir / "mlflow.db"
    if not db_source.is_file():
        raise FileNotFoundError(f"mlflow.db tidak ditemukan di {backup_dir}")
    before = _tree_checksums(backup_dir)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(backup_dir, target)
    after = _tree_checksums(target)
    sqlite_result = _sqlite_report(target / "mlflow.db")
    artifacts_root = target / "artifacts"
    missing_artifacts: list[dict[str, str]] = []
    for item in sqlite_result["model_versions"]:
        source = str(item.get("source") or "")
        # source: runs:/<run_id>/<artifact-file> -> artifacts/1/<run_id>/artifacts/<file>
        parts = source.split("/")
        if source.startswith("runs:/") and len(parts) >= 3:
            run_id, filename = parts[1], parts[-1]
            candidates = list(artifacts_root.glob(f"*/{run_id}/artifacts/{filename}"))
            if not candidates:
                missing_artifacts.append(
                    {"name": str(item["name"]), "version": str(item["version"]), "source": source}
                )
    return {
        "backup_dir": str(backup_dir),
        "target": str(target),
        "before": {k: before[k] for k in ("files", "bytes")},
        "after": {k: after[k] for k in ("files", "bytes")},
        "checksum_match": before["items"] == after["items"],
        "sqlite": sqlite_result,
        "model_versions_artifact_missing": missing_artifacts,
        "ok": (
            before["items"] == after["items"]
            and sqlite_result["integrity"] == "ok"
            and not missing_artifacts
            and (sqlite_result["counts"].get("runs") or 0) > 0
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore/verifikasi backup MLflow")
    parser.add_argument("--backup-dir", type=Path, required=True)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = restore_mlflow_backup(args.backup_dir, args.target)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
