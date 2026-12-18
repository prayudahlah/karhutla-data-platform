"""Flow Prefect: inferensi risiko harian ke ``risk_prediction_daily``.

Alur satu run:

1. bangun tabel fitur Gold (``ml.feature_publish``),
2. tentukan tanggal prediksi (default: partisi fitur terakhir),
3. jalankan inference untuk setiap model di satu direktori run
   (same-day ``lgbm-temporal-29`` dan D-D+2 ``cell-risk-3d``),
4. publish ``risk_prediction_daily`` ke Iceberg dengan parity check,
5. salin mart ke Postgres bila ``DATABASE_DSN`` tersedia.

Deployment harian ada di ``prefect.yaml`` (``ml-inference-daily``). Flow ini
tidak membangun Gold; jalankan refresh Gold lebih dulu (lihat P1-3 di roadmap).

Contoh manual::

    python -m flows.ml_inference --date 2026-11-30
    python -m flows.ml_inference --run-id 20261130T020000Z --skip-sync
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
from prefect import flow, task

from batch.gold import garage_sync
from batch.gold import publish as gold_publish
from common.config import load_dotenv
from common.job_metrics import record_job_metrics
from common.lineage import record_lineage_event
from common.structured_log import log_event, set_run_id
from ml.config import MLSettings
from ml.feature_publish import publish_feature_tables
from ml.predict import (
    DEFAULT_MODEL_NAME,
    InferenceError,
    latest_feature_date,
    run_inference,
)
from serving.sync_marts import sync_marts

#: Model yang biasanya dilatih dalam satu run temporal.
INFERENCE_MODEL_NAMES: tuple[str, ...] = (
    DEFAULT_MODEL_NAME,
    "lgbm-cell-risk-3d",
    "cell-risk-3d",
)


class InferencePipelineError(RuntimeError):
    """Konfigurasi atau data tidak cukup untuk menjalankan inferensi."""


def _published_root(settings: MLSettings) -> Path:
    return Path(os.environ.get("GOLD_PUBLISH_ROOT", settings.gold_root / "published"))


def _iceberg_root(settings: MLSettings) -> Path:
    return Path(os.environ.get("ICEBERG_ROOT", settings.gold_root / "_iceberg"))


def discover_model_dirs(
    settings: MLSettings,
    *,
    run_id: str | None = None,
    model_dirs: list[str] | None = None,
    model_names: tuple[str, ...] = INFERENCE_MODEL_NAMES,
) -> list[Path]:
    """Cari artefak model untuk inferensi.

    Urutan: ``model_dirs`` eksplisit, lalu ``run_id``, lalu run terbaru **per
    nama model** (model D-D+2 bisa berasal dari run yang lebih lama daripada
    model same-day).
    """
    if model_dirs:
        resolved = [Path(item) for item in model_dirs]
        missing = [str(path) for path in resolved if not (path / "model.joblib").is_file()]
        if missing:
            raise InferencePipelineError(
                "Artefak model tidak ditemukan: " + ", ".join(missing)
            )
        return resolved

    root = settings.temporal_model_root
    # Model D-D+2 (cell-risk-3d) dilatih dan disimpan di direktori sibling
    # `models/cell-risk-3d/<run_id>/...`, bukan di dalam models/temporal.
    search_roots = [root]
    sibling = root.parent / "cell-risk-3d"
    if sibling.is_dir():
        search_roots.append(sibling)

    if run_id:
        found = [
            search_root / run_id / name
            for search_root in search_roots
            for name in model_names
            if (search_root / run_id / name / "model.joblib").is_file()
        ]
        if not found:
            raise InferencePipelineError(
                f"Tidak ada artefak model di {root / run_id}. "
                "Jalankan `task ml-train` lebih dulu."
            )
        return found

    existing_roots = [item for item in search_roots if item.is_dir()]
    if not existing_roots:
        raise InferencePipelineError(
            f"Direktori model tidak ditemukan: {root}. Jalankan `task ml-train`."
        )
    runs = sorted(
        (
            child
            for search_root in existing_roots
            for child in search_root.iterdir()
            if child.is_dir()
        ),
        key=lambda path: (path.stat().st_mtime, path.name),
        reverse=True,
    )
    selected: list[Path] = []
    for name in model_names:
        for run_dir in runs:
            candidate = run_dir / name
            if (candidate / "model.joblib").is_file():
                selected.append(candidate)
                break
    if not selected:
        raise InferencePipelineError(
            f"Tidak ada artefak model di {root}. Jalankan `task ml-train` lebih dulu."
        )
    return selected


def resolve_prediction_date(settings: MLSettings, raw: str | date | None) -> date:
    if raw is None or raw == "":
        return latest_feature_date(settings)
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw))
    except ValueError as exc:
        raise InferencePipelineError(f"Tanggal prediksi tidak valid: {raw!r}") from exc


@task(name="publish-gold-features", retries=1, retry_delay_seconds=30, log_prints=True)
def publish_features(settings: MLSettings) -> dict[str, Any]:
    manifest = publish_feature_tables(settings, require_context=True)
    return {
        "cell_rows": manifest["cell_rows"],
        "province_rows": manifest["province_rows"],
        "dates": manifest["date_range"]["dates"],
        "manifest_path": manifest["manifest_path"],
    }


@task(name="predict-horizon", retries=1, retry_delay_seconds=10, log_prints=True)
def predict_horizon(
    model_dir: str,
    prediction_date: date,
    output_root: str,
    settings: MLSettings,
) -> dict[str, Any]:
    return run_inference(
        model_dir=Path(model_dir),
        prediction_date=prediction_date,
        output_root=Path(output_root),
        settings=settings,
    )


@task(name="publish-predictions", retries=1, retry_delay_seconds=30, log_prints=True)
def publish_predictions(
    prediction_date: date,
    settings: MLSettings,
    run_id: str | None,
) -> list[dict[str, Any]]:
    gold_root = _published_root(settings)
    iceberg_root = _iceberg_root(settings)
    catalog = gold_publish.load_catalog(iceberg_root)
    connection = duckdb.connect()
    try:
        return gold_publish.publish_all(
            catalog,
            connection,
            gold_root,
            mode="upsert",
            tables=("risk_prediction_daily",),
            strict=True,
            run_id=run_id,
            iceberg_root=iceberg_root,
            partition_value=prediction_date,
        )
    finally:
        connection.close()


@task(name="sync-serving-marts", retries=1, retry_delay_seconds=30, log_prints=True)
def sync_serving(settings: MLSettings) -> dict[str, int] | dict[str, str]:
    dsn = os.environ.get("DATABASE_DSN", "").strip()
    if not dsn:
        return {"skipped": "DATABASE_DSN kosong"}
    schema = os.environ.get("DATABASE_SCHEMA", "public")
    return sync_marts(_iceberg_root(settings), dsn, schema)


@task(name="sync-gold-garage", retries=1, retry_delay_seconds=30, log_prints=True)
def sync_garage_mirror(
    prediction_date: date,
    settings: MLSettings,
) -> dict[str, Any]:
    """Perbarui mirror Garage untuk prediksi baru + tabel Gold/ML lain."""
    store = garage_sync.build_store()
    published_root = _published_root(settings)
    catalog_root = Path(
        os.environ.get(
            "GOLD_GARAGE_ICEBERG_ROOT",
            str(published_root.parent / "_iceberg_garage"),
        )
    )
    warehouse = os.environ.get(
        "GOLD_GARAGE_ICEBERG_WAREHOUSE", garage_sync.DEFAULT_WAREHOUSE
    )
    return garage_sync.sync_gold(
        store,
        published_root=published_root,
        catalog_root=catalog_root,
        warehouse=warehouse,
        mode="upsert",
        tables=("risk_prediction_daily",),
        partition_value=prediction_date,
        run_id=prediction_date.isoformat(),
        source_state=_iceberg_root(settings) / "publish_state.json",
    )


@flow(name="ml-inference-daily", log_prints=True)
def inference_pipeline(
    prediction_date: str | None = None,
    run_id: str | None = None,
    model_dirs: list[str] | None = None,
    build_features: bool = True,
    publish: bool = True,
    sync: bool = True,
    sync_garage: bool = True,
) -> dict[str, Any]:
    """Jalankan inferensi harian untuk semua horizon yang tersedia."""
    load_dotenv(".env")
    started = time.perf_counter()
    set_run_id(run_id)
    settings = MLSettings.from_env()

    try:
        feature_summary: dict[str, Any] | None = None
        if build_features:
            feature_summary = publish_features(settings)

        resolved_date = resolve_prediction_date(settings, prediction_date)
        selected_models = discover_model_dirs(
            settings, run_id=run_id, model_dirs=model_dirs
        )
        output_root = _published_root(settings) / "risk_prediction_daily"

        model_summaries = [
            predict_horizon(
                str(model_dir),
                resolved_date,
                str(output_root),
                settings,
            )
            for model_dir in selected_models
        ]

        publish_summary: list[dict[str, Any]] | None = None
        if publish:
            publish_summary = publish_predictions(resolved_date, settings, run_id)

        sync_summary: dict[str, Any] | None = None
        if sync:
            sync_summary = sync_serving(settings)

        garage_summary: dict[str, Any] | None = None
        if publish and sync_garage:
            garage_summary = sync_garage_mirror(resolved_date, settings)
    except Exception as exc:
        duration = time.perf_counter() - started
        record_job_metrics(
            job="ml-inference-daily",
            status="failed",
            duration_seconds=duration,
            error_rows=1,
        )
        log_event(
            "prefect-ml-inference",
            "ERROR",
            "ml-inference-daily gagal",
            run_id=run_id or "-",
            duration_seconds=round(duration, 3),
            error=str(exc),
        )
        record_lineage_event(
            run_id=run_id or "-",
            job="ml.inference",
            inputs=["gold.cell_daily", "gold.ml_feature_cell_day"],
            outputs=[],
            status="failed",
            details={"error": str(exc)},
        )
        raise

    duration = time.perf_counter() - started
    total_rows = sum(int(item.get("rows") or 0) for item in model_summaries)
    error_rows = sum(
        int((item.get("status_counts") or {}).get("error", 0))
        for item in model_summaries
    )
    model_versions = sorted(
        {
            str(item.get("model_version"))
            for item in model_summaries
            if item.get("model_version")
        }
    )
    summary: dict[str, Any] = {
        "prediction_date": resolved_date.isoformat(),
        "models": [
            {
                "model_dir": str(model_dir),
                "model_version": item.get("model_version"),
                "horizon_days": item.get("horizon_days"),
                "target_date": item.get("target_date"),
                "rows": item.get("rows"),
                "status_counts": item.get("status_counts"),
                "errors": item.get("errors"),
            }
            for model_dir, item in zip(selected_models, model_summaries, strict=True)
        ],
        "features": feature_summary,
        "published": bool(publish_summary),
        "sync": sync_summary,
        "garage": garage_summary,
    }
    record_job_metrics(
        job="ml-inference-daily",
        status="success",
        duration_seconds=duration,
        rows=total_rows,
        error_rows=error_rows,
        model_version=",".join(model_versions) or None,
    )
    record_lineage_event(
        run_id=run_id or resolved_date.isoformat(),
        job="ml.inference",
        inputs=["gold.cell_daily", "gold.ml_feature_cell_day"],
        outputs=["gold.risk_prediction_daily"],
        consumers=["serving.postgres", "fastapi", "dashboard-react"],
        details={
            "prediction_date": resolved_date.isoformat(),
            "rows": total_rows,
            "model_versions": model_versions,
            "status_counts": {
                str(item.get("model_version")): item.get("status_counts")
                for item in model_summaries
            },
        },
    )
    log_event(
        "prefect-ml-inference",
        "INFO",
        "ml-inference-daily selesai",
        run_id=run_id or resolved_date.isoformat(),
        duration_seconds=round(duration, 3),
        row_count=total_rows,
        model_versions=model_versions,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inferensi risiko harian lalu publish + sync",
    )
    parser.add_argument("--date", help="tanggal prediksi YYYY-MM-DD (default: fitur terakhir)")
    parser.add_argument("--run-id", help="direktori run di data/gold/models/temporal")
    parser.add_argument(
        "--model-dir",
        action="append",
        dest="model_dirs",
        help="direktori artefak model; boleh diulang",
    )
    parser.add_argument("--skip-features", action="store_true")
    parser.add_argument("--skip-publish", action="store_true")
    parser.add_argument("--skip-sync", action="store_true")
    parser.add_argument("--skip-garage", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        inference_pipeline(
            prediction_date=args.date,
            run_id=args.run_id,
            model_dirs=args.model_dirs,
            build_features=not args.skip_features,
            publish=not args.skip_publish,
            sync=not args.skip_sync,
            sync_garage=not args.skip_garage,
        )
    except (InferenceError, InferencePipelineError) as exc:
        print(str(exc))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
