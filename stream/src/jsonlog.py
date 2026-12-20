"""Structured JSON log helper untuk service stream (tanpa dependensi ekstra)."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from uuid import uuid4

RUN_ID = os.environ.get("RUN_ID") or uuid4().hex[:12]


def log_event(
    service: str,
    severity: str,
    message: str,
    *,
    run_id: str | None = None,
    **fields,
) -> None:
    payload = {
        "timestamp": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "severity": severity.upper(),
        "service": service,
        "run_id": run_id or RUN_ID,
        "message": message,
        **fields,
    }
    print(json.dumps(payload, ensure_ascii=False, default=str), flush=True)
