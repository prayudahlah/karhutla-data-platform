from __future__ import annotations

import hashlib
import json
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from batch.silver import incremental


def _firms_frame(date_value: str, rows: list[dict]) -> pd.DataFrame:
    records = []
    for row in rows:
        records.append(
            {
                "event_id": row["event_id"],
                "source": row["source"],
                "satellite": "N20",
                "instrument": "VIIRS",
                "latitude": 0.5,
                "longitude": 101.5,
                "acq_ts_utc": pd.Timestamp("2026-01-01 01:00:00"),
                "acq_ts_local": pd.Timestamp("2026-01-01 08:00:00"),
                "acq_date": pd.Timestamp(date_value).date(),
                "acq_time": "0100",
                "confidence": "nominal",
                "confidence_score": 80,
                "frp": 4.2,
                "brightness": 330.1,
                "brightness_secondary": 290.3,
                "scan": 0.5,
                "track": 0.4,
                "daynight": "D",
                "version": "2.0NRT",
                "ingested_at": pd.Timestamp(row["ingested_at"]),
                "in_bbox": True,
                "source_file": row["source_file"],
            }
        )
    return pd.DataFrame(records)


def _write_firms_partition(root: Path, date_value: str, rows: list[dict]) -> None:
    folder = root / "firms" / "dataset=hotspot" / f"date={date_value}"
    folder.mkdir(parents=True, exist_ok=True)
    _firms_frame(date_value, rows).to_parquet(folder / "part-00000.parquet", index=False)


def _write_weather_partition(root: Path, date_value: str, rows: list[dict]) -> None:
    folder = root / "open_meteo" / "dataset=weather" / f"date={date_value}"
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    for row in rows:
        records.append(
            {
                "province": "Riau",
                "city": "Kota Pekanbaru",
                "latitude": 0.53,
                "longitude": 101.45,
                "ts_utc": pd.Timestamp(row["ts_utc"]),
                "ts_local": pd.Timestamp(row["ts_utc"]),
                "run_id": row["run_id"],
                "ingestion_timestamp": pd.Timestamp(row["ingestion_timestamp"]),
                "units_json": "{}",
                "temperature_2m": 30.0,
                "relative_humidity_2m": 80.0,
                "precipitation": 0.0,
                "wind_speed_10m": 5.0,
                "wind_direction_10m": 180.0,
                "soil_moisture_0_to_7cm": 0.2,
                "vapour_pressure_deficit": 1.0,
                "et0_fao_evapotranspiration": 4.0,
                "date": pd.Timestamp(date_value).date(),
            }
        )
    pd.DataFrame(records).to_parquet(folder / "part-00000.parquet", index=False)


def test_incremental_firms_only_touches_requested_partition(tmp_path: Path) -> None:
    normalized = tmp_path / "normalized"
    published = tmp_path / "published"
    state = tmp_path / "state" / "incremental.json"
    _write_firms_partition(
        normalized,
        "2026-01-01",
        [
            {
                "event_id": "e1",
                "source": "VIIRS_NOAA20_NRT",
                "ingested_at": "2026-01-01 10:00:00",
                "source_file": "b",
            },
            {
                "event_id": "e1",
                "source": "VIIRS_NOAA20_SP",
                "ingested_at": "2026-01-01 08:00:00",
                "source_file": "a",
            },
            {
                "event_id": "e2",
                "source": "MODIS_NRT",
                "ingested_at": "2026-01-01 09:00:00",
                "source_file": "c",
            },
        ],
    )
    _write_firms_partition(
        normalized,
        "2026-01-02",
        [
            {
                "event_id": "e3",
                "source": "MODIS_NRT",
                "ingested_at": "2026-01-02 09:00:00",
                "source_file": "d",
            }
        ],
    )
    sentinel_dir = published / "firms" / "hotspot" / "date=2026-01-02"
    sentinel_dir.mkdir(parents=True)
    sentinel = sentinel_dir / "data_0.parquet"
    sentinel.write_bytes(b"partisi-lain")
    sentinel_hash = hashlib.sha256(sentinel.read_bytes()).hexdigest()

    result = incremental.run_incremental(
        datasets=("firms_hotspot",),
        dates=("2026-01-01",),
        normalized_root=normalized,
        published_root=published,
        state_file=state,
    )

    assert result["rebuilt_count"] == 1
    assert result["rebuilt"][0]["rows"] == 2
    assert hashlib.sha256(sentinel.read_bytes()).hexdigest() == sentinel_hash
    output = published / "firms" / "hotspot" / "date=2026-01-01" / "data_0.parquet"
    con = duckdb.connect()
    try:
        rows = con.execute(
            f"""
            select event_id, source from read_parquet('{output.as_posix()}')
            order by event_id
            """
        ).fetchall()
    finally:
        con.close()
    assert rows == [("e1", "VIIRS_NOAA20_SP"), ("e2", "MODIS_NRT")]
    saved = json.loads(state.read_text(encoding="utf-8"))
    assert "2026-01-01" in saved["datasets"]["firms_hotspot"]

    skipped = incremental.run_incremental(
        datasets=("firms_hotspot",),
        dates=("2026-01-01",),
        changed_only=True,
        normalized_root=normalized,
        published_root=published,
        state_file=state,
    )
    assert skipped["rebuilt_count"] == 0
    assert skipped["skipped_count"] == 1


def test_incremental_open_meteo_weather_dedup(tmp_path: Path) -> None:
    normalized = tmp_path / "normalized"
    published = tmp_path / "published"
    state = tmp_path / "state.json"
    _write_weather_partition(
        normalized,
        "2026-01-01",
        [
            {
                "ts_utc": "2026-01-01 00:00:00",
                "run_id": "old",
                "ingestion_timestamp": "2026-01-01 01:00:00",
            },
            {
                "ts_utc": "2026-01-01 00:00:00",
                "run_id": "new",
                "ingestion_timestamp": "2026-01-01 02:00:00",
            },
        ],
    )

    result = incremental.run_incremental(
        datasets=("open_meteo_weather",),
        dates=("2026-01-01",),
        normalized_root=normalized,
        published_root=published,
        state_file=state,
    )

    assert result["rebuilt_count"] == 1
    assert result["rebuilt"][0]["rows"] == 1
    output = published / "open_meteo" / "weather" / "date=2026-01-01" / "data_0.parquet"
    con = duckdb.connect()
    try:
        row = con.execute(
            f"select run_id from read_parquet('{output.as_posix()}')"
        ).fetchone()
    finally:
        con.close()
    assert row == ("new",)


def test_incremental_rejects_unknown_dataset() -> None:
    with pytest.raises(incremental.IncrementalError):
        incremental.run_incremental(datasets=("tidak_ada",))
