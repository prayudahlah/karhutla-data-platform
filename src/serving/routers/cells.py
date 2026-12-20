"""Endpoint peta hotspot per sel grid 0,25 derajat."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from serving.auth import require_user
from serving.db import GoldStore
from serving.deps import get_store

router = APIRouter(prefix="/cells", tags=["cells"], dependencies=[Depends(require_user)])


@router.get("/hotspots")
def cells_hotspots(
    date_: date | None = Query(default=None, alias="date"),
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    province: str | None = Query(default=None),
    min_hotspot: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    store: GoldStore = Depends(get_store),
) -> dict[str, Any]:
    """Sel grid yang punya hotspot pada satu tanggal atau rentang.

    Bila ``start``/``end`` diisi, hotspot dijumlahkan per sel sehingga peta
    menampilkan seluruh periode terpilih, bukan hanya hari terakhir.
    """
    if date_ is None and start is None and end is None:
        raise HTTPException(
            status_code=400,
            detail="Isi parameter date, atau start dan end.",
        )

    clauses: list[str] = []
    params: list[Any] = []
    if date_ is not None:
        clauses.append("date = ?")
        params.append(date_)
    else:
        if start is not None:
            clauses.append("date >= ?")
            params.append(start)
        if end is not None:
            clauses.append("date <= ?")
            params.append(end)
    if province:
        clauses.append("province = ?")
        params.append(province)

    where = "where " + " and ".join(clauses)
    rows = store.query(
        f"""
        select
            cell_id,
            max(date) as date,
            min(cell_lat) as cell_lat,
            min(cell_lon) as cell_lon,
            min(province) as province,
            sum(hotspot_count) as hotspot_count,
            sum(hotspot_kuat) as hotspot_kuat,
            sum(hotspot_sedang) as hotspot_sedang,
            sum(hotspot_lemah) as hotspot_lemah,
            sum(hotspot_kandidat) as hotspot_kandidat,
            round(sum(frp_sum), 3) as frp_sum,
            max(scar_area_km2_cum) as scar_area_km2_cum,
            bool_or(weather_complete) as weather_complete
        from cell_daily
        {where}
        group by cell_id
        having sum(hotspot_count) >= ?
        order by hotspot_count desc, cell_id asc
        limit ? offset ?
        """,
        [*params, min_hotspot, limit, offset],
    )
    return {"count": len(rows), "rows": rows}
