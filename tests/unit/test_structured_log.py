from __future__ import annotations

import json
import logging

from common.structured_log import JsonFormatter, get_run_id, log_event, set_run_id
from serving.request_log import _redact_error


def test_log_event_contains_required_fields(capsys) -> None:
    set_run_id("run-123")

    payload = log_event("api", "INFO", "ready", method="GET")

    captured = json.loads(capsys.readouterr().out.strip())
    assert captured == payload
    assert captured["service"] == "api"
    assert captured["severity"] == "INFO"
    assert captured["run_id"] == "run-123"
    assert captured["message"] == "ready"
    assert captured["method"] == "GET"
    assert captured["timestamp"].endswith("Z")


def test_json_formatter_emits_service_severity_and_run_id(monkeypatch) -> None:
    set_run_id("run-abc")
    monkeypatch.setenv("SERVICE_NAME", "worker")
    record = logging.LogRecord(
        name="flows.test",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="job selesai",
        args=(),
        exc_info=None,
    )

    payload = json.loads(JsonFormatter("default").format(record))

    assert payload["service"] == "worker"
    assert payload["severity"] == "WARNING"
    assert payload["run_id"] == "run-abc"
    assert payload["message"] == "job selesai"
    assert get_run_id() == "run-abc"


def test_request_log_redacts_secret_from_error() -> None:
    text = _redact_error(
        'Gagal membaca Postgres: password=rahasia123 host=postgres token:abc'
    )
    assert "rahasia123" not in text
    assert "password=<redacted>" in text
    assert "token=<redacted>" in text
