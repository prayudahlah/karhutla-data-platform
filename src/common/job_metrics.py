"""Metrics textfile untuk status/durasi/row-count job Prefect.

Berkas ditulis ke direktori yang di-scrape node_exporter textfile collector,
sehingga job yang berjalan di host/container tetap terlihat oleh Prometheus.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

DEFAULT_DIR = Path("data/metrics")
_SAFE = re.compile(r"[^a-zA-Z0-9_]")


def _safe_name(job: str) -> str:
    return _SAFE.sub("_", job)


def _metrics_dir(path: Path | None = None) -> Path:
    if path is not None:
        return path
    configured = os.environ.get("JOB_METRICS_DIR")
    return Path(configured) if configured else DEFAULT_DIR


def record_job_metrics(
    *,
    job: str,
    status: str,
    duration_seconds: float,
    rows: int = 0,
    error_rows: int = 0,
    model_version: str | None = None,
    path: Path | None = None,
) -> Path:
    """Tulis metrik Prometheus untuk satu job (satu file per job)."""
    directory = _metrics_dir(path)
    directory.mkdir(parents=True, exist_ok=True)
    label_job = job.replace("\\", "\\\\").replace('"', '\\"')
    ok_value = 1 if str(status).lower() in {"success", "passed", "ok"} else 0
    lines = [
        "# HELP prefect_job_status Status job terakhir (1 sukses, 0 gagal).",
        "# TYPE prefect_job_status gauge",
        f'prefect_job_status{{job="{label_job}"}} {ok_value}',
        "# HELP prefect_job_duration_seconds Durasi job terakhir dalam detik.",
        "# TYPE prefect_job_duration_seconds gauge",
        f'prefect_job_duration_seconds{{job="{label_job}"}} {float(duration_seconds):.6f}',
        "# HELP prefect_job_rows Jumlah baris yang diproses job terakhir.",
        "# TYPE prefect_job_rows gauge",
        f'prefect_job_rows{{job="{label_job}"}} {int(rows)}',
        "# HELP prefect_job_error_rows Jumlah baris error pada job terakhir.",
        "# TYPE prefect_job_error_rows gauge",
        f'prefect_job_error_rows{{job="{label_job}"}} {int(error_rows)}',
        "# HELP prefect_job_last_run_timestamp_seconds Unix timestamp job terakhir.",
        "# TYPE prefect_job_last_run_timestamp_seconds gauge",
        f'prefect_job_last_run_timestamp_seconds{{job="{label_job}"}} {time.time():.3f}',
    ]
    if model_version:
        escaped_model = str(model_version).replace("\\", "\\\\").replace('"', '\\"')
        lines.extend(
            [
                "# HELP prefect_model_info Model version yang dipakai inference terakhir.",
                "# TYPE prefect_model_info gauge",
                f'prefect_model_info{{job="{label_job}",model_version="{escaped_model}"}} 1',
            ]
        )
    target = directory / f"prefect_job_{_safe_name(job)}.prom"
    temporary = target.with_suffix(".tmp")
    # newline="\n" wajib: node_exporter textfile collector menolak CRLF dari host Windows.
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    temporary.replace(target)
    return target
