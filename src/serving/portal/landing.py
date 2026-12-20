"""Statistik ringkasan landing page dari tabel Gold canonical.

Landing page tidak boleh menyimpan angka statis karena angka dapat berubah
setelah backfill/refresh Gold. Modul ini menghitung ringkasan periode
September 2026 langsung dari ``province_daily``, ``burn_scar_monthly``, dan
``cell_daily`` lalu memformatnya untuk Jinja maupun portal React.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import date
from typing import Any

from serving.db import GoldStore

LOGGER = logging.getLogger("serving.portal.landing")

PERIOD_START = date(2026, 9, 1)
PERIOD_END = date(2026, 9, 30)
PERIOD_LABEL = "September 2026"
BURN_MONTH = "2026-09"
CACHE_TTL_SECONDS = 60.0

_CACHE_LOCK = threading.Lock()
_CACHE: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}


def _fmt_int(value: Any) -> str:
    return f"{int(round(float(value or 0))):,}".replace(",", ".")


def _fmt_pct(numerator: Any, denominator: Any) -> str:
    den = float(denominator or 0)
    if den <= 0:
        return "0,0%"
    return f"{(float(numerator or 0) / den * 100):.1f}".replace(".", ",") + "%"


def _unavailable_stats() -> dict[str, Any]:
    dash = "\u2014"
    level = {"count": 0, "count_label": dash, "pct_label": dash}
    return {
        "available": False,
        "period_label": PERIOD_LABEL,
        "period_start": PERIOD_START.isoformat(),
        "period_end": PERIOD_END.isoformat(),
        "hotspot_total": 0,
        "hotspot_total_label": dash,
        "confirmed_ratio_label": dash,
        "confirmed_total": 0,
        "confirmed_total_label": dash,
        "scar_area_km2": 0.0,
        "scar_area_label": dash,
        "province_count": 0,
        "province_count_label": dash,
        "cell_days": 0,
        "cell_days_label": dash,
        "levels": {
            "kuat": dict(level),
            "sedang": dict(level),
            "lemah": dict(level),
            "kandidat": dict(level),
        },
    }


def build_landing_stats(
    hotspot_row: dict[str, Any] | None,
    scar_row: dict[str, Any] | None,
    cell_row: dict[str, Any] | None,
) -> dict[str, Any]:
    """Bangun payload landing dari hasil query agregat (mudah diuji)."""
    h = hotspot_row or {}
    scar = scar_row or {}
    cells = cell_row or {}

    total = int(h.get("hotspot_total") or 0)
    tiers = {
        "kuat": int(h.get("hotspot_kuat") or 0),
        "sedang": int(h.get("hotspot_sedang") or 0),
        "lemah": int(h.get("hotspot_lemah") or 0),
        "kandidat": int(h.get("hotspot_kandidat") or 0),
    }
    confirmed = tiers["kuat"] + tiers["sedang"]
    scar_area = float(scar.get("scar_area_km2") or 0.0)
    province_count = int(h.get("province_count") or 0)
    cell_days = int(cells.get("cell_days") or 0)
    levels = {
        name: {
            "count": value,
            "count_label": _fmt_int(value),
            "pct_label": _fmt_pct(value, total),
        }
        for name, value in tiers.items()
    }
    return {
        "available": True,
        "period_label": PERIOD_LABEL,
        "period_start": PERIOD_START.isoformat(),
        "period_end": PERIOD_END.isoformat(),
        "hotspot_total": total,
        "hotspot_total_label": _fmt_int(total),
        "confirmed_ratio_label": _fmt_pct(confirmed, total),
        "confirmed_total": confirmed,
        "confirmed_total_label": _fmt_int(confirmed),
        "scar_area_km2": round(scar_area, 2),
        "scar_area_label": _fmt_int(round(scar_area)),
        "province_count": province_count,
        "province_count_label": _fmt_int(province_count),
        "cell_days": cell_days,
        "cell_days_label": _fmt_int(cell_days),
        "levels": levels,
    }


def _query_landing_stats(store: GoldStore) -> dict[str, Any]:
    start = PERIOD_START.isoformat()
    end = PERIOD_END.isoformat()
    hotspot_row = store.query_one(
        """
        select
            coalesce(sum(hotspot_count), 0) as hotspot_total,
            coalesce(sum(hotspot_kuat), 0) as hotspot_kuat,
            coalesce(sum(hotspot_sedang), 0) as hotspot_sedang,
            coalesce(sum(hotspot_lemah), 0) as hotspot_lemah,
            coalesce(sum(hotspot_kandidat), 0) as hotspot_kandidat,
            count(distinct province) as province_count
        from province_daily
        where date >= ? and date <= ?
        """,
        [start, end],
    )
    scar_row = store.query_one(
        """
        select
            coalesce(sum(scar_area_km2), 0) as scar_area_km2,
            coalesce(sum(scar_pixels), 0) as scar_pixels
        from burn_scar_monthly
        where burn_month = ?
        """,
        [BURN_MONTH],
    )
    cell_row = store.query_one(
        """
        select count(*) as cell_days
        from cell_daily
        where date >= ? and date <= ?
        """,
        [start, end],
    )
    return build_landing_stats(hotspot_row, scar_row, cell_row)


def get_landing_stats(store: GoldStore) -> dict[str, Any]:
    """Ambil statistik landing dengan cache singkat; fallback aman bila Gold belum siap."""
    key = (
        id(store),
        PERIOD_START.isoformat(),
        PERIOD_END.isoformat(),
        BURN_MONTH,
    )
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
        if cached is not None and now - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]

    try:
        stats = _query_landing_stats(store)
    except Exception as exc:  # noqa: BLE001 - landing tetap harus 200 saat Gold belum siap
        LOGGER.warning("Statistik landing tidak tersedia: %s", exc)
        stats = _unavailable_stats()

    if stats.get("available"):
        with _CACHE_LOCK:
            _CACHE[key] = (now, stats)
    return stats
