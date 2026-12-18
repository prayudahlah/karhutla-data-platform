from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_three_required_alert_rules_exist() -> None:
    rules = yaml.safe_load(
        (ROOT / "infra" / "prometheus" / "rules" / "karhutla.yml").read_text(
            encoding="utf-8"
        )
    )
    alerts = {rule["alert"]: rule for rule in rules["groups"][0]["rules"]}

    assert "KarhutlaPrefectJobFailed" in alerts
    assert "KarhutlaConsumerLagOrFreshnessHigh" in alerts
    assert "KarhutlaNodeResourceHigh" in alerts
    for name in (
        "KarhutlaPrefectJobFailed",
        "KarhutlaConsumerLagOrFreshnessHigh",
        "KarhutlaNodeResourceHigh",
    ):
        labels = alerts[name]["labels"]
        assert labels["severity"] in {"warning", "critical"}
        assert labels["owner"]
        assert labels["channel"] == "telegram"

    lag_expr = alerts["KarhutlaConsumerLagOrFreshnessHigh"]["expr"]
    assert "1000" in lag_expr
    assert "1800" in lag_expr
    assert alerts["KarhutlaNodeResourceHigh"]["for"] == "15m"
    assert "0.85" in alerts["KarhutlaNodeResourceHigh"]["expr"]


def test_observability_scrapes_node_exporter_and_alloy_proxy_has_networks() -> None:
    prometheus = (ROOT / "infra" / "prometheus" / "prometheus.yml").read_text(
        encoding="utf-8"
    )
    observability = (ROOT / "compose" / "observability.yml").read_text(encoding="utf-8")

    assert "node-exporter:9100" in prometheus
    assert "node-exporter:" in observability
    assert 'NETWORKS: "1"' in observability


def test_metabase_removed_from_compose_and_caddy() -> None:
    core = (ROOT / "compose" / "vps-core.yml").read_text(encoding="utf-8").lower()
    caddy = (ROOT / "infra" / "caddy" / "Caddyfile").read_text(encoding="utf-8").lower()
    settings = (ROOT / "src" / "serving" / "settings.py").read_text(encoding="utf-8").lower()

    assert "metabase" not in core
    assert "metabase" not in caddy
    assert "metabase" not in settings
