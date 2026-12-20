from __future__ import annotations

from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]

# Urutan ini sengaja tidak memasukkan local.override.yml karena file itu memakai
# tag Compose (!override) dan hanya override pengembangan lokal.
COMPOSE_FILES = (
    "base.yml",
    "vps-stream.yml",
    "dev.yml",
    "vps-batch.yml",
    "vps-core.yml",
    "vps-portal.yml",
    "observability.yml",
)

# Loki memakai image tanpa shell/wget/curl; readiness-nya diverifikasi lewat
# probe HTTP eksternal /ready (lihat docs/runbooks/deploy.md). redpanda-init
# adalah job one-shot yang memang berakhir Exited(0).
HEALTHCHECK_EXEMPTIONS = {"loki", "redpanda-init"}


def _service_defs() -> dict[str, dict[str, Any]]:
    services: dict[str, dict[str, Any]] = {}
    for name in COMPOSE_FILES:
        payload = yaml.safe_load((ROOT / "compose" / name).read_text(encoding="utf-8")) or {}
        for service, definition in (payload.get("services") or {}).items():
            merged = services.setdefault(service, {})
            if isinstance(definition, dict):
                merged.update(definition)
    return services


def test_long_running_services_have_healthcheck_and_resource_budget() -> None:
    services = _service_defs()
    assert "api" in services and "garage" in services
    missing_healthcheck = sorted(
        name
        for name, definition in services.items()
        if name not in HEALTHCHECK_EXEMPTIONS
        and not definition.get("healthcheck")
    )
    missing_limits = sorted(
        name
        for name, definition in services.items()
        if name != "redpanda-init"
        and (not definition.get("mem_limit") or not definition.get("cpus"))
    )
    assert missing_healthcheck == []
    assert missing_limits == []


def test_internal_ports_default_to_loopback_except_vps_edge() -> None:
    services = _service_defs()
    offenders: list[tuple[str, str]] = []
    for name, definition in services.items():
        if name == "caddy":
            continue
        for port in definition.get("ports") or []:
            text = str(port)
            if ":" in text and "127.0.0.1" not in text:
                offenders.append((name, text))
    assert offenders == []


def test_local_override_binds_internal_ports_to_loopback() -> None:
    text = (ROOT / "compose" / "local.override.yml").read_text(encoding="utf-8")
    for expected in (
        '"127.0.0.1:8010:8000"',
        '"127.0.0.1:15432:5432"',
        '"127.0.0.1:18088:80"',
        '"127.0.0.1:18443:443"',
        '"127.0.0.1:15000:5000"',
    ):
        assert expected in text
    assert '\n      - "8010:8000"' not in text
    assert '\n      - "15000:5000"' not in text


def test_security_defaults_and_gitignore_are_intact() -> None:
    security_checks = {
        "compose/observability.yml": ('POST: "0"', "/var/run/docker.sock:/var/run/docker.sock:ro"),
        "compose/vps-core.yml": ("AUTH_REQUIRED: ${AUTH_REQUIRED:-true}", "${POSTGRES_PASSWORD:?"),
        "compose/vps-portal.yml": ("${AUTHELIA_SESSION_SECRET:?",),
        "compose/local.override.yml": ("AUTH_REQUIRED: ${AUTH_REQUIRED:-true}",),
    }
    for relative, needles in security_checks.items():
        text = (ROOT / relative).read_text(encoding="utf-8")
        for needle in needles:
            assert needle in text, f"{relative}: hilang {needle!r}"

    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore
    assert "infra/authelia/users.yml" in gitignore
    assert "!.env.stream" not in gitignore
    assert "!.env.interface" not in gitignore
    assert "!.env.batch" not in gitignore


def test_distributed_compose_assigns_three_node_profiles() -> None:
    payload = yaml.safe_load(
        (ROOT / "compose" / "distributed.yml").read_text(encoding="utf-8")
    )
    services = payload["services"]
    profiles = {
        name: set((definition or {}).get("profiles") or [])
        for name, definition in services.items()
    }
    assert "stream" in profiles["redpanda"]
    assert "stream" in profiles["producer"]
    assert services["producer"]["command"] == [
        "python",
        "stream/src/firms_stream.py",
        "--interval",
        "600",
    ]
    assert "batch" in profiles["garage"]
    assert "batch" in profiles["postgres"]
    assert "batch" in profiles["consumer"]
    assert "batch-worker" in profiles["prefect-worker"]
    assert "interface" in profiles["api"]
    assert "interface" in profiles["prometheus"]
    assert "interface" in profiles["metadata-sync"]
    assert "interface" in profiles["node-exporter"]
    assert "interface" in profiles["caddy"]
    assert "interface" in profiles["authelia"]
    assert "interface" in profiles["authelia-config"]
    assert services["caddy"]["environment"]["BASE_DOMAIN"] == "${BASE_DOMAIN:-localhost}"
    assert services["consumer"]["environment"]["REDPANDA_BROKERS"] == (
        "${STREAM_HOST:-stream}:${REDPANDA_EXTERNAL_PORT:-19092}"
    )
    assert "host=${BATCH_HOST:-batch}" in services["api"]["environment"]["DATABASE_DSN"]
    assert "EXTERNAL://${STREAM_HOST:-stream}:19092" in " ".join(
        services["redpanda"]["command"]
    )
    assert services["producer"]["env_file"][0]["path"] == "../.env.stream"
    assert services["consumer"]["env_file"][0]["path"] == "../.env.batch"
    assert services["garage"]["env_file"][0]["path"] == "../.env.batch"
    assert services["prefect-worker"]["env_file"][0]["path"] == "../.env.batch"
    assert services["api"]["env_file"][0]["path"] == "../.env.interface"


def test_distributed_sso_proxy_boundary_and_urls() -> None:
    config = yaml.safe_load((ROOT / "compose/distributed.yml").read_text())
    services = config["services"]
    for name in ("api", "grafana", "loki"):
        assert not services[name].get("ports")
    env = services["grafana"]["environment"]
    assert env["GF_AUTH_PROXY_ENABLED"] == "true"
    assert env["GF_AUTH_ANONYMOUS_ENABLED"] == "false"
    assert env["GF_AUTH_PROXY_WHITELIST"] == (
        services["caddy"]["networks"]["sso-edge"]["ipv4_address"]
    )
    assert "Role:X-Grafana-Role" in env["GF_AUTH_PROXY_HEADERS"]
    assert config["networks"]["sso-edge"]["internal"] is True
    assert "grafana-sso" in services["grafana"]["networks"]["sso-edge"]["aliases"]
    api_env = services["api"]["environment"]
    assert api_env["AUTH_REQUIRED"] == "true"
    assert "/d/karhutla-logs" in api_env["LOKI_URL"]
    assert all("CADDY_HTTPS_PORT" in api_env[key] for key in (
        "AUTH_URL", "GRAFANA_URL", "MLFLOW_URL", "PREFECT_URL", "LOKI_URL"
    ))
    assert "PREFECT_PUBLIC_URL" in services["prefect-server"]["environment"]["PREFECT_UI_API_URL"]
    proxy = (ROOT / "infra/caddy/Caddyfile.distributed").read_text()
    assert proxy.index("request_header -Remote-User") < proxy.index("forward_auth authelia:9091")
    assert proxy.index("request_header -X-Grafana-Role") < proxy.index("forward_auth authelia:9091")
    assert "reverse_proxy grafana-sso:3000" in proxy
    assert "reverse_proxy {$BATCH_HOST:batch}:{$MLFLOW_HOST_PORT:15000}" in proxy
    authelia = yaml.safe_load((ROOT / "infra/authelia/configuration.yml.tpl").read_text())
    assert any(rule["domain"] == "mlflow.__BASE_DOMAIN__" and rule["subject"] == "group:admin"
               for rule in authelia["access_control"]["rules"])


def test_sso_static_ip_outside_dynamic_range() -> None:
    config = yaml.safe_load((ROOT / "compose/distributed.yml").read_text())
    pool = config["networks"]["sso-edge"]["ipam"]["config"][0]
    subnet = ip_network(pool["subnet"].split(":-")[1].rstrip("}"))
    dynamic = ip_network(pool["ip_range"].split(":-")[1].rstrip("}"))
    caddy = config["services"]["caddy"]["networks"]["sso-edge"]["ipv4_address"]
    static = ip_address(caddy.split(":-")[1].rstrip("}"))
    assert dynamic.subnet_of(subnet)
    assert static in subnet and static not in dynamic
