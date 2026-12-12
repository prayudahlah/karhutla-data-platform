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
# Prediksi boleh kosong bila inferensi belum pernah berjalan.
OPTIONAL_TABLES = frozenset({"gold_risk_prediction_daily"})


def _restore_ok(counts: dict[str, int]) -> bool:
    if not counts:
        return False
    return all(
        int(value) > 0
        for table, value in counts.items()
        if table not in OPTIONAL_TABLES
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


def _latest_backup(root: Path) -> Path:
    """Folder backup terbaru yang punya manifest.json."""
    if not root.is_dir():
        raise FileNotFoundError(f"Folder backup tidak ditemukan: {root}")
    candidates = sorted(
        (
            child
            for child in root.iterdir()
            if child.is_dir() and (child / "manifest.json").is_file()
        ),
        key=lambda child: child.name,
    )
    if not candidates:
        raise FileNotFoundError(f"Tidak ada backup ber-manifest di {root}")
    return candidates[-1]


def _load_manifest(backup_dir: Path) -> dict:
    path = backup_dir / "manifest.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _backup_info(backup_dir: Path, started_at: datetime) -> dict[str, object]:
    """Metadata backup + umur backup sebagai proxy RPO."""
    manifest = _load_manifest(backup_dir)
    info: dict[str, object] = {
        "dir": str(backup_dir),
        "created_at": manifest.get("created_at"),
        "git_commit": manifest.get("git_commit"),
        "age_seconds": None,
    }
    try:
        created = datetime.fromisoformat(str(manifest["created_at"]))
        if created.tzinfo is None:
            created = created.replace(tzinfo=UTC)
        info["age_seconds"] = round((started_at - created).total_seconds(), 2)
    except (KeyError, ValueError):
        pass
    return info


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


def _iceberg_published_at(target: Path) -> str | None:
    """Ambil published_at dari pointer Iceberg hasil restore."""
    for name in ("current.json", "publish_state.json"):
        path = target / name
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        value = payload.get("published_at")
        if value:
            return str(value)
    return None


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
    return {
        "path": str(target),
        "published_at": _iceberg_published_at(target),
        "check_exit": check.returncode,
        "check": check.stdout[-2000:],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore Postgres + Iceberg Gold")
    parser.add_argument("--postgres", type=Path, help="File pg_dump custom format")
    parser.add_argument("--iceberg", type=Path, help="Folder backup Iceberg")
    parser.add_argument(
        "--backup-dir",
        type=Path,
        help="Folder hasil scripts/backup.py (ambil dump + iceberg + manifest)",
    )
    parser.add_argument(
        "--latest",
        action="store_true",
        help="Pakai backup terbaru di --backup-root",
    )
    parser.add_argument("--backup-root", type=Path, default=ROOT / "backups")
    parser.add_argument(
        "--iceberg-root",
        type=Path,
        default=ROOT / "data/gold/_iceberg_restore",
    )
    parser.add_argument("--out", type=Path, default=ROOT / "backups/restore-report.json")
    args = parser.parse_args()

    backup_dir = args.backup_dir
    if args.latest:
        backup_dir = _latest_backup(args.backup_root)
    if backup_dir is not None:
        if args.postgres is None and (backup_dir / "postgres.dump").is_file():
            args.postgres = backup_dir / "postgres.dump"
        if args.iceberg is None and (backup_dir / "iceberg").is_dir():
            args.iceberg = backup_dir / "iceberg"

    if not args.postgres and not args.iceberg:
        parser.error("Isi minimal --postgres, --iceberg, --backup-dir, atau --latest")

    started_at = datetime.now(UTC)
    report: dict[str, object] = {
        "created_at": started_at.isoformat(),
        "postgres": None,
        "iceberg": None,
    }
    if args.postgres:
        report["postgres"] = _restore_postgres(args.postgres)
    if args.iceberg:
        report["iceberg"] = _restore_iceberg(args.iceberg, args.iceberg_root)

    finished_at = datetime.now(UTC)
    duration = (finished_at - started_at).total_seconds()
    report["finished_at"] = finished_at.isoformat()
    report["rto_seconds"] = round(duration, 2)

    if backup_dir is not None:
        report["backup"] = _backup_info(backup_dir, started_at)

    postgres_counts = report["postgres"] or {}
    iceberg_result = report["iceberg"] or {}
    parity_ok = iceberg_result.get("check_exit") == 0 if iceberg_result else None
    report["ok"] = _restore_ok(postgres_counts) and parity_ok is not False

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
