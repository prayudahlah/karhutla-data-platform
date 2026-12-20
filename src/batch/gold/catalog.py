"""Hasilkan ``catalog.json`` dan ``lineage.json`` untuk layer Gold.

Katalog dibangun dari kontrak di ``docs/data-contracts`` supaya owner,
klasifikasi, dan retensi hanya punya satu sumber kebenaran. Lineage memakai
peta sumber -> Silver -> Gold; detail model antara (``int_*``) sengaja tidak
dimasukkan agar alurnya tetap mudah dibaca.

Jalankan setelah ``dbt build --select tag:gold``::

    python -m batch.gold.catalog --run-id <run_id>

Berkas ditulis ke ``data/gold/_catalog`` secara default.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml

GOLD_TABLES: tuple[str, ...] = (
    "cell_daily",
    "province_daily",
    "burn_scar_monthly",
    "risk_prediction_daily",
)

# Empat tabel yang sudah punya model, kontrak, dan jalur publish.
IMPLEMENTED_TABLES: tuple[str, ...] = (
    "cell_daily",
    "province_daily",
    "burn_scar_monthly",
    "risk_prediction_daily",
)

# Sumber mentah -> dataset Silver yang diturunkan darinya.
RAW_TO_SILVER: dict[str, tuple[str, ...]] = {
    "firms": ("firms_hotspot", "hotspot_scar_label"),
    "open_meteo": ("open_meteo_weather", "open_meteo_air_quality"),
    "mcd64a1": ("mcd64a1_burn_scar", "mcd64a1_tiles"),
}

SILVER_TABLES: tuple[str, ...] = tuple(
    sorted({name for names in RAW_TO_SILVER.values() for name in names})
)

# Kontrak menyimpan source_models; model antara int_* tidak ikut lineage.
CATALOG_FIELDS: tuple[str, ...] = (
    "name",
    "owner",
    "layer",
    "status",
    "classification",
    "retention",
    "grain",
    "business_key",
    "location",
    "freshness",
    "refresh_schedule",
    "quality_rules",
    "consumers",
    "source_models",
    "schema",
)

DEFAULT_CONTRACT_DIR = Path("docs/data-contracts")
DEFAULT_OUTPUT_DIR = Path(
    os.environ.get("GOLD_CATALOG_ROOT", "data/gold/_catalog")
)
DEFAULT_EVENTS_PATH = Path("lineage/events.jsonl")
DEFAULT_RAW_DIR = Path("metadata/datasets")


def load_raw_datasets(path: Path | None = None) -> list[dict[str, Any]]:
    """Baca metadata dataset raw (Bronze) dari folder YAML."""
    raw_dir = (
        path
        if path is not None
        else Path(os.environ.get("RAW_METADATA_ROOT") or DEFAULT_RAW_DIR)
    )
    if not raw_dir.is_dir():
        return []
    datasets: list[dict[str, Any]] = []
    for raw_file in sorted(raw_dir.glob("*.yaml")):
        payload = _load_contract(raw_file)
        if payload.get("name"):
            datasets.append(payload)
    return datasets


def load_lineage_events(path: Path) -> list[dict[str, Any]]:
    """Baca event lineage JSONL bila tersedia (untuk lineage per-run)."""
    if not path.is_file():
        return []
    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            events.append(payload)
    return events

def _load_contract(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Kontrak bukan mapping YAML: {path}")
    return payload


def build_catalog(
    contract_dir: Path = DEFAULT_CONTRACT_DIR,
    run_id: str | None = None,
    raw_dir: Path | None = None,
) -> dict[str, Any]:
    """Bangun katalog 4 tabel Gold dan metadata dataset raw dari kontrak."""
    tables: list[dict[str, Any]] = []
    for name in IMPLEMENTED_TABLES:
        contract = _load_contract(contract_dir / f"{name}.yml")
        tables.append({field: contract[field] for field in CATALOG_FIELDS})
    raw_datasets = load_raw_datasets(raw_dir)
    return {
        "layer": "gold",
        "run_id": run_id,
        "table_count": len(tables),
        "tables": tables,
        "raw_dataset_count": len(raw_datasets),
        "raw_datasets": raw_datasets,
    }


def build_lineage(
    contract_dir: Path = DEFAULT_CONTRACT_DIR,
    run_id: str | None = None,
    events_path: Path | None = None,
) -> dict[str, Any]:
    """Bangun lineage Bronze -> Silver -> Gold + event run/job/consumer."""
    silver_to_gold: dict[str, list[str]] = {}
    for name in IMPLEMENTED_TABLES:
        contract = _load_contract(contract_dir / f"{name}.yml")
        sources = {
            source
            for source in contract.get("source_models", [])
            if source in SILVER_TABLES or source in GOLD_TABLES
        }
        silver_to_gold[name] = sorted(sources)

    nodes: list[dict[str, str]] = []
    for raw in RAW_TO_SILVER:
        nodes.append({"id": raw, "layer": "bronze", "type": "source"})
    for silver in SILVER_TABLES:
        nodes.append({"id": silver, "layer": "silver", "type": "dataset"})
    for gold in GOLD_TABLES:
        nodes.append({"id": gold, "layer": "gold", "type": "table"})

    edges: list[dict[str, str]] = []
    for raw, silver_datasets in RAW_TO_SILVER.items():
        for silver in silver_datasets:
            edges.append(
                {
                    "from": raw,
                    "to": silver,
                    "note": "normalisasi Silver",
                }
            )
    for gold, sources in silver_to_gold.items():
        for source in sources:
            edges.append(
                {
                    "from": source,
                    "to": gold,
                    "note": "dbt ref",
                }
            )

    payload: dict[str, Any] = {
        "layer": "gold",
        "run_id": run_id,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "edges": edges,
    }
    if events_path is not None:
        events = load_lineage_events(events_path)
        payload["event_count"] = len(events)
        payload["events"] = events
    return payload


def write_artifacts(
    output_dir: Path,
    catalog: dict[str, Any],
    lineage: dict[str, Any],
) -> list[Path]:
    """Tulis katalog dan lineage, kembalikan path yang dibuat."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for filename, payload in (
        ("catalog.json", catalog),
        ("lineage.json", lineage),
    ):
        path = output_dir / filename
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(path)
    return written


def _default_run_id() -> str | None:
    """Ikuti GOLD_RUN_ID, lalu invocation_id dbt supaya sama dengan publish."""
    explicit = os.environ.get("GOLD_RUN_ID")
    if explicit:
        return explicit
    path = Path("dbt/target/run_results.json")
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload.get("metadata", {}).get("invocation_id")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Hasilkan catalog.json dan lineage.json Gold"
    )
    parser.add_argument(
        "--contracts",
        default=str(DEFAULT_CONTRACT_DIR),
        help="folder kontrak YAML",
    )
    parser.add_argument(
        "--out",
        default=str(DEFAULT_OUTPUT_DIR),
        help="folder keluaran",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="penanda run, mis. tanggal build (default: GOLD_RUN_ID / invocation_id dbt)",
    )
    parser.add_argument(
        "--events",
        default=str(DEFAULT_EVENTS_PATH),
        help="path JSONL lineage events untuk lineage per-run (default: lineage/events.jsonl)",
    )
    parser.add_argument(
        "--raw",
        default=os.environ.get("RAW_METADATA_ROOT", str(DEFAULT_RAW_DIR)),
        help="folder metadata dataset raw (default: metadata/datasets)",
    )
    args = parser.parse_args(argv)

    run_id = args.run_id or _default_run_id()
    contract_dir = Path(args.contracts)
    output_dir = Path(args.out)
    catalog = build_catalog(contract_dir, run_id, raw_dir=Path(args.raw))
    events_path = Path(args.events)
    lineage = build_lineage(
        contract_dir, run_id, events_path=events_path if events_path.is_file() else None
    )
    written = write_artifacts(output_dir, catalog, lineage)
    print(
        json.dumps(
            {
                "tables": catalog["table_count"],
                "raw_datasets": catalog.get("raw_dataset_count", 0),
                "nodes": lineage["node_count"],
                "edges": lineage["edge_count"],
                "events": lineage.get("event_count", 0),
                "files": [str(path) for path in written],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
