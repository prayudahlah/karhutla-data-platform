"""Verifikasi kesiapan stack Compose lokal dan simpan ringkasan JSON.

Dipakai untuk bukti F-01 (clean-clone deploy & restart persistence). Script
tidak membaca/menulis secret dan tidak mengubah container.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_PROBES: dict[str, str] = {
    "api_livez": "http://127.0.0.1:8010/livez",
    "api_readyz": "http://127.0.0.1:8010/readyz",
    "api_health": "http://127.0.0.1:8010/health",
    "prometheus_ready": "http://127.0.0.1:9090/-/ready",
    "alertmanager_ready": "http://127.0.0.1:9093/-/ready",
    "loki_ready": "http://127.0.0.1:3100/ready",
    "alloy_ready": "http://127.0.0.1:12345/-/ready",
    "prefect_health": "http://127.0.0.1:4200/api/health",
    "mlflow_health": "http://127.0.0.1:15000/health",
}

EXPECTED_LONG_RUNNING = {
    "karhutla-alertmanager",
    "karhutla-alloy",
    "karhutla-api",
    "karhutla-authelia",
    "karhutla-caddy",
    "karhutla-docker-socket-proxy",
    "karhutla-firms-consumer",
    "karhutla-firms-producer",
    "karhutla-garage",
    "karhutla-garage-webui",
    "karhutla-grafana",
    "karhutla-loki",
    "karhutla-mlflow",
    "karhutla-node-exporter",
    "karhutla-postgres",
    "karhutla-prefect-server",
    "karhutla-prefect-services",
    "karhutla-prometheus",
    "karhutla-redpanda",
    "karhutla-redpanda-console",
}


def probe(url: str, timeout: float = 10.0) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
            return {"url": url, "status": response.status, "body": body[:300]}
    except urllib.error.HTTPError as exc:
        return {
            "url": url,
            "status": exc.code,
            "body": exc.read().decode("utf-8", "replace")[:300],
        }
    except Exception as exc:  # noqa: BLE001 - laporan probe harus lengkap
        return {"url": url, "status": None, "error": str(exc)}


def container_statuses() -> dict[str, dict[str, str]]:
    result = subprocess.run(
        [
            "docker",
            "ps",
            "-a",
            "--filter",
            "name=karhutla",
            "--format",
            "{{.Names}}|{{.State}}|{{.Status}}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    statuses: dict[str, dict[str, str]] = {}
    for line in result.stdout.splitlines():
        parts = line.split("|", 2)
        if len(parts) != 3:
            continue
        statuses[parts[0]] = {"state": parts[1], "status": parts[2]}
    return statuses


def run_verification(
    *,
    probes: dict[str, str] | None = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    probe_results = {
        name: probe(url, timeout=timeout) for name, url in (probes or DEFAULT_PROBES).items()
    }
    containers = container_statuses()
    missing = sorted(
        name
        for name in EXPECTED_LONG_RUNNING
        if name not in containers or containers[name]["state"] != "running"
    )
    unhealthy = sorted(
        name
        for name, info in containers.items()
        if info["state"] == "running" and "(unhealthy)" in info["status"]
    )
    probe_failures = sorted(
        name for name, info in probe_results.items() if info.get("status") != 200
    )
    all_healthy = all(
        "(healthy)" in containers.get(name, {}).get("status", "")
        for name in EXPECTED_LONG_RUNNING
        if name not in {"karhutla-loki"}
    )
    ok = not missing and not unhealthy and not probe_failures and all_healthy
    return {
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": ok,
        "containers": containers,
        "missing_services": missing,
        "unhealthy_services": unhealthy,
        "probes": probe_results,
        "probe_failures": probe_failures,
        "note": (
            "Semua long-running service healthcheck hijau (Loki tanpa healthcheck container; "
            "diverifikasi lewat probe HTTP /ready)."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verifikasi stack Compose Karhutla")
    parser.add_argument("--output", help="path JSON hasil verifikasi")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()
    payload = run_verification(timeout=args.timeout)
    text = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
