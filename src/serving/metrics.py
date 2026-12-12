"""Metrik Prometheus sederhana untuk API serving Gold.

Implementasi ini tidak membutuhkan paket eksternal supaya image API lama tetap
bisa dipakai saat build registry sedang bermasalah. Format keluarannya mengikuti
text exposition Prometheus.
"""

from __future__ import annotations

import time
from collections import defaultdict
from threading import Lock

from fastapi import FastAPI, Request
from starlette.responses import Response

_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
_LOCK = Lock()
_COUNTS: dict[tuple[str, str, str], int] = defaultdict(int)
_LATENCY: dict[tuple[str, str], list[float]] = defaultdict(list)


def _path_label(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None) or request.url.path
    if path.startswith("/static/"):
        return "/static"
    return str(path)


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _labels(**values: str) -> str:
    return ",".join(f'{key}="{_escape(value)}"' for key, value in values.items())


def _render() -> str:
    lines = [
        "# HELP api_requests_total Jumlah request HTTP API",
        "# TYPE api_requests_total counter",
    ]
    with _LOCK:
        counts = dict(_COUNTS)
        latency = {key: list(values) for key, values in _LATENCY.items()}

    for (method, path, status), count in sorted(counts.items()):
        lines.append(
            f"api_requests_total{{{_labels(method=method, path=path, status=status)}}} {count}"
        )

    lines.extend(
        [
            "# HELP api_request_duration_seconds Durasi request HTTP API",
            "# TYPE api_request_duration_seconds histogram",
        ]
    )
    for (method, path), values in sorted(latency.items()):
        cumulative = 0
        for bucket in _BUCKETS:
            cumulative += sum(1 for value in values if value <= bucket)
            labels = _labels(method=method, path=path, le=str(bucket))
            lines.append(f"api_request_duration_seconds_bucket{{{labels}}} {cumulative}")
        labels = _labels(method=method, path=path, le="+Inf")
        lines.append(f"api_request_duration_seconds_bucket{{{labels}}} {len(values)}")
        labels = _labels(method=method, path=path)
        lines.append(f"api_request_duration_seconds_sum{{{labels}}} {sum(values):.9f}")
        lines.append(f"api_request_duration_seconds_count{{{labels}}} {len(values)}")
    return "\n".join(lines) + "\n"


def install_metrics(app: FastAPI) -> None:
    """Pasang middleware pencatat dan endpoint /metrics."""

    @app.middleware("http")
    async def _metrics_middleware(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        started = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - started
        path = _path_label(request)
        with _LOCK:
            _COUNTS[(request.method, path, str(response.status_code))] += 1
            _LATENCY[(request.method, path)].append(elapsed)
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(_render(), media_type="text/plain; version=0.0.4")
