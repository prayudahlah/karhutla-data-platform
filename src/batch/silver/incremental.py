"""Rebuild Silver secara incremental per partisi tanggal.

dbt dengan materialization ``external`` menulis ulang seluruh partisi setiap
build. Modul ini melengkapi jalur cepat untuk backfill kecil/revisi sumber:
hanya partisi ``date=YYYY-MM-DD`` yang berubah yang dihitung ulang dan diganti
secara atomik; partisi lain tidak disentuh.

Dataset yang didukung:
- ``firms_hotspot`` (prefix ``firms/hotspot``)
- ``open_meteo_weather`` (prefix ``open_meteo/weather``)
- ``open_meteo_air_quality`` (prefix ``open_meteo/air_quality``)

Aturan deduplikasi sama dengan model dbt:
- FIRMS: ``event_id``; prioritas standard/SP, lalu ``ingested_at`` terbaru,
  lalu ``source_file`` terbesar.
- Open-Meteo: ``province, city, ts_utc``; ``ingestion_timestamp`` terbaru lalu
  ``run_id`` terbesar.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

DEFAULT_NORMALIZED_ROOT = Path(
    os.environ.get("SILVER_NORMALIZED_ROOT", "data/silver/_normalized")
)
DEFAULT_PUBLISHED_ROOT = Path(
    os.environ.get("SILVER_PUBLISH_ROOT", "data/silver/published")
)
DEFAULT_STATE_FILE = Path(
    os.environ.get("SILVER_INCREMENTAL_STATE_FILE", "data/silver/_state/incremental.json")
)

FIRMS_SOURCE_PRIORITY_SQL = """
case
    when regexp_matches(upper(cast(source as varchar)), '_SP$') then 0
    when not regexp_matches(upper(cast(source as varchar)), '_NRT$') then 1
    else 2
end
"""

_FIRMS_COLUMNS = """
    cast(event_id as varchar) as event_id,
    cast(source as varchar) as source,
    cast(satellite as varchar) as satellite,
    cast(instrument as varchar) as instrument,
    cast(latitude as double) as latitude,
    cast(longitude as double) as longitude,
    cast(acq_ts_utc as timestamp) as acq_ts_utc,
    cast(acq_ts_local as timestamp) as acq_ts_local,
    cast(acq_date as date) as acq_date,
    cast(acq_time as varchar) as acq_time,
    cast(confidence as varchar) as confidence,
    cast(confidence_score as smallint) as confidence_score,
    cast(frp as double) as frp,
    cast(brightness as double) as brightness,
    cast(brightness_secondary as double) as brightness_secondary,
    cast(scan as double) as scan,
    cast(track as double) as track,
    cast(daynight as varchar) as daynight,
    cast(version as varchar) as version,
    cast(ingested_at as timestamp) as ingested_at,
    cast(in_bbox as boolean) as in_bbox,
    cast(source_file as varchar) as source_file,
    cast(acq_date as date) as date
"""

_WEATHER_COLUMNS = """
    cast(province as varchar) as province,
    cast(city as varchar) as city,
    cast(latitude as double) as latitude,
    cast(longitude as double) as longitude,
    cast(ts_utc as timestamp) as ts_utc,
    cast(ts_local as timestamp) as ts_local,
    cast(run_id as varchar) as run_id,
    cast(ingestion_timestamp as timestamp) as ingestion_timestamp,
    cast(units_json as varchar) as units_json,
    cast(temperature_2m as double) as temperature_2m,
    cast(relative_humidity_2m as double) as relative_humidity_2m,
    cast(precipitation as double) as precipitation,
    cast(wind_speed_10m as double) as wind_speed_10m,
    cast(wind_direction_10m as double) as wind_direction_10m,
    cast(soil_moisture_0_to_7cm as double) as soil_moisture_0_to_7cm,
    cast(vapour_pressure_deficit as double) as vapour_pressure_deficit,
    cast(et0_fao_evapotranspiration as double) as et0_fao_evapotranspiration,
    cast("date" as date) as date
"""

_AIR_QUALITY_COLUMNS = """
    cast(province as varchar) as province,
    cast(city as varchar) as city,
    cast(latitude as double) as latitude,
    cast(longitude as double) as longitude,
    cast(ts_utc as timestamp) as ts_utc,
    cast(ts_local as timestamp) as ts_local,
    cast(run_id as varchar) as run_id,
    cast(ingestion_timestamp as timestamp) as ingestion_timestamp,
    cast(units_json as varchar) as units_json,
    cast(pm2_5 as double) as pm2_5,
    cast(pm10 as double) as pm10,
    cast(carbon_monoxide as double) as carbon_monoxide,
    cast(nitrogen_dioxide as double) as nitrogen_dioxide,
    cast(sulphur_dioxide as double) as sulphur_dioxide,
    cast(ozone as double) as ozone,
    cast(aerosol_optical_depth as double) as aerosol_optical_depth,
    cast("date" as date) as date
"""


class IncrementalError(RuntimeError):
    """Kesalahan rebuild Silver incremental."""


@dataclass(frozen=True)
class DatasetSpec:
    name: str
    normalized_parts: tuple[str, ...]
    published_parts: tuple[str, ...]
    columns_sql: str
    dedup_sql: str


DATASETS: dict[str, DatasetSpec] = {
    "firms_hotspot": DatasetSpec(
        name="firms_hotspot",
        normalized_parts=("firms", "dataset=hotspot"),
        published_parts=("firms", "hotspot"),
        columns_sql=_FIRMS_COLUMNS,
        dedup_sql=f"""
            select *, row_number() over (
                partition by event_id
                order by
                    {FIRMS_SOURCE_PRIORITY_SQL.strip()} asc,
                    ingested_at desc nulls last,
                    source_file desc
            ) as _rn
            from staged
        """,
    ),
    "open_meteo_weather": DatasetSpec(
        name="open_meteo_weather",
        normalized_parts=("open_meteo", "dataset=weather"),
        published_parts=("open_meteo", "weather"),
        columns_sql=_WEATHER_COLUMNS,
        dedup_sql="""
            select *, row_number() over (
                partition by province, city, ts_utc
                order by ingestion_timestamp desc nulls last, run_id desc
            ) as _rn
            from staged
        """,
    ),
    "open_meteo_air_quality": DatasetSpec(
        name="open_meteo_air_quality",
        normalized_parts=("open_meteo", "dataset=air_quality"),
        published_parts=("open_meteo", "air_quality"),
        columns_sql=_AIR_QUALITY_COLUMNS,
        dedup_sql="""
            select *, row_number() over (
                partition by province, city, ts_utc
                order by ingestion_timestamp desc nulls last, run_id desc
            ) as _rn
            from staged
        """,
    ),
}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalized_files(normalized_root: Path, spec: DatasetSpec, date_value: str) -> list[Path]:
    folder = normalized_root.joinpath(*spec.normalized_parts, f"date={date_value}")
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.parquet"))


def _fingerprint(files: Sequence[Path]) -> str:
    digest = hashlib.sha256()
    for path in files:
        stat = path.stat()
        digest.update(path.name.encode("utf-8"))
        digest.update(str(stat.st_size).encode("utf-8"))
        digest.update(str(stat.st_mtime_ns).encode("utf-8"))
    return digest.hexdigest()


def _load_state(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"datasets": {}}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"datasets": {}}
    if not isinstance(payload, dict):
        return {"datasets": {}}
    payload.setdefault("datasets", {})
    return payload


def _write_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(state, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(path)


def _available_dates(normalized_root: Path, spec: DatasetSpec) -> list[str]:
    folder = normalized_root.joinpath(*spec.normalized_parts)
    if not folder.is_dir():
        return []
    dates = []
    for child in folder.glob("date=*"):
        if child.is_dir() and child.name.split("=", 1)[1]:
            dates.append(child.name.split("=", 1)[1])
    return sorted(dates)


def _output_files(published_root: Path, spec: DatasetSpec, date_value: str) -> list[Path]:
    folder = published_root.joinpath(*spec.published_parts, f"date={date_value}")
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.parquet"))


def rebuild_partition(
    *,
    spec: DatasetSpec,
    normalized_root: Path,
    published_root: Path,
    date_value: str,
) -> dict[str, Any]:
    """Hitung ulang satu partisi tanggal dan ganti output secara atomik."""
    source_files = _normalized_files(normalized_root, spec, date_value)
    if not source_files:
        raise IncrementalError(
            f"Partisi normalized {spec.name} untuk {date_value} tidak ditemukan "
            f"di {normalized_root}"
        )
    glob_path = normalized_root.joinpath(
        *spec.normalized_parts, f"date={date_value}", "part-*.parquet"
    )
    target_dir = published_root.joinpath(*spec.published_parts, f"date={date_value}")
    target_dir.mkdir(parents=True, exist_ok=True)
    target_file = target_dir / "data_0.parquet"
    temporary = target_dir / ".incremental-data_0.parquet.tmp"

    connection = duckdb.connect()
    try:
        connection.execute(
            f"""
            create or replace temp view staged as
            select {spec.columns_sql}
            from read_parquet(
                '{glob_path.as_posix()}',
                hive_partitioning = true,
                union_by_name = true
            )
            """
        )
        dedup_query = spec.dedup_sql
        connection.execute(
            f"""
            copy (
                select * exclude (_rn) from ({dedup_query}) where _rn = 1
            ) to '{temporary.as_posix()}'
            (format parquet, compression zstd)
            """
        )
        row_count = int(
            connection.execute(
                f"select count(*) from read_parquet('{temporary.as_posix()}')"
            ).fetchone()[0]
        )
    finally:
        connection.close()

    if temporary.stat().st_size == 0:
        raise IncrementalError(f"Output incremental kosong untuk {spec.name} {date_value}")
    temporary.replace(target_file)
    for stale in target_dir.glob("*.parquet"):
        if stale != target_file:
            stale.unlink()
    return {
        "dataset": spec.name,
        "date": date_value,
        "rows": row_count,
        "output": str(target_file),
        "output_sha256": _sha256_file(target_file),
        "source_fingerprint": _fingerprint(source_files),
        "source_files": [str(path) for path in source_files],
    }


def run_incremental(
    *,
    datasets: Sequence[str] = ("firms_hotspot", "open_meteo_weather", "open_meteo_air_quality"),
    dates: Sequence[str] | None = None,
    changed_only: bool = False,
    normalized_root: str | Path = DEFAULT_NORMALIZED_ROOT,
    published_root: str | Path = DEFAULT_PUBLISHED_ROOT,
    state_file: str | Path = DEFAULT_STATE_FILE,
    connection_factory: Any | None = None,  # pragma: no cover - hook kompatibilitas
) -> dict[str, Any]:
    normalized_root_path = Path(normalized_root)
    published_root_path = Path(published_root)
    state_path = Path(state_file)
    state = _load_state(state_path)
    started = time.perf_counter()
    rebuilt: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for name in datasets:
        if name not in DATASETS:
            raise IncrementalError(f"Dataset tidak dikenal: {name!r}")
        spec = DATASETS[name]
        dataset_state = state["datasets"].setdefault(name, {})
        available = _available_dates(normalized_root_path, spec)
        target_dates = sorted(set(dates)) if dates else available
        for date_value in target_dates:
            source_files = _normalized_files(normalized_root_path, spec, date_value)
            if not source_files:
                raise IncrementalError(
                    f"Partisi normalized {name} untuk {date_value} tidak ditemukan"
                )
            fingerprint = _fingerprint(source_files)
            existing_output = _output_files(published_root_path, spec, date_value)
            previous = dataset_state.get(date_value) or {}
            if (
                changed_only
                and existing_output
                and previous.get("source_fingerprint") == fingerprint
            ):
                skipped.append(
                    {
                        "dataset": name,
                        "date": date_value,
                        "reason": "tidak berubah",
                    }
                )
                continue
            result = rebuild_partition(
                spec=spec,
                normalized_root=normalized_root_path,
                published_root=published_root_path,
                date_value=date_value,
            )
            result["updated_at"] = datetime.now(UTC).isoformat()
            dataset_state[date_value] = {
                "source_fingerprint": result["source_fingerprint"],
                "output_sha256": result["output_sha256"],
                "rows": result["rows"],
                "updated_at": result["updated_at"],
            }
            rebuilt.append(result)
        # Simpan state per dataset agar rerun yang terputus tetap aman.
        _write_state(state_path, state)

    return {
        "datasets": list(datasets),
        "dates": list(dates) if dates else None,
        "changed_only": changed_only,
        "rebuilt": rebuilt,
        "skipped": skipped,
        "rebuilt_count": len(rebuilt),
        "skipped_count": len(skipped),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "state_file": str(state_path),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rebuild Silver incremental per partisi tanggal")
    parser.add_argument(
        "--dataset",
        action="append",
        choices=["all", *sorted(DATASETS)],
        help="dataset yang direbuild; boleh diulang (default: semua)",
    )
    parser.add_argument(
        "--dates",
        help="daftar tanggal YYYY-MM-DD dipisah koma; default semua partisi normalized",
    )
    parser.add_argument(
        "--changed-only",
        action="store_true",
        help="hanya rebuild partisi normalized yang fingerprint-nya berubah",
    )
    parser.add_argument("--normalized-root", default=str(DEFAULT_NORMALIZED_ROOT))
    parser.add_argument("--published-root", default=str(DEFAULT_PUBLISHED_ROOT))
    parser.add_argument("--state-file", default=str(DEFAULT_STATE_FILE))
    args = parser.parse_args(argv)

    selected = args.dataset or ["all"]
    if "all" in selected:
        datasets = tuple(DATASETS)
    else:
        datasets = tuple(dict.fromkeys(selected))
    dates = [item.strip() for item in (args.dates or "").split(",") if item.strip()] or None
    result = run_incremental(
        datasets=datasets,
        dates=dates,
        changed_only=args.changed_only,
        normalized_root=args.normalized_root,
        published_root=args.published_root,
        state_file=args.state_file,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
