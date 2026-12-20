"""Daftar provinsi yang tersedia di Gold."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from serving.auth import require_user
from serving.db import GoldStore
from serving.deps import get_store

router = APIRouter(prefix="/meta", tags=["meta"], dependencies=[Depends(require_user)])


@router.get("/provinces")
def list_provinces(store: GoldStore = Depends(get_store)) -> dict[str, Any]:
    """Provinsi yang muncul di province_daily, urut alfabet."""
    rows = store.query(
        "select distinct province from province_daily order by province"
    )
    return {"count": len(rows), "provinces": [row["province"] for row in rows]}


@router.get("/latest")
def latest_data(store: GoldStore = Depends(get_store)) -> dict[str, Any]:
    """Tanggal data terbaru tanpa query row count berat seperti ``/health``."""
    row = (
        store.query_one(
            """
            select
                max(date) as latest_date,
                max(freshness_at) as latest_ingest
            from province_daily
            """
        )
        or {}
    )
    return {
        "latest_date": row.get("latest_date"),
        "latest_ingest": row.get("latest_ingest"),
    }
