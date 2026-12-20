"""Endpoint cuaca harian per provinsi."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query

from serving.auth import require_user
from serving.db import GoldStore
from serving.deps import get_store
from serving.queries import province_date_filters

router = APIRouter(prefix="/weather", tags=["weather"], dependencies=[Depends(require_user)])


@router.get("/daily")
def weather_daily(
    province: str | None = Query(default=None),
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    store: GoldStore = Depends(get_store),
) -> dict[str, Any]:
    """Cuaca harian provinsi dan penanda kelengkapan jam."""
    where, params = province_date_filters(province, start, end)
    rows = store.query(
        f"""
        select
            province,
            date,
            temp_max,
            rh_min,
            precip_sum,
            wind_speed_max,
            vpd_max,
            weather_hours,
            weather_complete
        from province_daily
        {where}
        order by date asc, province asc
        limit ? offset ?
        """,
        [*params, limit, offset],
    )
    return {"count": len(rows), "rows": rows}


@router.get("/summary")
def weather_summary(
    province: str | None = Query(default=None),
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    store: GoldStore = Depends(get_store),
) -> dict[str, Any]:
    """Ringkasan cuaca per provinsi untuk rentang tanggal.

    Agregat dihitung di SQL agar rentang panjang tidak terpotong batas limit
    endpoint harian.
    """
    where, params = province_date_filters(province, start, end)
    rows = store.query(
        f"""
        select
            province,
            round(avg(temp_max), 2) as temp_max_mean,
            max(temp_max) as temp_max_max,
            round(avg(rh_min), 2) as rh_min_mean,
            round(avg(precip_sum), 2) as precip_mean,
            round(sum(precip_sum), 2) as precip_sum,
            max(wind_speed_max) as wind_speed_max,
            max(vpd_max) as vpd_max,
            count(*) as days,
            sum(case when weather_complete then 1 else 0 end) as weather_complete_days
        from province_daily
        {where}
        group by province
        order by province asc
        """,
        params,
    )
    return {"count": len(rows), "rows": rows}
