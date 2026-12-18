"""Lineage event log per run (JSON Lines).

Setiap job menulis satu baris event yang menghubungkan dataset input,
run id, output, dan consumer. Berkas default ``lineage/events.jsonl`` dapat
diarahkan lewat environment ``LINEAGE_LOG_PATH``.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path("lineage/events.jsonl")


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def record_lineage_event(
    *,
    run_id: str,
    job: str,
    inputs: list[str],
    outputs: list[str],
    status: str = "success",
    started_at: str | None = None,
    finished_at: str | None = None,
    consumers: list[str] | None = None,
    details: dict[str, Any] | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """Tambahkan satu event lineage ke log dan kembalikan payload-nya."""
    timestamp = _now_iso()
    payload: dict[str, Any] = {
        "run_id": run_id,
        "job": job,
        "inputs": list(inputs),
        "outputs": list(outputs),
        "consumers": list(consumers or []),
        "status": status,
        "started_at": started_at or timestamp,
        "finished_at": finished_at or timestamp,
    }
    if details:
        payload["details"] = details
    target = Path(path or os.environ.get("LINEAGE_LOG_PATH") or DEFAULT_PATH)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except OSError:
        # Lineage tidak boleh menjatuhkan job produksi; pemanggil tetap
        # menerima payload untuk dicatat di log aplikasi.
        pass
    return payload


def read_lineage_events(path: Path | None = None) -> list[dict[str, Any]]:
    """Baca seluruh event lineage dari JSON Lines."""
    target = Path(path or os.environ.get("LINEAGE_LOG_PATH") or DEFAULT_PATH)
    if not target.is_file():
        return []
    events: list[dict[str, Any]] = []
    for line in target.read_text(encoding="utf-8").splitlines():
        if line.strip():
            events.append(json.loads(line))
    return events


def lineage_for_run(run_id: str, path: Path | None = None) -> list[dict[str, Any]]:
    """Filter event lineage untuk satu run id."""
    return [event for event in read_lineage_events(path) if event.get("run_id") == run_id]
