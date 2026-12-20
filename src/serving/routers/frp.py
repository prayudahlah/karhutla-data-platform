"""Endpoint Fire Radiative Power (FRP) harian."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query

from serving.auth import require_user
from serving.db import GoldStore
from serving.deps import get_store
from serving.queries import province_date_filters

router = APIRouter(prefix="/frp", tags=["frp"], dependencies=[Depends(require_user)])


@router.get("/daily")
def frp_daily(
    province: str | None = Query(default=None),
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    store: GoldStore = Depends(get_store),
) -> dict[str, Any]:
    """Rata-rata, total, dan puncak FRP per provinsi per hari."""
    where, params = province_date_filters(province, start, end)
    rows = store.query(
        f"""
        select province, date, frp_sum, frp_mean, frp_max
        from province_daily
        {where}
        order by date asc, province asc
        limit ? offset ?
        """,
        [*params, limit, offset],
    )
    return {"count": len(rows), "rows": rows}
