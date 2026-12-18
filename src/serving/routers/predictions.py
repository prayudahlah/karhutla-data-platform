"""Endpoint prediksi risiko harian dari tabel Gold ``risk_prediction_daily``."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query

from serving.auth import Identity, require_user
from serving.db import GoldStore
from serving.deps import get_store

router = APIRouter(prefix="/predictions", tags=["predictions"])

PREDICTION_COLUMNS = """
    date,
    target_date,
    horizon_days,
    cell_id,
    input_record_id,
    province,
    cell_lat,
    cell_lon,
    risk_score,
    risk_tier,
    model_version,
    predicted_at,
    status
"""


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return str(value.isoformat())
    return str(value)


@router.get("/daily")
def predictions_daily(
    prediction_date: date | None = Query(default=None, alias="date"),
    province: str | None = Query(default=None),
    horizon_days: int = Query(default=0, ge=0, le=2),
    limit: int = Query(default=1000, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    store: GoldStore = Depends(get_store),
    _identity: Identity = Depends(require_user),
) -> dict[str, Any]:
    """Prediksi risiko per sel untuk satu tanggal prediksi.

    Tanggal default adalah tanggal prediksi terbaru di tabel. Tabel kosong
    tetap mengembalikan 200 dengan ``count`` nol; 503 hanya dipakai kalau
    tabel tidak bisa dibaca.
    """
    selected_date = prediction_date
    if selected_date is None:
        latest = store.query_one("select max(date) as latest from risk_prediction_daily")
        selected_date = latest["latest"] if latest else None

    if selected_date is None:
        return {
            "date": None,
            "horizon_days": horizon_days,
            "model_version": None,
            "count": 0,
            "total": 0,
            "tier_counts": {},
            "rows": [],
        }

    clauses = ["date = ?", "horizon_days = ?"]
    params: list[Any] = [selected_date, horizon_days]
    if province:
        clauses.append("province = ?")
        params.append(province)
    where = " where " + " and ".join(clauses)

    rows = store.query(
        f"""
        select {PREDICTION_COLUMNS}
        from risk_prediction_daily
        {where}
        order by risk_score desc, cell_id asc
        limit ? offset ?
        """,
        [*params, limit, offset],
    )
    tier_rows = store.query(
        f"""
        select risk_tier, count(*) as n
        from risk_prediction_daily
        {where}
        group by risk_tier
        order by risk_tier
        """,
        params,
    )
    tier_counts = {
        str(row["risk_tier"]): int(row["n"])
        for row in tier_rows
        if row["risk_tier"] is not None
    }
    first = rows[0] if rows else {}
    return {
        "date": _iso(selected_date),
        "target_date": first.get("target_date"),
        "horizon_days": first.get("horizon_days", horizon_days),
        "model_version": first.get("model_version"),
        "count": len(rows),
        "total": sum(tier_counts.values()),
        "tier_counts": tier_counts,
        "rows": rows,
    }
