"""Profile serving latency, batch throughput, stream freshness, dan resource.

Mengukur:
- serving API (6 endpoint: livez, readyz, health, hotspots, predictions, cells;
  warm-up + N sampel, p50/p95/p99);
- batch throughput (ulangi `batch.gold.publish --check`, rows/sec);
- stream freshness p50/p95 dari latency_min event FIRMS asli di spool
  (`stream/data/spool/firms`, event time vs ingest time);
- resource/disk: docker stats snapshot per container + disk/host hardware;
- ringkasan Prometheus stream counters (opsional, bila server aktif).

Output JSON + CSV mentah; tidak mengubah data.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_JSON = ROOT / "evidence" / "artifacts" / "f19-profile-20261219.json"
DEFAULT_OUT_CSV = ROOT / "evidence" / "artifacts" / "f19-profile-20261219.csv"


def _percentile(values: list[float], fraction: float) -> float:
    return float(np.percentile(values, fraction)) if values else 0.0


def _measure(client: httpx.Client, url: str, runs: int, warmup: int) -> dict[str, Any]:
    for _ in range(warmup):
        try:
            client.get(url)
        except httpx.HTTPError:
            pass
    samples: list[float] = []
    errors = 0
    for _ in range(runs):
        started = time.perf_counter()
        try:
            response = client.get(url)
            if response.status_code != 200:
                errors += 1
        except httpx.HTTPError:
            errors += 1
        samples.append((time.perf_counter() - started) * 1000)
    return {
        "runs": len(samples),
        "warmup": warmup,
        "p50_ms": round(_percentile(samples, 50), 2),
        "p95_ms": round(_percentile(samples, 95), 2),
        "p99_ms": round(_percentile(samples, 99), 2),
        "min_ms": round(min(samples), 2) if samples else 0.0,
        "max_ms": round(max(samples), 2) if samples else 0.0,
        "mean_ms": round(sum(samples) / len(samples), 2) if samples else 0.0,
        "errors": errors,
    }


def _hardware() -> dict[str, Any]:
    info: dict[str, Any] = {
        "platform": platform.platform(),
        "processor": platform.processor(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
    }
    try:
        ps = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory;"
                "(Get-CimInstance Win32_Processor | Select-Object -First 1).Name",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        lines = [line.strip() for line in ps.stdout.splitlines() if line.strip()]
        if lines:
            info["total_memory_bytes"] = int(lines[0]) if lines[0].isdigit() else lines[0]
        if len(lines) > 1:
            info["cpu_model"] = lines[1]
    except Exception:  # noqa: BLE001
        pass
    try:
        docker_version = subprocess.run(
            ["docker", "version", "--format", "{{.Server.Version}}"],
            capture_output=True,
            text=True,
            timeout=15,
        ).stdout.strip()
        info["docker_server_version"] = docker_version
    except Exception:  # noqa: BLE001
        pass
    usage = shutil.disk_usage(ROOT)
    info["disk_root"] = {
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
        "used_ratio": round(usage.used / usage.total, 6) if usage.total else None,
    }
    git_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    info["git_commit"] = git_commit
    return info


def _stream_freshness(spool_root: Path) -> dict[str, Any]:
    files = sorted(
        list(spool_root.rglob("*.jsonl.sent")) + list(spool_root.rglob("*.jsonl"))
    )
    latencies: list[float] = []
    events = 0
    sources: dict[str, int] = {}
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            events += 1
            source = str(event.get("source") or "unknown")
            sources[source] = sources.get(source, 0) + 1
            value = event.get("latency_min")
            if isinstance(value, (int, float)) and float(value) >= 0:
                latencies.append(float(value) * 60.0)
    return {
        "source": "stream/data/spool/firms latency_min (ingested_at - acq_ts_utc) event asli FIRMS",
        "files": len(files),
        "events_total": events,
        "latency_samples": len(latencies),
        "sources": sources,
        "p50_seconds": round(_percentile(latencies, 50), 2),
        "p95_seconds": round(_percentile(latencies, 95), 2),
        "p99_seconds": round(_percentile(latencies, 99), 2),
        "min_seconds": round(min(latencies), 2) if latencies else None,
        "max_seconds": round(max(latencies), 2) if latencies else None,
    }



def _prometheus_poll_freshness(hours: int = 6) -> dict[str, Any]:
    """Hitung p50/p95 umur polling (now - last_poll_timestamp) dari Prometheus."""
    end = time.time()
    start = end - hours * 3600
    try:
        response = httpx.get(
            "http://127.0.0.1:9090/api/v1/query_range",
            params={
                "query": 'time() - firms_last_poll_timestamp_seconds{job="firms-producer"}',
                "start": start,
                "end": end,
                "step": 60,
            },
            timeout=15.0,
        ).json()
        samples: list[float] = []
        for series in response.get("data", {}).get("result", []):
            for _ts, value in series.get("values", []):
                number = float(value)
                if number >= 0:
                    samples.append(number)
    except Exception:  # noqa: BLE001
        samples = []
    return {
        "query": 'time() - firms_last_poll_timestamp_seconds{job="firms-producer"}',
        "window_hours": hours,
        "samples": len(samples),
        "p50_seconds": round(_percentile(samples, 50), 2),
        "p95_seconds": round(_percentile(samples, 95), 2),
        "min_seconds": round(min(samples), 2) if samples else None,
        "max_seconds": round(max(samples), 2) if samples else None,
    }

def _docker_stats() -> dict[str, Any]:
    result = subprocess.run(
        [
            "docker",
            "stats",
            "--no-stream",
            "--format",
            "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}|{{.BlockIO}}",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    containers: dict[str, dict[str, str]] = {}
    for line in result.stdout.splitlines():
        parts = line.split("|")
        if len(parts) != 5:
            continue
        name, cpu, mem_usage, mem_pct, block_io = parts
        if not name.startswith("karhutla"):
            continue
        containers[name] = {
            "cpu_percent": cpu,
            "mem_usage": mem_usage,
            "mem_percent": mem_pct,
            "block_io": block_io,
        }
    return {"containers": containers, "count": len(containers)}


def _prometheus_summary() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, query in {
        "consumer_lag": "firms_consumer_lag",
        "events_consumed_total": "sum(firms_events_consumed_total)",
        "events_produced_total": "sum(firms_events_produced_total)",
        "prefect_job_status": "min(prefect_job_status)",
    }.items():
        try:
            response = httpx.get(
                "http://127.0.0.1:9090/api/v1/query",
                params={"query": query},
                timeout=8.0,
            ).json()
            result = response.get("data", {}).get("result", [])
            out[name] = result[0].get("value", [None, None])[1] if result else None
        except Exception:  # noqa: BLE001
            out[name] = None
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Profile penuh Karhutla")
    parser.add_argument("--base-url", default="http://127.0.0.1:8010")
    parser.add_argument("--date", default="2026-09-30")
    parser.add_argument("--start", default="2026-09-01")
    parser.add_argument("--end", default="2026-09-30")
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--batch-runs", type=int, default=5)
    parser.add_argument("--stream-hours", type=int, default=6)
    parser.add_argument("--out-json", type=Path, default=DEFAULT_OUT_JSON)
    parser.add_argument("--out-csv", type=Path, default=DEFAULT_OUT_CSV)
    args = parser.parse_args()
    started_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    endpoints = {
        "livez": "/livez",
        "readyz": "/readyz",
        "health": "/health",
        "hotspots_summary": f"/hotspots/summary?start={args.start}&end={args.end}",
        "predictions_daily": f"/predictions/daily?date={args.date}&limit=1000",
        "cells_hotspots": f"/cells/hotspots?date={args.date}&limit=500",
    }
    serving: list[dict[str, Any]] = []
    with httpx.Client(base_url=args.base_url, timeout=60.0) as client:
        for name, path in endpoints.items():
            result = _measure(client, path, args.runs, args.warmup)
            serving.append({"endpoint": name, "path": path, **result})

    # batch throughput: repeat read-only Gold publish check
    rows_checked = 329078
    try:
        health = httpx.get(f"{args.base_url}/health", timeout=10).json()
        rows_checked = sum(int(v) for v in (health.get("row_counts") or {}).values()) + int(
            (health.get("predictions") or {}).get("rows") or 0
        )
    except Exception:  # noqa: BLE001
        pass
    batch_samples: list[float] = []
    batch_errors = 0
    for _ in range(args.batch_runs):
        started = time.perf_counter()
        result = subprocess.run(
            [sys.executable, "-m", "batch.gold.publish", "--check"],
            cwd=ROOT,
            env={**os.environ, "PYTHONUTF8": "1"},
            capture_output=True,
        )
        duration = time.perf_counter() - started
        if result.returncode != 0:
            batch_errors += 1
        batch_samples.append(duration)
    batch_ms = [value * 1000 for value in batch_samples]
    batch = {
        "operation": "python -m batch.gold.publish --check",
        "runs": len(batch_samples),
        "errors": batch_errors,
        "rows_checked": rows_checked,
        "p50_ms": round(_percentile(batch_ms, 50), 2),
        "p95_ms": round(_percentile(batch_ms, 95), 2),
        "p50_seconds": round(_percentile(batch_samples, 50), 3),
        "p95_seconds": round(_percentile(batch_samples, 95), 3),
        "throughput_rows_per_second_p50": round(
            rows_checked / _percentile(batch_samples, 50), 2
        )
        if batch_samples and _percentile(batch_samples, 50) > 0
        else None,
        "samples_seconds": [round(value, 3) for value in batch_samples],
    }

    stream = _stream_freshness(ROOT / "stream" / "data" / "spool" / "firms")
    poll_freshness = _prometheus_poll_freshness(args.stream_hours)
    resources = _docker_stats()
    payload = {
        "captured_at": started_at,
        "method": {
            "date": args.date,
            "start": args.start,
            "end": args.end,
            "serving_runs": args.runs,
            "serving_warmup": args.warmup,
            "batch_runs": args.batch_runs,
            "input_fixed": True,
            "note": (
                "Input tanggal sama untuk semua run; warm-up 2 request; serving memakai httpx "
                "sinkron terhadap API lokal; batch check read-only terhadap Gold lokal; "
                "stream freshness dari latency_min event asli FIRMS di spool."
            ),
        },
        "hardware": _hardware(),
        "serving": serving,
        "batch": batch,
        "stream_freshness": stream,
        "stream_poll_recency_prometheus": poll_freshness,
        "resources": resources,
        "prometheus": _prometheus_summary(),
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    with args.out_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "section",
                "name",
                "runs",
                "p50_ms",
                "p95_ms",
                "p99_ms",
                "min_ms",
                "max_ms",
                "errors",
                "note",
            ],
        )
        writer.writeheader()
        for item in serving:
            writer.writerow(
                {
                    "section": "serving",
                    "name": item["endpoint"],
                    "runs": item["runs"],
                    "p50_ms": item["p50_ms"],
                    "p95_ms": item["p95_ms"],
                    "p99_ms": item["p99_ms"],
                    "min_ms": item["min_ms"],
                    "max_ms": item["max_ms"],
                    "errors": item["errors"],
                    "note": f"date={args.date}&start={args.start}&end={args.end}",
                }
            )
        writer.writerow(
            {
                "section": "batch",
                "name": "gold_publish_check",
                "runs": batch["runs"],
                "p50_ms": batch["p50_ms"],
                "p95_ms": batch["p95_ms"],
                "p99_ms": "",
                "min_ms": round(min(batch_ms), 2),
                "max_ms": round(max(batch_ms), 2),
                "errors": batch["errors"],
                "note": (
                    f"rows_checked={rows_checked}; "
                    f"rows/s_p50={batch['throughput_rows_per_second_p50']}"
                ),
            }
        )
        writer.writerow(
            {
                "section": "stream",
                "name": "firms_freshness_latency",
                "runs": stream["latency_samples"],
                "p50_ms": round(stream["p50_seconds"] * 1000, 2),
                "p95_ms": round(stream["p95_seconds"] * 1000, 2),
                "p99_ms": round(stream["p99_seconds"] * 1000, 2),
                "min_ms": round((stream["min_seconds"] or 0) * 1000, 2),
                "max_ms": round((stream["max_seconds"] or 0) * 1000, 2),
                "errors": 0,
                "note": "latency_min spool event asli",
            }
        )
        writer.writerow(
            {
                "section": "stream_poll",
                "name": "poll_recency_prometheus",
                "runs": poll_freshness["samples"],
                "p50_ms": round(poll_freshness["p50_seconds"] * 1000, 2),
                "p95_ms": round(poll_freshness["p95_seconds"] * 1000, 2),
                "p99_ms": "",
                "min_ms": round((poll_freshness["min_seconds"] or 0) * 1000, 2),
                "max_ms": round((poll_freshness["max_seconds"] or 0) * 1000, 2),
                "errors": 0,
                "note": f"window_hours={args.stream_hours}; time() - last_poll_timestamp",
            }
        )
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
