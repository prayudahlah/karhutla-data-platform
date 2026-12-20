"""Endpoint kesehatan dan kesegaran data Gold.

Kontrak endpoint dipisahkan:

- ``/livez``: liveness proses (tanpa DB/Gold), dipakai healthcheck container.
- ``/readyz``: readiness dependensi Gold/DB, tanpa ``count(*)`` atau file freshness.
- ``/health``: deep diagnostics (row counts, freshness, pointer Iceberg), di-cache
  singkat agar tidak memicu query berat berulang kali.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from serving.db import GoldStore
from serving.deps import get_settings, get_store
from serving.settings import Settings

router = APIRouter(tags=["health"])

_HEALTH_CACHE_TTL_SECONDS = 10.0
_HEALTH_CACHE: dict[tuple[str, ...], tuple[float, dict[str, Any]]] = {}
_HEALTH_CACHE_LOCK = threading.Lock()


def _health_cache_key(store: GoldStore, settings: Settings) -> tuple[str, ...]:
    return (
        str(store.root),
        str(store.dsn or ""),
        store.schema,
        str(settings.iceberg_root),
        str(settings.prediction_stale_hours),
    )


def _iceberg_status(settings: Settings) -> dict[str, Any]:
    """Status pointer Iceberg: kapan publish, snapshot, dan stale."""
    state_path = settings.iceberg_root / "publish_state.json"
    current_path = settings.iceberg_root / "current.json"
    published_at: str | None = None
    snapshots: dict[str, int] = {}

    if state_path.is_file():
        payload = json.loads(state_path.read_text(encoding="utf-8"))
        published_at = payload.get("published_at")
    if current_path.is_file():
        payload = json.loads(current_path.read_text(encoding="utf-8"))
        published_at = published_at or payload.get("published_at")
        snapshots = payload.get("snapshots", {})

    if not published_at:
        return {"status": "missing", "stale": True, "snapshots": snapshots}

    try:
        published = datetime.fromisoformat(published_at)
    except ValueError:
        return {"status": "invalid", "stale": True, "snapshots": snapshots}
    if published.tzinfo is None:
        published = published.replace(tzinfo=UTC)
    age_hours = (datetime.now(UTC) - published).total_seconds() / 3600
    return {
        "status": "ok",
        "published_at": published_at,
        "age_hours": round(age_hours, 2),
        "stale": age_hours > 26,
        "snapshots": snapshots,
    }


def _as_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime(value.year, value.month, value.day)
    else:
        try:
            parsed = datetime.fromisoformat(str(value))
        except ValueError:
            return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _predictions_status(
    store: GoldStore,
    settings: Settings,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Kesegaran tabel prediksi: kapan inference terakhir berjalan."""
    current = now or datetime.now(UTC)
    try:
        row = store.query_one(
            """
            select
                count(*) as n,
                max(date) as latest_date,
                max(target_date) as latest_target_date,
                max(predicted_at) as latest_predicted_at
            from risk_prediction_daily
            """
        )
    except Exception:  # tabel belum ada / Gold tidak bisa dibaca
        return {
            "status": "missing",
            "stale": True,
            "rows": 0,
            "latest_date": None,
            "stale_after_hours": settings.prediction_stale_hours,
        }

    if not row or int(row["n"] or 0) == 0:
        return {
            "status": "missing",
            "stale": True,
            "rows": 0,
            "latest_date": None,
            "stale_after_hours": settings.prediction_stale_hours,
        }

    latest_date = row["latest_date"]
    predicted_at = _as_datetime(row["latest_predicted_at"]) or _as_datetime(latest_date)
    age_hours = (
        (current - predicted_at).total_seconds() / 3600 if predicted_at else None
    )
    return {
        "status": "ok" if age_hours is not None else "invalid",
        "rows": int(row["n"]),
        "latest_date": (
            latest_date.isoformat() if hasattr(latest_date, "isoformat") else latest_date
        ),
        "latest_target_date": row["latest_target_date"],
        "latest_predicted_at": (
            predicted_at.isoformat() if predicted_at else None
        ),
        "age_hours": round(age_hours, 2) if age_hours is not None else None,
        "stale": age_hours is None or age_hours > settings.prediction_stale_hours,
        "stale_after_hours": settings.prediction_stale_hours,
    }


@router.get("/livez")
def livez() -> dict[str, str]:
    """Liveness proses saja; tidak menyentuh Gold/DB. Dipakai healthcheck container."""
    return {"status": "ok"}


@router.get("/readyz")
def readyz(store: GoldStore = Depends(get_store)) -> dict[str, str]:
    """Readiness dependensi: tabel Gold dapat diakses tanpa ``count(*)``."""
    try:
        store.query_one(
            """
            select
                (select 1 from province_daily limit 1) as province_daily,
                (select 1 from burn_scar_monthly limit 1) as burn_scar_monthly,
                (select 1 from cell_daily limit 1) as cell_daily,
                (select 1 from risk_prediction_daily limit 1) as risk_prediction_daily
            """
        )
    except Exception as exc:  # noqa: BLE001 - readiness melaporkan 503
        raise HTTPException(status_code=503, detail="Gold belum siap") from exc
    return {"status": "ok"}


@router.get("/health")
def health(
    store: GoldStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Deep diagnostics: jumlah baris, freshness, dan pointer Iceberg.

    Respons di-cache singkat agar endpoint diagnostik ini tidak memicu query
    ``count(*)`` berulang pada setiap request monitoring.
    """
    key = _health_cache_key(store, settings)
    now = time.monotonic()
    with _HEALTH_CACHE_LOCK:
        cached = _HEALTH_CACHE.get(key)
        if cached is not None and now - cached[0] < _HEALTH_CACHE_TTL_SECONDS:
            return cached[1]

    counts = (
        store.query_one(
            """
            select
                (select count(*) from province_daily) as province_daily,
                (select count(*) from burn_scar_monthly) as burn_scar_monthly,
                (select count(*) from cell_daily) as cell_daily,
                (select max(date) from province_daily) as latest_date,
                (select max(freshness_at) from province_daily) as latest_ingest,
                (select count(distinct province) from province_daily) as province_count
            """
        )
        or {}
    )
    payload = {
        "status": "ok",
        "row_counts": {
            "province_daily": int(counts.get("province_daily") or 0),
            "burn_scar_monthly": int(counts.get("burn_scar_monthly") or 0),
            "cell_daily": int(counts.get("cell_daily") or 0),
        },
        "latest_date": counts.get("latest_date"),
        "latest_ingest": counts.get("latest_ingest"),
        "province_count": int(counts.get("province_count") or 0),
        "iceberg": _iceberg_status(settings),
        "predictions": _predictions_status(store, settings),
    }
    with _HEALTH_CACHE_LOCK:
        _HEALTH_CACHE[key] = (time.monotonic(), payload)
    return payload
