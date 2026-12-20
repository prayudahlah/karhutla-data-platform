"""Flow Prefect: publish Gold, sync mart, dan maintenance Iceberg.

Flow ini **tidak** membangun Gold dengan dbt. Yang dijadwalkan adalah langkah
yang sebelumnya manual:

- ``gold_daily``: katalog → publish Iceberg (parity) → sync Postgres.
- ``gold_maintenance``: expire snapshot → backup katalog/warehouse → verify.

Bangun Gold tetap lewat ``task gold-build``/dbt; setelah itu flow ini yang
menjaga Iceberg dan Postgres tetap sinkron.

Contoh manual::

    python -m flows.batch_daily publish
    python -m flows.batch_daily maintenance
"""

from __future__ import annotations

import argparse
import json
import os
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import duckdb
from prefect import flow, task

from batch.gold import catalog as gold_catalog
from batch.gold import garage_sync
from batch.gold import publish as gold_publish
from common.config import load_dotenv
from common.job_metrics import record_job_metrics
from common.lineage import record_lineage_event
from common.structured_log import log_event, set_run_id
from serving.sync_marts import sync_marts


class BatchDailyError(RuntimeError):
    """Data atau konfigurasi tidak siap untuk publish/sync."""


def _gold_root() -> Path:
    return Path(os.environ.get("GOLD_PUBLISH_ROOT", "data/gold/published"))


def _iceberg_root() -> Path:
    return Path(os.environ.get("ICEBERG_ROOT", "data/gold/_iceberg"))


def _catalog_root() -> Path:
    return Path(os.environ.get("GOLD_CATALOG_ROOT", "data/gold/_catalog"))


def _events_path() -> Path:
    return Path(os.environ.get("LINEAGE_LOG_PATH") or gold_catalog.DEFAULT_EVENTS_PATH)


def _garage_catalog_root() -> Path:
    return Path(
        os.environ.get(
            "GOLD_GARAGE_ICEBERG_ROOT",
            str(_gold_root().parent / "_iceberg_garage"),
        )
    )


def _garage_warehouse() -> str:
    return os.environ.get("GOLD_GARAGE_ICEBERG_WAREHOUSE", garage_sync.DEFAULT_WAREHOUSE)


@task(name="refresh-catalog", retries=1, retry_delay_seconds=10, log_prints=True)
def refresh_catalog(run_id: str | None = None) -> dict[str, Any]:
    contract_dir = Path(
        os.environ.get("GOLD_CONTRACT_ROOT", gold_catalog.DEFAULT_CONTRACT_DIR)
    )
    resolved_run_id = run_id or gold_catalog._default_run_id()
    catalog = gold_catalog.build_catalog(contract_dir, resolved_run_id)
    events_path = _events_path()
    lineage = gold_catalog.build_lineage(
        contract_dir,
        resolved_run_id,
        events_path=events_path if events_path.is_file() else None,
    )
    written = gold_catalog.write_artifacts(_catalog_root(), catalog, lineage)
    return {
        "run_id": resolved_run_id,
        "written": written,
        "event_count": lineage.get("event_count", 0),
    }


@task(name="publish-gold", retries=1, retry_delay_seconds=30, log_prints=True)
def publish_gold(run_id: str | None = None) -> list[dict[str, Any]]:
    iceberg_root = _iceberg_root()
    catalog = gold_publish.load_catalog(iceberg_root)
    connection = duckdb.connect()
    try:
        return gold_publish.publish_all(
            catalog,
            connection,
            _gold_root(),
            mode="full",
            strict=True,
            run_id=run_id or gold_publish._default_run_id(),
            iceberg_root=iceberg_root,
        )
    finally:
        connection.close()


@task(name="sync-serving-marts", retries=1, retry_delay_seconds=30, log_prints=True)
def sync_serving() -> dict[str, int] | dict[str, str]:
    dsn = os.environ.get("DATABASE_DSN", "").strip()
    if not dsn:
        return {"skipped": "DATABASE_DSN kosong"}
    schema = os.environ.get("DATABASE_SCHEMA", "public")
    return sync_marts(_iceberg_root(), dsn, schema)


@task(name="sync-gold-garage", retries=1, retry_delay_seconds=30, log_prints=True)
def sync_gold_garage(run_id: str | None = None) -> dict[str, Any]:
    """Mirror Gold Iceberg + Parquet (termasuk fitur ML) ke Garage."""
    store = garage_sync.build_store()
    return garage_sync.sync_gold(
        store,
        published_root=_gold_root(),
        catalog_root=_garage_catalog_root(),
        warehouse=_garage_warehouse(),
        clean=False,
        run_id=run_id,
        source_state=_iceberg_root() / "publish_state.json",
    )


@task(name="expire-snapshots", retries=1, retry_delay_seconds=10, log_prints=True)
def expire_snapshots(
    retention_days: int = 30,
    min_snapshots: int = 2,
) -> list[dict[str, Any]]:
    catalog = gold_publish.load_catalog(_iceberg_root())
    return gold_publish.expire_snapshots(
        catalog,
        tuple(gold_publish.TABLES),
        retention_days,
        min_snapshots,
    )


@task(name="backup-iceberg", retries=1, retry_delay_seconds=10, log_prints=True)
def backup_iceberg(destination: str | None = None) -> dict[str, Any]:
    target = Path(
        destination or os.environ.get("ICEBERG_BACKUP_ROOT", "data/gold/_iceberg_backup")
    )
    return gold_publish.backup_iceberg(_iceberg_root(), target)


@task(name="verify-gold", retries=1, retry_delay_seconds=10, log_prints=True)
def verify_gold() -> list[dict[str, Any]]:
    catalog = gold_publish.load_catalog(_iceberg_root())
    return gold_publish.verify_all(catalog)


@flow(name="gold-daily", log_prints=True)
def gold_daily(
    publish: bool = True,
    sync: bool = True,
    sync_garage: bool = True,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Publish Gold ke Iceberg lalu sinkronkan mart ke Postgres dan mirror Garage."""
    load_dotenv(".env")
    started = time.perf_counter()
    set_run_id(run_id)
    summary: dict[str, Any] = {"run_id": run_id}
    try:
        summary["catalog"] = refresh_catalog(run_id)
        resolved_run_id = str(
            (summary["catalog"] or {}).get("run_id") or run_id or "-"
        )
        set_run_id(resolved_run_id)
        summary["run_id"] = resolved_run_id
        if publish:
            summary["published"] = publish_gold(run_id)
        if sync:
            summary["sync"] = sync_serving()
        if sync_garage and (publish or sync):
            summary["garage"] = sync_gold_garage(resolved_run_id)
    except Exception as exc:
        duration = time.perf_counter() - started
        record_job_metrics(
            job="gold-daily",
            status="failed",
            duration_seconds=duration,
        )
        log_event(
            "prefect-gold-daily",
            "ERROR",
            "gold-daily gagal",
            run_id=run_id or "-",
            duration_seconds=round(duration, 3),
            error=str(exc),
        )
        record_lineage_event(
            run_id=run_id or "-",
            job="gold.daily",
            inputs=["silver.firms.hotspot", "silver.open_meteo.weather"],
            outputs=[],
            status="failed",
            details={"error": str(exc)},
        )
        raise
    duration = time.perf_counter() - started
    resolved_run_id = str(summary.get("run_id") or run_id or "-")
    published_rows = sum(
        int(item.get("rows") or item.get("row_count") or 0)
        for item in (summary.get("published") or [])
        if isinstance(item, dict)
    )
    record_job_metrics(
        job="gold-daily",
        status="success",
        duration_seconds=duration,
        rows=published_rows,
    )
    record_lineage_event(
        run_id=resolved_run_id,
        job="gold.daily",
        inputs=[
            "silver.firms.hotspot",
            "silver.open_meteo.weather",
            "silver.open_meteo.air_quality",
            "silver.mcd64a1.burn_scar",
        ],
        outputs=[
            "gold.cell_daily",
            "gold.province_daily",
            "gold.burn_scar_monthly",
        ],
        consumers=["serving.postgres", "fastapi", "dashboard-react", "ml.training"],
        details={
            "published_rows": published_rows,
            "published": bool(publish),
            "synced": bool(sync),
        },
    )
    log_event(
        "prefect-gold-daily",
        "INFO",
        "gold-daily selesai",
        run_id=resolved_run_id,
        duration_seconds=round(duration, 3),
        row_count=published_rows,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return summary


@flow(name="gold-maintenance", log_prints=True)
def gold_maintenance(
    retention_days: int = 30,
    min_snapshots: int = 2,
    backup: bool = True,
) -> dict[str, Any]:
    """Expire snapshot lama, backup katalog/warehouse, lalu verifikasi."""
    load_dotenv(".env")
    started = time.perf_counter()
    summary: dict[str, Any] = {}
    try:
        summary = {
            "expired": expire_snapshots(retention_days, min_snapshots),
        }
        if backup:
            summary["backup"] = backup_iceberg()
        summary["verified"] = verify_gold()
    except Exception as exc:
        duration = time.perf_counter() - started
        record_job_metrics(
            job="gold-maintenance",
            status="failed",
            duration_seconds=duration,
        )
        log_event(
            "prefect-gold-maintenance",
            "ERROR",
            "gold-maintenance gagal",
            duration_seconds=round(duration, 3),
            error=str(exc),
        )
        raise
    duration = time.perf_counter() - started
    record_job_metrics(
        job="gold-maintenance",
        status="success",
        duration_seconds=duration,
        rows=len(summary.get("verified") or []),
    )
    log_event(
        "prefect-gold-maintenance",
        "INFO",
        "gold-maintenance selesai",
        duration_seconds=round(duration, 3),
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Publish/sync Gold harian atau maintenance Iceberg",
    )
    parser.add_argument("action", choices=["publish", "maintenance"])
    parser.add_argument("--skip-publish", action="store_true")
    parser.add_argument("--skip-sync", action="store_true")
    parser.add_argument("--skip-garage", action="store_true")
    parser.add_argument("--no-backup", action="store_true")
    parser.add_argument("--retention-days", type=int, default=30)
    parser.add_argument("--min-snapshots", type=int, default=2)
    parser.add_argument("--run-id", help="run id untuk publish_state")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.action == "publish":
        gold_daily(
            publish=not args.skip_publish,
            sync=not args.skip_sync,
            sync_garage=not args.skip_garage,
            run_id=args.run_id,
        )
    else:
        gold_maintenance(
            retention_days=args.retention_days,
            min_snapshots=args.min_snapshots,
            backup=not args.no_backup,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
