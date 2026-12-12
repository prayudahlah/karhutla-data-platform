"""Restore Postgres dan Iceberg dari backup M6."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POSTGRES_CONTAINER = os.environ.get("POSTGRES_CONTAINER", "karhutla-postgres")
RESTORE_DB = "karhutla_restore"
MART_TABLES = (
    "gold_cell_daily",
    "gold_province_daily",
    "gold_burn_scar_monthly",
    "gold_risk_prediction_daily",
)


def _psql(sql: str, database: str = "karhutla") -> str:
    result = subprocess.run(
        [
            "docker",
            "exec",
            POSTGRES_CONTAINER,
            "psql",
            "-U",
            "karhutla",
            "-d",
            database,
            "-t",
            "-A",
            "-c",
            sql,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def _restore_postgres(dump: Path) -> dict[str, int]:
    _psql(f'drop database if exists "{RESTORE_DB}"', database="postgres")
    _psql(f'create database "{RESTORE_DB}"', database="postgres")
    data = dump.read_bytes()
    subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            POSTGRES_CONTAINER,
            "pg_restore",
            "-U",
            "karhutla",
            "-d",
            RESTORE_DB,
            "--no-owner",
            "--no-privileges",
        ],
        input=data,
        check=True,
    )
    counts = {
        table: int(_psql(f"select count(*) from {table}", database=RESTORE_DB))
        for table in MART_TABLES
    }
    return counts


def _restore_iceberg(source: Path, target: Path) -> dict[str, object]:
    if target.exists():
        shutil.rmtree(target)
    env = {**os.environ, "ICEBERG_ROOT": str(target)}
    subprocess.run(
        [sys.executable, "-m", "batch.gold.publish", "--restore", str(source)],
        cwd=ROOT,
        env=env,
        check=True,
    )
    check = subprocess.run(
        [sys.executable, "-m", "batch.gold.publish", "--check"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    return {"path": str(target), "check_exit": check.returncode, "check": check.stdout[-2000:]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore Postgres + Iceberg Gold")
    parser.add_argument("--postgres", type=Path, help="File pg_dump custom format")
    parser.add_argument("--iceberg", type=Path, help="Folder backup Iceberg")
    parser.add_argument(
        "--iceberg-root",
        type=Path,
        default=ROOT / "data/gold/_iceberg_restore",
    )
    parser.add_argument("--out", type=Path, default=ROOT / "backups/latest-restore.json")
    args = parser.parse_args()

    if not args.postgres and not args.iceberg:
        parser.error("Isi minimal --postgres atau --iceberg")

    report: dict[str, object] = {
        "created_at": datetime.now(UTC).isoformat(),
        "postgres": None,
        "iceberg": None,
    }
    if args.postgres:
        report["postgres"] = _restore_postgres(args.postgres)
    if args.iceberg:
        report["iceberg"] = _restore_iceberg(args.iceberg, args.iceberg_root)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
