"""Endpoint kualitas udara harian per provinsi."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query

from serving.auth import require_user
from serving.db import GoldStore
from serving.deps import get_store
from serving.queries import province_date_filters

router = APIRouter(
    prefix="/air-quality",
    tags=["air-quality"],
    dependencies=[Depends(require_user)],
)


@router.get("/daily")
def air_quality_daily(
    province: str | None = Query(default=None),
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    store: GoldStore = Depends(get_store),
) -> dict[str, Any]:
    """PM2.5 harian per provinsi."""
    where, params = province_date_filters(province, start, end)
    rows = store.query(
        f"""
        select province, date, pm25_mean, pm25_max
        from province_daily
        {where}
        order by date asc, province asc
        limit ? offset ?
        """,
        [*params, limit, offset],
    )
    return {"count": len(rows), "rows": rows}


@router.get("/summary")
def air_quality_summary(
    province: str | None = Query(default=None),
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    store: GoldStore = Depends(get_store),
) -> dict[str, Any]:
    """Ringkasan kualitas udara per provinsi untuk rentang tanggal.

    Endpoint ini menghitung agregat di SQL agar rentang panjang (mis. 30 hari
    x 38 provinsi) tidak terpotong batas limit endpoint harian.
    """
    where, params = province_date_filters(province, start, end)
    rows = store.query(
        f"""
        select
            province,
            round(avg(pm25_mean), 2) as pm25_mean,
            max(pm25_max) as pm25_max,
            count(pm25_mean) as days
        from province_daily
        {where}
        group by province
        order by province asc
        """,
        params,
    )
    return {"count": len(rows), "rows": rows}
