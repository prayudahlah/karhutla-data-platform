"""Pastikan angka kunci di dokumen cocok dengan evidence/numbers.json.

Dokumen adalah sumber misinformasi utama kalau angkanya tidak dijaga. Skrip ini
dijalankan di CI; kalau data berubah, perbarui ``evidence/numbers.json`` dan
dokumen yang disebut di sini dalam satu PR.

Jalankan: python scripts/check_docs_numbers.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUMBERS = ROOT / "evidence" / "numbers.json"


def _id(value: int | float) -> str:
    """Format angka gaya Indonesia: 317160 -> 317.160, 7923.89 -> 7.923,89."""
    if isinstance(value, int):
        return f"{value:,}".replace(",", ".")
    return f"{value:,.2f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _load() -> dict:
    return json.loads(NUMBERS.read_text(encoding="utf-8"))


def _checks(numbers: dict) -> list[tuple[str, str]]:
    gold = numbers["gold"]
    labels = numbers["labels"]
    silver = numbers["silver"]
    scar_px = _id(silver["burn_scar_pixels"])
    scar_km2 = _id(silver["burn_scar_area_km2"])
    return [
        ("README.md", _id(gold["cell_daily"])),
        ("README.md", _id(gold["province_daily"])),
        ("README.md", _id(gold["burn_scar_monthly"])),
        ("README.md", _id(silver["firms_rows"])),
        ("README.md", scar_px),
        ("README.md", scar_km2),
        ("docs/architecture.md", _id(gold["cell_daily"])),
        ("docs/architecture.md", _id(gold["province_daily"])),
        ("docs/architecture.md", _id(gold["burn_scar_monthly"])),
        ("docs/architecture.md", _id(gold["risk_prediction_daily"])),
        ("docs/architecture.md", scar_px),
        ("docs/architecture.md", scar_km2),
        ("docs/roadmap-gold.md", _id(silver["firms_rows"])),
        ("docs/roadmap-gold.md", scar_px),
        ("docs/roadmap-gold.md", scar_km2),
        ("docs/roadmap-gold.md", _id(labels["positive_2026_09"])),
        ("docs/roadmap-gold.md", _id(labels["positive_2026_10"])),
        ("evidence/README.md", _id(gold["cell_daily"])),
        ("evidence/README.md", _id(gold["risk_prediction_daily"])),
        ("evidence/README.md", _id(silver["firms_rows"])),
        ("evidence/README.md", f"{numbers['tests']['unit_functions']} unit test"),
        ("evidence/README.md", f"{numbers['tests']['unit_files']} berkas"),
    ]


FORBIDDEN = (
    "500+ unit",
    "36.916 piksel",
    "1.067.504 baris, 0 quarantine",
    "503 sampai ML",
)


def main() -> int:
    numbers = _load()
    problems: list[str] = []

    for relative, expected in _checks(numbers):
        path = ROOT / relative
        if not path.is_file():
            problems.append(f"{relative}: berkas tidak ditemukan")
            continue
        if expected not in _normalise(path.read_text(encoding="utf-8")):
            problems.append(f"{relative}: tidak memuat angka {expected!r}")

    documents = (
        "README.md",
        "docs/architecture.md",
        "docs/roadmap-gold.md",
        "evidence/README.md",
    )
    for relative in documents:
        text = _normalise((ROOT / relative).read_text(encoding="utf-8"))
        for stale in FORBIDDEN:
            if stale in text:
                problems.append(f"{relative}: masih memuat klaim lama {stale!r}")

    if problems:
        print("Angka dokumen tidak konsisten:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    print(
        f"ok: {len(_checks(numbers))} angka cocok, 0 klaim lama "
        f"(snapshot {numbers['as_of']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
