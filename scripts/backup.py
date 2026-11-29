"""Backup Postgres dan katalog Iceberg Gold."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "backups"
POSTGRES_CONTAINER = os.environ.get("POSTGRES_CONTAINER", "karhutla-postgres")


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


def main() -> int:
    parser = argparse.ArgumentParser(description="Backup Postgres + Iceberg Gold")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--skip-postgres", action="store_true")
    parser.add_argument("--skip-iceberg", action="store_true")
    args = parser.parse_args()

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    destination = args.out / stamp
    destination.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {
        "created_at": datetime.now(UTC).isoformat(),
        "git_commit": _git_commit(),
        "postgres": None,
        "iceberg": None,
    }

    if not args.skip_postgres:
        postgres = destination / "postgres.dump"
        _postgres_dump(postgres)
        manifest["postgres"] = {"path": str(postgres), "bytes": postgres.stat().st_size}

    if not args.skip_iceberg:
        iceberg = destination / "iceberg"
        _iceberg_backup(iceberg)
        manifest["iceberg"] = {"path": str(iceberg)}

    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2, default=str),
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
