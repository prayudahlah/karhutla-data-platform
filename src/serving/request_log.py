"""Request logging JSON terstruktur dengan run/request id untuk API."""

from __future__ import annotations

import re
import time
import uuid

from fastapi import FastAPI, Request

from common.structured_log import log_event

_SECRET_RE = re.compile(
    r"(?i)(password|passwd|token|api[_-]?key|secret)\s*[=:]\s*([^\s,;]+)"
)


def _redact_error(value: object) -> str:
    """Jangan bocorkan password/token DSN di log error API."""
    return _SECRET_RE.sub(r"\1=<redacted>", str(value))


def install_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def _request_logging(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        run_id = request.headers.get("X-Run-ID") or uuid.uuid4().hex[:12]
        request.state.run_id = run_id
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            log_event(
                "serving-api",
                "ERROR",
                "http_request_error",
                run_id=run_id,
                method=request.method,
                path=request.url.path,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                error=_redact_error(exc),
            )
            raise
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Run-ID"] = run_id
        severity = "ERROR" if response.status_code >= 500 else "INFO"
        log_event(
            "serving-api",
            severity,
            "http_request",
            run_id=run_id,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=elapsed_ms,
        )
        return response
