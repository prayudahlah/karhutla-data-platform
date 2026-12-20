from __future__ import annotations

import json
from pathlib import Path

from batch.gold.catalog import (
    GOLD_TABLES,
    SILVER_TABLES,
    build_catalog,
    build_lineage,
    write_artifacts,
)

CONTRACT_DIR = Path(__file__).resolve().parents[2] / "docs" / "data-contracts"
RAW_DIR = Path(__file__).resolve().parents[2] / "metadata" / "datasets"


def test_catalog_contains_four_gold_tables() -> None:
    catalog = build_catalog(CONTRACT_DIR, run_id="test-run", raw_dir=RAW_DIR)

    assert catalog["run_id"] == "test-run"
    assert catalog["table_count"] == 4
    assert [table["name"] for table in catalog["tables"]] == list(GOLD_TABLES)


def test_catalog_contains_four_raw_datasets() -> None:
    catalog = build_catalog(CONTRACT_DIR, run_id="test-run", raw_dir=RAW_DIR)

    raw_datasets = catalog["raw_datasets"]
    assert catalog["raw_dataset_count"] == 4
    assert [dataset["name"] for dataset in raw_datasets] == [
        "firms_hotspot_raw",
        "mcd64a1_burned_area_raw",
        "openmeteo_air_quality_raw",
        "openmeteo_weather_raw",
    ]
    for dataset in raw_datasets:
        assert dataset["owner"]
        assert dataset["classification"] == "public"
        assert dataset["retention"]
        assert dataset["refresh_schedule"]
        assert dataset["location"]["storage"] == "Garage (S3-compatible)"
        assert dataset["schema"]
        assert dataset["lineage"]


def test_gold_contracts_publish_location_is_current() -> None:
    catalog = build_catalog(CONTRACT_DIR, run_id="test-run", raw_dir=RAW_DIR)

    for table in catalog["tables"]:
        publish = table["location"]["publish"]
        assert "s3://lakehouse/gold/iceberg" in publish["iceberg_warehouse"]
        assert "untested" not in publish["iceberg_warehouse"]
        assert publish["uploader"] == "python -m batch.gold.garage_sync iceberg"


def test_catalog_tables_have_owner_and_classification() -> None:
    catalog = build_catalog(CONTRACT_DIR)

    for table in catalog["tables"]:
        assert table["owner"].startswith("Kelompok 8")
        assert table["layer"] == "gold"
        assert table["classification"] == "public"
        assert table["retention"]
        assert table["refresh_schedule"]
        assert table["location"]["prefix"].startswith("gold/")
        assert table["schema"]


def test_prediction_table_is_implemented() -> None:
    catalog = build_catalog(CONTRACT_DIR)
    prediction = next(
        table for table in catalog["tables"] if table["name"] == "risk_prediction_daily"
    )

    assert prediction["status"] == "implemented"
    assert prediction["source_models"] == ["cell_daily"]
    assert prediction["business_key"] == ["date", "target_date", "cell_id"]


def test_lineage_edges_connect_known_nodes() -> None:
    lineage = build_lineage(CONTRACT_DIR)

    node_ids = [node["id"] for node in lineage["nodes"]]
    assert len(node_ids) == len(set(node_ids))
    node_set = set(node_ids)
    assert {"firms", "open_meteo", "mcd64a1"} <= node_set
    assert set(SILVER_TABLES) <= node_set
    assert set(GOLD_TABLES) <= node_set

    for edge in lineage["edges"]:
        assert edge["from"] in node_set
        assert edge["to"] in node_set

    pairs = {(edge["from"], edge["to"]) for edge in lineage["edges"]}
    assert ("firms", "firms_hotspot") in pairs
    assert ("cell_daily", "province_daily") in pairs
    assert ("mcd64a1_burn_scar", "burn_scar_monthly") in pairs
    assert ("cell_daily", "risk_prediction_daily") in pairs


def test_write_artifacts_creates_valid_json(tmp_path: Path) -> None:
    catalog = build_catalog(CONTRACT_DIR, run_id="2026-09")
    lineage = build_lineage(CONTRACT_DIR, run_id="2026-09")

    written = write_artifacts(tmp_path, catalog, lineage)

    assert [path.name for path in written] == ["catalog.json", "lineage.json"]
    catalog_payload = json.loads((tmp_path / "catalog.json").read_text(encoding="utf-8"))
    lineage_payload = json.loads((tmp_path / "lineage.json").read_text(encoding="utf-8"))
    assert catalog_payload["table_count"] == 4
    assert lineage_payload["run_id"] == "2026-09"
    assert lineage_payload["edge_count"] == len(lineage_payload["edges"])


def test_lineage_includes_run_events_when_provided(tmp_path: Path) -> None:
    events = tmp_path / "events.jsonl"
    payload = {
        "run_id": "run-1",
        "job": "bronze.open_meteo.ingest",
        "inputs": ["api"],
        "outputs": ["bronze"],
        "consumers": ["silver"],
    }
    events.write_text(json.dumps(payload) + "\n", encoding="utf-8")

    lineage = build_lineage(CONTRACT_DIR, run_id="run-1", events_path=events)

    assert lineage["event_count"] == 1
    assert lineage["events"][0]["run_id"] == "run-1"
    assert lineage["events"][0]["consumers"] == ["silver"]


def test_load_lineage_events_ignores_missing_and_invalid_lines(tmp_path: Path) -> None:
    from batch.gold.catalog import load_lineage_events

    missing = tmp_path / "missing.jsonl"
    assert load_lineage_events(missing) == []
    mixed = tmp_path / "mixed.jsonl"
    mixed.write_text('not-json\n{"run_id":"ok"}\n', encoding="utf-8")
    assert load_lineage_events(mixed) == [{"run_id": "ok"}]
