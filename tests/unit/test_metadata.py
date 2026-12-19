from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_raw_dataset_metadata_has_consistent_required_fields() -> None:
    datasets = sorted((ROOT / "metadata" / "datasets").glob("*.yaml"))
    assert len(datasets) == 4
    for path in datasets:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(payload, dict), path.name
        for field in (
            "name",
            "owner",
            "layer",
            "status",
            "location",
            "format",
            "grain",
            "schema",
            "freshness",
            "refresh_schedule",
            "retention",
            "classification",
            "quality_rules",
            "consumers",
            "lineage",
            "owner_contact",
        ):
            assert payload.get(field), f"{path.name}: field {field} kosong"
        assert payload["owner"].startswith("Kelompok 8")
        assert payload["layer"] == "bronze"
        assert payload["status"] == "implemented"
        assert payload["classification"] == "public"
        assert payload["location"]["prefix"].startswith("bronze/")


def test_gold_contracts_have_refresh_schedule() -> None:
    contracts = (
        "cell_daily.yml",
        "province_daily.yml",
        "burn_scar_monthly.yml",
        "risk_prediction_daily.yml",
    )
    for name in contracts:
        payload = yaml.safe_load(
            (ROOT / "docs" / "data-contracts" / name).read_text(encoding="utf-8")
        )
        assert payload.get("refresh_schedule"), name
        assert payload.get("owner", "").startswith("Kelompok 8"), name
