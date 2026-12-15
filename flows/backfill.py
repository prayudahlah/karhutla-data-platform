"""Backfill Bronze untuk rentang tanggal: FIRMS dan Open-Meteo.

Menggantikan `task backfill` lama yang memanggil modul kosong
``src.batch.flows``. Setiap bulan dalam rentang dijalankan lewat flow backfill
yang sudah ada, sehingga perilakunya sama dengan perintah manual.

Contoh::

    python -m flows.backfill --start 2026-11-01 --end 2026-11-14
    python -m flows.backfill --start 2026-09-01 --end 2026-10-31 --skip-openmeteo
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import date, timedelta

from flows import firms_backfill, openmeteo_backfill


def months_between(start: date, end: date) -> list[str]:
    """Daftar bulan YYYY-MM yang tercakup rentang, inklusif."""
    if end < start:
        raise ValueError("Tanggal akhir lebih awal daripada tanggal mulai")
    first = start.replace(day=1)
    last = end.replace(day=1)
    months: list[str] = []
    cursor = first
    while cursor <= last:
        months.append(cursor.strftime("%Y-%m"))
        cursor = (cursor + timedelta(days=32)).replace(day=1)
    return months


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Tanggal tidak valid: {value!r}") from exc


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Backfill FIRMS dan Open-Meteo untuk rentang tanggal",
    )
    parser.add_argument("--start", type=parse_date, required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", type=parse_date, required=True, help="YYYY-MM-DD")
    parser.add_argument("--skip-firms", action="store_true")
    parser.add_argument("--skip-openmeteo", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--firms-source",
        action="append",
        help="Batasi sumber FIRMS; boleh diulang",
    )
    args = parser.parse_args(argv)

    try:
        months = months_between(args.start, args.end)
    except ValueError as exc:
        parser.error(str(exc))

    summary: dict[str, object] = {"months": months, "firms": [], "openmeteo": []}

    if not args.skip_firms:
        for month in months:
            command = ["--month", month]
            if args.overwrite:
                command.append("--overwrite")
            for source in args.firms_source or ():
                command.extend(["--source", source])
            code = firms_backfill.main(command)
            if code != 0:
                print(json.dumps({**summary, "failed": f"firms {month}"}, indent=2))
                return code
            summary["firms"].append(month)  # type: ignore[union-attr]

    if not args.skip_openmeteo:
        for month in months:
            command = ["--month", month]
            if args.overwrite:
                command.append("--overwrite")
            code = openmeteo_backfill.main(command)
            if code != 0:
                print(json.dumps({**summary, "failed": f"openmeteo {month}"}, indent=2))
                return code
            summary["openmeteo"].append(month)  # type: ignore[union-attr]

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
