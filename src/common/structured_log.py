"""Structured JSON logging for services, flows, and stream workers."""

from __future__ import annotations

import contextvars
import json
import logging
import os
import sys
import uuid
from datetime import UTC, datetime
from typing import Any

_RUN_ID: contextvars.ContextVar[str] = contextvars.ContextVar("run_id", default="-")


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_run_id() -> str:
    return uuid.uuid4().hex


def set_run_id(value: str | None) -> str:
    run_id = value or new_run_id()
    _RUN_ID.set(run_id)
    return run_id


def get_run_id() -> str:
    return _RUN_ID.get()


def log_event(
    service: str,
    severity: str,
    message: str,
    *,
    run_id: str | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """Tulis satu log JSON terstruktur ke stdout."""
    payload: dict[str, Any] = {
        "timestamp": utc_now_iso(),
        "severity": severity.upper(),
        "service": service,
        "run_id": run_id or get_run_id(),
        "message": message,
    }
    payload.update(fields)
    print(json.dumps(payload, ensure_ascii=False, default=str), flush=True)
    return payload


class JsonFormatter(logging.Formatter):
    """Formatter logging standar Python menjadi JSON satu baris."""

    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z"),
            "severity": record.levelname,
            "service": os.environ.get("SERVICE_NAME", self.service),
            "run_id": getattr(record, "run_id", None) or get_run_id(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(service: str, level: str | int = "INFO") -> None:
    """Pasang formatter JSON pada root logger."""
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service))
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper()) if isinstance(level, str) else level)
