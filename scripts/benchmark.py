"""Benchmark API serving dan pemeriksaan Gold."""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "docs" / "benchmark-results.csv"
DEFAULT_CHART = ROOT / "docs" / "screenshots" / "benchmark.png"


def _endpoints(day: str, start: str, end: str) -> tuple[tuple[str, str], ...]:
    return (
        ("livez", "/livez"),
        ("readyz", "/readyz"),
        ("health", "/health"),
        ("hotspots_summary", f"/hotspots/summary?start={start}&end={end}"),
        ("predictions_daily", f"/predictions/daily?date={day}&limit=1000"),
        ("cells_hotspots", f"/cells/hotspots?date={day}&limit=500"),
    )


def _percentile(values: list[float], fraction: float) -> float:
    return float(np.percentile(values, fraction)) if values else 0.0


def _measure(client: httpx.Client, url: str, runs: int, warmup: int) -> dict[str, float]:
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
        "p50_ms": round(_percentile(samples, 50), 2),
        "p95_ms": round(_percentile(samples, 95), 2),
        "min_ms": round(min(samples), 2) if samples else 0.0,
        "max_ms": round(max(samples), 2) if samples else 0.0,
        "errors": errors,
    }


def _batch_check() -> dict[str, float]:
    env = {**os.environ, "PYTHONUTF8": "1"}
    started = time.perf_counter()
    result = subprocess.run(
        [sys.executable, "-m", "batch.gold.publish", "--check"],
        cwd=ROOT,
        env=env,
        capture_output=True,
    )
    return {
        "runs": 1,
        "p50_ms": round((time.perf_counter() - started) * 1000, 2),
        "p95_ms": round((time.perf_counter() - started) * 1000, 2),
        "min_ms": 0.0,
        "max_ms": 0.0,
        "errors": 0 if result.returncode == 0 else 1,
    }


def _chart(rows: list[dict[str, object]], destination: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    destination.parent.mkdir(parents=True, exist_ok=True)
    labels = [str(row["endpoint"]) for row in rows if row["endpoint"] != "batch_check"]
    values = [float(row["p95_ms"]) for row in rows if row["endpoint"] != "batch_check"]
    fig, axis = plt.subplots(figsize=(8, 4))
    axis.barh(labels, values, color="#d9581e")
    axis.set_xlabel("p95 latency (ms)")
    axis.set_title("Karhutla serving latency")
    fig.tight_layout()
    fig.savefig(destination, dpi=140)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark API serving dan Gold check")
    parser.add_argument("--base-url", default=os.environ.get("API_BASE_URL", "http://127.0.0.1:8010"))
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--chart", type=Path, default=DEFAULT_CHART)
    parser.add_argument("--date", default="2026-09-30", help="tanggal untuk prediksi/sel")
    parser.add_argument("--start", default="2026-09-01")
    parser.add_argument("--end", default="2026-09-30")
    args = parser.parse_args()

    rows: list[dict[str, object]] = []
    with httpx.Client(base_url=args.base_url, timeout=60.0) as client:
        for name, path in _endpoints(args.date, args.start, args.end):
            result = _measure(client, path, args.runs, args.warmup)
            rows.append({"endpoint": name, **result})

    rows.append({"endpoint": "batch_check", **_batch_check()})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    _chart(rows, args.chart)
    print(json.dumps({"rows": rows, "csv": str(args.out), "chart": str(args.chart)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
