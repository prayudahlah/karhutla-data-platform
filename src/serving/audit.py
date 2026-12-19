"""Audit log JSONL untuk akses sensitif."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from threading import Lock
from typing import Any

from fastapi import FastAPI, Request

from serving.settings import Settings

LOGGER = logging.getLogger("serving.audit")
_LOCK = Lock()
AUDIT_PREFIXES = ("/admin", "/ops", "/predictions")


def _should_audit(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in AUDIT_PREFIXES)


def install_audit(app: FastAPI, settings: Settings) -> None:
    @app.middleware("http")
    async def _audit_middleware(request: Request, call_next):
        response = await call_next(request)
        if _should_audit(request.url.path):
            record: dict[str, Any] = {
                "ts": datetime.now(UTC).isoformat(),
                "user": request.headers.get("Remote-User", ""),
                "groups": request.headers.get("Remote-Groups", ""),
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "client": request.client.host if request.client else "",
                "run_id": str(
                    getattr(request.state, "run_id", "")
                    or response.headers.get("X-Run-ID", "")
                ),
            }
            try:
                settings.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
                with _LOCK:
                    with settings.audit_log_path.open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            except OSError as exc:
                LOGGER.warning("Gagal menulis audit log: %s", exc)
        return response
