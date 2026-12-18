"""Backup Postgres dan katalog Iceberg Gold."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "backups"
POSTGRES_CONTAINER = os.environ.get("POSTGRES_CONTAINER", "karhutla-postgres")
MLFLOW_CONTAINER = os.environ.get("MLFLOW_CONTAINER", "karhutla-mlflow")
_STAMP = re.compile(r"^\d{8}T\d{6}Z$")


def _git_commit() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _postgres_dump(target: Path) -> None:
    result = subprocess.run(
        [
            "docker",
            "exec",
            POSTGRES_CONTAINER,
            "pg_dump",
            "-U",
            "karhutla",
            "-d",
            "karhutla",
            "-Fc",
        ],
        capture_output=True,
        check=True,
    )
    target.write_bytes(result.stdout)


def _iceberg_backup(target: Path) -> None:
    env = {**os.environ, "ICEBERG_ROOT": str(ROOT / "data/gold/_iceberg")}
    subprocess.run(
        [sys.executable, "-m", "batch.gold.publish", "--backup", str(target)],
        cwd=ROOT,
        env=env,
        check=True,
    )


def _garage_backup(destination: Path, prefix: str) -> dict:
    scripts_dir = str(ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import backup_garage

    return backup_garage.backup_objects(
        destination,
        prefix=prefix,
    )


def _mlflow_backup(destination: Path) -> dict:
    """Salin isi /mlflow (SQLite registry + artifacts) dari container."""
    if destination.exists():
        shutil.rmtree(destination)
    subprocess.run(
        ["docker", "cp", f"{MLFLOW_CONTAINER}:/mlflow", str(destination)],
        capture_output=True,
        check=True,
    )
    files = [path for path in destination.rglob("*") if path.is_file()]
    return {
        "path": str(destination),
        "files": len(files),
        "bytes": sum(path.stat().st_size for path in files),
    }


def prune_backups(
    root: Path,
    *,
    daily: int = 7,
    weekly: int = 4,
) -> list[Path]:
    """Retensi backup: simpan N harian terbaru + N mingguan (ISO week) unik."""
    if not root.is_dir():
        return []
    candidates = sorted(
        (
            child
            for child in root.iterdir()
            if child.is_dir()
            and _STAMP.match(child.name)
            and (child / "manifest.json").is_file()
        ),
        key=lambda path: path.name,
        reverse=True,
    )
    keep: set[Path] = set(candidates[: max(0, daily)])
    seen_weeks: set[tuple[int, int]] = set()
    for child in candidates:
        if child in keep:
            continue
        try:
            stamp = datetime.strptime(child.name, "%Y%m%dT%H%M%SZ")
        except ValueError:
            continue
        week = stamp.isocalendar()[:2]
        if week in seen_weeks:
            continue
        if len(seen_weeks) >= weekly:
            continue
        seen_weeks.add(week)
        keep.add(child)
    removed: list[Path] = []
    for child in candidates:
        if child not in keep:
            shutil.rmtree(child, ignore_errors=True)
            removed.append(child)
    return removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Backup Postgres, Iceberg Gold, Garage, dan MLflow"
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--skip-postgres", action="store_true")
    parser.add_argument("--skip-iceberg", action="store_true")
    parser.add_argument("--skip-garage", action="store_true")
    parser.add_argument("--skip-mlflow", action="store_true")
    parser.add_argument(
        "--garage-prefix",
        default="",
        help="Prefix Garage yang dibackup; kosong berarti seluruh bucket.",
    )
    parser.add_argument("--retention-daily", type=int, default=7)
    parser.add_argument("--retention-weekly", type=int, default=4)
    args = parser.parse_args(argv)

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    destination = args.out / stamp
    destination.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {
        "created_at": datetime.now(UTC).isoformat(),
        "git_commit": _git_commit(),
        "postgres": None,
        "iceberg": None,
        "garage": None,
        "mlflow": None,
    }

    if not args.skip_postgres:
        postgres = destination / "postgres.dump"
        _postgres_dump(postgres)
        manifest["postgres"] = {"path": str(postgres), "bytes": postgres.stat().st_size}

    if not args.skip_iceberg:
        iceberg = destination / "iceberg"
        _iceberg_backup(iceberg)
        manifest["iceberg"] = {"path": str(iceberg)}

    if not args.skip_garage:
        garage = _garage_backup(destination / "garage", args.garage_prefix)
        manifest["garage"] = {
            "path": str(garage["destination"]),
            "bucket": garage["bucket"],
            "objects": garage["objects"],
            "bytes": garage["bytes"],
        }

    if not args.skip_mlflow:
        manifest["mlflow"] = _mlflow_backup(destination / "mlflow")

    removed = prune_backups(
        args.out,
        daily=args.retention_daily,
        weekly=args.retention_weekly,
    )
    manifest["retention"] = {
        "daily": args.retention_daily,
        "weekly": args.retention_weekly,
        "removed": [str(path) for path in removed],
    }

    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2, default=str),
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
