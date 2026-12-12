"""Endpoint kesehatan dan kesegaran data Gold."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, Depends

from serving.db import GoldStore
from serving.deps import get_settings, get_store
from serving.settings import Settings

router = APIRouter(tags=["health"])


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


@router.get("/health")
def health(
    store: GoldStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Status layanan, jumlah baris, freshness, dan pointer Iceberg."""
    row_counts = {
        table: int(store.query_one(f"select count(*) as n from {table}")["n"])  # type: ignore[index]
        for table in ("province_daily", "burn_scar_monthly", "cell_daily")
    }
    latest = store.query_one(
        """
        select
            max(date) as latest_date,
            max(freshness_at) as latest_ingest,
            count(distinct province) as province_count
        from province_daily
        """
    )
    return {
        "status": "ok",
        "row_counts": row_counts,
        "latest_date": latest["latest_date"] if latest else None,
        "latest_ingest": latest["latest_ingest"] if latest else None,
        "province_count": latest["province_count"] if latest else 0,
        "iceberg": _iceberg_status(settings),
        "predictions": _predictions_status(store, settings),
    }
