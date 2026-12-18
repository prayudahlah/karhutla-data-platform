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
    assert "firms_last_poll_timestamp_seconds" in lag_expr
    assert "firms_freshness_seconds" not in lag_expr
    assert "exported_job" in alerts["KarhutlaPrefectJobFailed"]["annotations"]["summary"]
    assert alerts["KarhutlaNodeResourceHigh"]["for"] == "15m"
    assert "0.93" in alerts["KarhutlaNodeResourceHigh"]["expr"]


def test_observability_scrapes_node_exporter_and_alloy_proxy_has_networks() -> None:
    prometheus = (ROOT / "infra" / "prometheus" / "prometheus.yml").read_text(
        encoding="utf-8"
    )
    observability = (ROOT / "compose" / "observability.yml").read_text(encoding="utf-8")
    alloy = (ROOT / "infra" / "alloy" / "config.alloy").read_text(encoding="utf-8")
    metrics = (ROOT / "stream" / "src" / "metrics.py").read_text(encoding="utf-8")
    producer = (ROOT / "stream" / "src" / "firms_stream.py").read_text(encoding="utf-8")

    assert "node-exporter:9100" in prometheus
    assert "node-exporter:" in observability
    assert 'NETWORKS: "1"' in observability
    assert "../logs:/var/log/karhutla-host:ro" in observability
    assert "prefect-worker-host" in alloy
    assert "stage.drop" in alloy
    assert "firms_last_poll_timestamp_seconds" in metrics
    assert "metrics.LAST_POLL" in producer


def test_metabase_removed_from_compose_and_caddy() -> None:
    core = (ROOT / "compose" / "vps-core.yml").read_text(encoding="utf-8").lower()
    caddy = (ROOT / "infra" / "caddy" / "Caddyfile").read_text(encoding="utf-8").lower()
    settings = (ROOT / "src" / "serving" / "settings.py").read_text(encoding="utf-8").lower()

    assert "metabase" not in core
    assert "metabase" not in caddy
    assert "metabase" not in settings
