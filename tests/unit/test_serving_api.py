from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from serving.main import create_app
from serving.settings import Settings


@pytest.fixture()
def gold_root(tmp_path: Path) -> Path:
    con = duckdb.connect()

    con.execute(
        """
        create table province_daily as
        select * from (values
            ('Aceh', date '2026-09-01', 10, 2, 1, 0, 3, 2,
             12.5, 1.25, 8.0, timestamp '2026-09-02 01:00:00',
             5, 1.073, 32.0, 80.0, 2.0, 3.0, 1.0, 24, true, 10.0, 20.0),
            ('Aceh', date '2026-09-02', 4, 1, 1, 0, 0, 1,
             6.0, 1.5, 4.0, timestamp '2026-09-02 01:00:00',
             7, 1.5022, 31.0, 78.0, 0.0, 2.0, 0.8, 24, true, 12.0, 25.0),
            ('Bali', date '2026-09-01', 2, 0, 1, 0, 0, 1,
             3.0, 1.5, 3.0, timestamp '2026-09-02 02:00:00',
             1, 0.2146, 30.0, 82.0, 0.0, 4.0, 0.9, 22, true, 8.0, 15.0)
        ) as t(
            province, date, hotspot_count, hotspot_kuat, hotspot_sedang,
            hotspot_lemah, hotspot_kandidat, active_cells,
            frp_sum, frp_mean, frp_max, freshness_at,
            scar_pixels_cum, scar_area_km2_cum,
            temp_max, rh_min, precip_sum, wind_speed_max, vpd_max,
            weather_hours, weather_complete, pm25_mean, pm25_max
        )
        """
    )
    con.execute(
        """
        create table burn_scar_monthly as
        select * from (values
            ('2026-09', 'Aceh', 7, 1.5022, 1, 3.2, 0.8,
             date '2026-09-01', date '2026-09-02'),
            ('2026-09', 'Bali', 1, 0.2146, 1, 3.0, 0.5,
             date '2026-09-01', date '2026-09-01')
        ) as t(
            burn_month, province, scar_pixels, scar_area_km2, tile_count,
            qa_mean, uncertainty_mean, first_burn_date, last_burn_date
        )
        """
    )
    con.execute(
        """
        create table cell_daily as
        select * from (values
            ('0044_0033', date '2026-09-01', 3.125, 103.375, 'Aceh',
             6, 1, 1, 0, 0, 12.5, 1.073, true),
            ('0044_0034', date '2026-09-01', 3.375, 103.625, 'Aceh',
             4, 1, 0, 0, 0, 6.0, 0.0, true)
        ) as t(
            cell_id, date, cell_lat, cell_lon, province,
            hotspot_count, hotspot_kuat, hotspot_sedang, hotspot_lemah,
            hotspot_kandidat, frp_sum, scar_area_km2_cum, weather_complete
        )
        """
    )

    con.execute(
        """
        create table risk_prediction_daily as
        select * from (values
            (date '2026-09-01', date '2026-09-01', 0,
             '0044_0033', '0044_0033|2026-09-01', 'Aceh', 3.125, 103.375, 0.91, 'tinggi',
             'model-1', timestamp '2026-09-01 00:00:00', 'success'),
            (date '2026-09-01', date '2026-09-01', 0,
             '0044_0034', '0044_0034|2026-09-01', 'Aceh', 3.375, 103.625, 0.12, 'rendah',
             'model-1', timestamp '2026-09-01 00:00:00', 'success'),
            (date '2026-09-01', date '2026-09-03', 2,
             '0044_0035', '0044_0035|2026-09-01', 'Aceh', 3.625, 103.875, 0.70, 'sedang',
             'model-3d', timestamp '2026-09-01 00:00:00', 'success')
        ) as t(
            date, target_date, horizon_days, cell_id, input_record_id, province,
            cell_lat, cell_lon, risk_score, risk_tier,
            model_version, predicted_at, status
        )
        """
    )

    for table in (
        "province_daily",
        "burn_scar_monthly",
        "cell_daily",
        "risk_prediction_daily",
    ):
        if table == "province_daily":
            for day in ("2026-09-01", "2026-09-02"):
                folder = tmp_path / table / f"date={day}"
                folder.mkdir(parents=True)
                con.execute(
                    f"copy (select * from province_daily where date = date '{day}') "
                    f"to '{(folder / 'part.parquet').as_posix()}' (format parquet)"
                )
            continue
        folder = tmp_path / table / (
            "burn_month=2026-09" if table == "burn_scar_monthly" else "date=2026-09-01"
        )
        folder.mkdir(parents=True)
        con.execute(
            f"copy {table} to '{(folder / 'part.parquet').as_posix()}' "
            "(format parquet)"
        )
    con.close()
    return tmp_path


@pytest.fixture()
def client(gold_root: Path) -> TestClient:
    # Auth diuji terpisah di test_serving_auth.py; fixture ini fokus ke data.
    return TestClient(
        create_app(
            Settings(
                gold_root=gold_root,
                iceberg_root=gold_root / "iceberg",
                auth_required=False,
            )
        )
    )


def test_health_reports_rows(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["row_counts"] == {
        "province_daily": 3,
        "burn_scar_monthly": 2,
        "cell_daily": 2,
    }
    assert payload["province_count"] == 2
    assert payload["predictions"]["status"] == "ok"
    assert payload["predictions"]["latest_date"] == "2026-09-01"
    # Fixture memakai tanggal lama, jadi prediksi harus ditandai stale.
    assert payload["predictions"]["stale"] is True


def test_meta_provinces(client: TestClient) -> None:
    response = client.get("/meta/provinces")

    assert response.status_code == 200
    assert response.json()["provinces"] == ["Aceh", "Bali"]


def test_meta_latest_returns_latest_date(client: TestClient) -> None:
    response = client.get("/meta/latest")

    assert response.status_code == 200
    payload = response.json()
    assert payload["latest_date"] == "2026-09-02"
    assert "latest_ingest" in payload


def test_readyz_reports_ready_when_gold_available(client: TestClient) -> None:
    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_returns_503_when_gold_missing(tmp_path: Path) -> None:
    app = create_app(Settings(gold_root=tmp_path / "tidak-ada"))

    with TestClient(app) as client:
        response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["detail"] == "Gold belum siap"


def test_store_serializes_concurrent_queries(gold_root: Path) -> None:
    """Dashboard memanggil beberapa endpoint sekaligus lewat threadpool."""
    from serving.db import GoldStore

    store = GoldStore(gold_root)
    try:

        def count_rows(_: int) -> int:
            row = store.query_one("select count(*) as n from province_daily")
            return int(row["n"]) if row else 0

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(count_rows, range(8)))

        assert results == [3] * 8
    finally:
        store.close()


def test_hotspots_daily_filters_province(client: TestClient) -> None:
    response = client.get("/hotspots/daily", params={"province": "Aceh"})

    assert response.status_code == 200
    rows = response.json()["rows"]
    assert len(rows) == 2
    assert {row["province"] for row in rows} == {"Aceh"}


def test_hotspots_summary(client: TestClient) -> None:
    response = client.get("/hotspots/summary")

    assert response.status_code == 200
    rows = {row["province"]: row for row in response.json()["rows"]}
    assert rows["Aceh"]["hotspot_count"] == 14
    assert rows["Aceh"]["hotspot_kuat"] == 3
    assert rows["Bali"]["hotspot_count"] == 2


def test_hotspots_daily_total(client: TestClient) -> None:
    response = client.get("/hotspots/daily/total")

    assert response.status_code == 200
    rows = {row["date"]: row for row in response.json()["rows"]}
    assert rows["2026-09-01"]["hotspot_count"] == 12
    assert rows["2026-09-01"]["frp_sum"] == 15.5
    assert rows["2026-09-02"]["hotspot_count"] == 4


def test_frp_daily(client: TestClient) -> None:
    response = client.get("/frp/daily", params={"province": "Aceh"})

    assert response.status_code == 200
    assert len(response.json()["rows"]) == 2


def test_burn_scar_monthly(client: TestClient) -> None:
    response = client.get("/burn-scar/monthly", params={"month": "2026-09"})

    assert response.status_code == 200
    rows = response.json()["rows"]
    assert len(rows) == 2
    assert rows[0]["scar_pixels"] == 7


def test_burn_scar_cumulative(client: TestClient) -> None:
    response = client.get("/burn-scar/cumulative", params={"province": "Aceh"})

    assert response.status_code == 200
    assert response.json()["rows"][-1]["scar_pixels_cum"] == 7


def test_weather_and_air_quality(client: TestClient) -> None:
    weather = client.get("/weather/daily", params={"province": "Aceh"})
    air = client.get("/air-quality/daily", params={"province": "Aceh"})

    assert weather.status_code == 200
    assert air.status_code == 200
    assert weather.json()["rows"][0]["weather_complete"] is True
    assert air.json()["rows"][0]["pm25_mean"] == 10.0


def test_weather_summary_aggregates_per_province(client: TestClient) -> None:
    response = client.get(
        "/weather/summary",
        params={"province": "Aceh", "start": "2026-09-01", "end": "2026-09-02"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    row = payload["rows"][0]
    assert row["province"] == "Aceh"
    assert row["temp_max_mean"] == 31.5
    assert row["temp_max_max"] == 32.0
    assert row["rh_min_mean"] == 79.0
    assert row["precip_mean"] == 1.0
    assert row["precip_sum"] == 2.0
    assert row["wind_speed_max"] == 3.0
    assert row["vpd_max"] == 1.0
    assert row["days"] == 2
    assert row["weather_complete_days"] == 2


def test_air_quality_summary_aggregates_per_province(client: TestClient) -> None:
    response = client.get(
        "/air-quality/summary",
        params={"province": "Aceh", "start": "2026-09-01", "end": "2026-09-02"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    row = payload["rows"][0]
    assert row["province"] == "Aceh"
    assert row["pm25_mean"] == 11.0
    assert row["pm25_max"] == 25.0
    assert row["days"] == 2
    assert len(client.get("/weather/summary").json()["rows"]) == 2
    assert len(client.get("/air-quality/summary").json()["rows"]) == 2


def test_summary_endpoints_invalid_date_return_400(client: TestClient) -> None:
    for path in ("/weather/summary", "/air-quality/summary"):
        response = client.get(path, params={"start": "2026-13-01"})

        assert response.status_code == 400
        assert response.json()["detail"] == "Parameter tidak valid"


def test_cells_hotspots_for_date(client: TestClient) -> None:
    response = client.get("/cells/hotspots", params={"date": "2026-09-01"})

    assert response.status_code == 200
    rows = response.json()["rows"]
    assert len(rows) == 2
    assert rows[0]["hotspot_count"] == 6


def test_cells_hotspots_for_range(client: TestClient) -> None:
    response = client.get(
        "/cells/hotspots",
        params={"start": "2026-09-01", "end": "2026-09-02"},
    )

    assert response.status_code == 200
    rows = response.json()["rows"]
    assert len(rows) == 2
    assert rows[0]["hotspot_count"] == 6


def test_cells_hotspots_requires_date_or_range(client: TestClient) -> None:
    response = client.get("/cells/hotspots")

    assert response.status_code == 400


def test_predictions_daily_returns_rows(client: TestClient) -> None:
    response = client.get("/predictions/daily", params={"date": "2026-09-01"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 2
    assert payload["total"] == 2
    assert payload["tier_counts"] == {"rendah": 1, "tinggi": 1}
    assert payload["horizon_days"] == 0
    assert payload["model_version"] == "model-1"
    assert payload["rows"][0]["risk_tier"] == "tinggi"
    assert payload["rows"][0]["risk_score"] == 0.91


def test_predictions_daily_filters_province_and_limit(client: TestClient) -> None:
    response = client.get(
        "/predictions/daily",
        params={"date": "2026-09-01", "province": "Aceh", "limit": 1},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["total"] == 2
    assert payload["tier_counts"] == {"rendah": 1, "tinggi": 1}
    assert payload["rows"][0]["cell_id"] == "0044_0033"


def test_predictions_daily_empty_for_unknown_date(client: TestClient) -> None:
    response = client.get("/predictions/daily", params={"date": "2026-09-02"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 0
    assert payload["total"] == 0
    assert payload["tier_counts"] == {}
    assert payload["rows"] == []


def test_predictions_daily_defaults_to_latest_date(client: TestClient) -> None:
    response = client.get("/predictions/daily")

    assert response.status_code == 200
    payload = response.json()
    assert payload["date"] == "2026-09-01"
    assert payload["count"] == 2


def test_predictions_daily_filters_horizon(client: TestClient) -> None:
    response = client.get(
        "/predictions/daily",
        params={"date": "2026-09-01", "horizon_days": 2},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["horizon_days"] == 2
    assert payload["count"] == 1
    assert payload["total"] == 1
    assert payload["tier_counts"] == {"sedang": 1}
    assert payload["rows"][0]["model_version"] == "model-3d"


def test_invalid_date_returns_400(client: TestClient) -> None:
    response = client.get("/hotspots/daily", params={"start": "2026-13-01"})

    assert response.status_code == 400
    assert response.json()["detail"] == "Parameter tidak valid"


@pytest.mark.parametrize("horizon", [1, 3, -1])
def test_predictions_reject_unsupported_horizon(client: TestClient, horizon: int) -> None:
    response = client.get(
        "/predictions/daily",
        params={"date": "2026-09-01", "horizon_days": horizon},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Parameter tidak valid"


def test_hotspots_support_offset(client: TestClient) -> None:
    first = client.get("/hotspots/daily", params={"limit": 1}).json()
    second = client.get("/hotspots/daily", params={"limit": 1, "offset": 1}).json()
    beyond = client.get("/hotspots/daily", params={"limit": 50, "offset": 100}).json()

    assert first["count"] == 1
    assert second["count"] == 1
    assert first["rows"][0] != second["rows"][0]
    assert beyond["count"] == 0


def test_predictions_support_offset(client: TestClient) -> None:
    first = client.get("/predictions/daily", params={"limit": 1}).json()
    second = client.get(
        "/predictions/daily", params={"limit": 1, "offset": 1}
    ).json()

    assert first["count"] == 1
    assert second["count"] == 1
    assert first["rows"][0]["cell_id"] != second["rows"][0]["cell_id"]


def test_predictions_limit_is_capped(client: TestClient) -> None:
    response = client.get("/predictions/daily", params={"limit": 1001})

    assert response.status_code == 400


def test_invalid_limit_returns_400(client: TestClient) -> None:
    response = client.get("/hotspots/daily", params={"limit": 0})

    assert response.status_code == 400


def test_missing_gold_returns_503(tmp_path: Path) -> None:
    app = create_app(Settings(gold_root=tmp_path / "tidak-ada"))
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert "belum ada" in response.json()["detail"]


def test_livez_does_not_need_gold(tmp_path: Path) -> None:
    app = create_app(Settings(gold_root=tmp_path / "tidak-ada"))
    with TestClient(app) as client:
        response = client.get("/livez")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_partition_columns_are_read_from_folder_names(tmp_path: Path) -> None:
    """dbt menghapus kolom partisi dari berkas; nilainya ada di nama folder."""
    from serving.db import GoldStore

    layout = {
        "province_daily": ("date=2026-09-01", "select 'Aceh' as province, 1 as hotspot_count"),
        "cell_daily": ("date=2026-09-01", "select 'Aceh' as province"),
        "burn_scar_monthly": (
            "burn_month=2026-09",
            "select 'Aceh' as province, 1 as scar_pixels",
        ),
        "risk_prediction_daily": (
            "date=2026-09-01",
            "select 'Aceh' as province, 0.9 as risk_score",
        ),
    }
    con = duckdb.connect()
    for table, (partition, select_sql) in layout.items():
        folder = tmp_path / table / partition
        folder.mkdir(parents=True)
        con.execute(
            f"copy ({select_sql}) to '{(folder / 'part.parquet').as_posix()}' "
            "(format parquet)"
        )
    con.close()

    store = GoldStore(tmp_path)
    date_rows = store.query("select distinct date from province_daily")
    month_rows = store.query("select distinct burn_month from burn_scar_monthly")

    assert [row["date"] for row in date_rows] == [date(2026, 9, 1)]
    assert [row["burn_month"] for row in month_rows] == ["2026-09"]


def test_health_reports_iceberg_state(
    gold_root: Path,
    tmp_path: Path,
) -> None:
    iceberg_root = tmp_path / "ice"
    iceberg_root.mkdir()
    published_at = datetime.now(UTC).isoformat()
    (iceberg_root / "current.json").write_text(
        json.dumps(
            {
                "published_at": published_at,
                "snapshots": {
                    "cell_daily": 1,
                    "province_daily": 2,
                    "burn_scar_monthly": 3,
                },
            }
        ),
        encoding="utf-8",
    )
    client = TestClient(
        create_app(
            Settings(gold_root=gold_root, iceberg_root=iceberg_root)
        )
    )

    payload = client.get("/health").json()

    assert payload["iceberg"]["status"] == "ok"
    assert payload["iceberg"]["stale"] is False
    assert payload["iceberg"]["snapshots"]["cell_daily"] == 1


def test_health_marks_stale_iceberg(
    gold_root: Path,
    tmp_path: Path,
) -> None:
    iceberg_root = tmp_path / "ice"
    iceberg_root.mkdir()
    (iceberg_root / "current.json").write_text(
        json.dumps(
            {
                "published_at": "2020-01-01T00:00:00+00:00",
                "snapshots": {},
            }
        ),
        encoding="utf-8",
    )
    client = TestClient(
        create_app(
            Settings(gold_root=gold_root, iceberg_root=iceberg_root)
        )
    )

    payload = client.get("/health").json()

    assert payload["iceberg"]["stale"] is True


def test_health_marks_missing_iceberg(gold_root: Path) -> None:
    client = TestClient(
        create_app(
            Settings(gold_root=gold_root, iceberg_root=gold_root / "missing")
        )
    )

    payload = client.get("/health").json()

    assert payload["iceberg"]["status"] == "missing"
    assert payload["iceberg"]["stale"] is True


def test_hotspot_api_matches_sql_for_two_ranges(gold_root: Path) -> None:
    client = TestClient(create_app(Settings(gold_root=gold_root, auth_required=False)))
    connection = duckdb.connect()
    try:
        for start, end in (
            ("2026-09-01", "2026-09-01"),
            ("2026-09-01", "2026-09-02"),
        ):
            expected_count, expected_sum = connection.execute(
                f"""
                select count(*), coalesce(sum(hotspot_count), 0)
                from read_parquet(
                    '{(gold_root / 'province_daily' / '*/*.parquet').as_posix()}',
                    hive_partitioning=true
                )
                where date between date '{start}' and date '{end}'
                """,
            ).fetchone()
            payload = client.get(
                "/hotspots/daily",
                params={"start": start, "end": end, "limit": 1000},
            ).json()
            assert payload["count"] == expected_count
            assert sum(row["hotspot_count"] for row in payload["rows"]) == expected_sum
    finally:
        connection.close()


def test_predictions_api_matches_sql_for_both_horizons(gold_root: Path) -> None:
    client = TestClient(create_app(Settings(gold_root=gold_root, auth_required=False)))
    connection = duckdb.connect()
    try:
        for horizon in (0, 2):
            expected = connection.execute(
                f"""
                select count(*)
                from read_parquet(
                    '{(gold_root / 'risk_prediction_daily' / '*/*.parquet').as_posix()}',
                    hive_partitioning=true
                )
                where date = date '2026-09-01' and horizon_days = ?
                """,
                [horizon],
            ).fetchone()[0]
            payload = client.get(
                "/predictions/daily",
                params={
                    "date": "2026-09-01",
                    "horizon_days": horizon,
                    "limit": 1000,
                },
            ).json()
            assert payload["count"] == expected
            assert payload["total"] == expected
    finally:
        connection.close()
