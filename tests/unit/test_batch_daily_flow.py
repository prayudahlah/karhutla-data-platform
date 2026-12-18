from __future__ import annotations

from pathlib import Path

import pytest

import flows.batch_daily as module


def test_main_dispatches_publish(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple] = []
    monkeypatch.setattr(
        module,
        "gold_daily",
        lambda **kwargs: calls.append(("publish", kwargs)),
    )
    monkeypatch.setattr(
        module, "gold_maintenance", lambda **kwargs: calls.append(("maintenance", kwargs))
    )

    assert module.main(["publish", "--run-id", "run-1"]) == 0
    assert calls == [
        (
            "publish",
            {"publish": True, "sync": True, "sync_garage": True, "run_id": "run-1"},
        )
    ]


def test_main_dispatches_maintenance(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple] = []
    monkeypatch.setattr(
        module, "gold_maintenance", lambda **kwargs: calls.append(kwargs)
    )

    assert module.main(["maintenance", "--no-backup", "--retention-days", "7"]) == 0
    assert calls == [{"retention_days": 7, "min_snapshots": 2, "backup": False}]


def test_gold_daily_wires_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        module, "refresh_catalog", lambda run_id=None: calls.append("catalog") or {}
    )
    monkeypatch.setattr(
        module, "publish_gold", lambda run_id=None: calls.append("publish") or []
    )
    monkeypatch.setattr(
        module, "sync_serving", lambda: calls.append("sync") or {"gold_cell_daily": 1}
    )
    monkeypatch.setattr(
        module,
        "sync_gold_garage",
        lambda run_id=None: calls.append("garage") or {"iceberg": {}},
    )

    summary = module.gold_daily.fn(run_id="run-1")

    assert calls == ["catalog", "publish", "sync", "garage"]
    assert summary["run_id"] == "run-1"
    assert summary["sync"] == {"gold_cell_daily": 1}
    assert summary["garage"] == {"iceberg": {}}


def test_gold_daily_can_skip_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        module, "refresh_catalog", lambda run_id=None: calls.append("catalog") or {}
    )
    monkeypatch.setattr(
        module, "publish_gold", lambda run_id=None: calls.append("publish") or []
    )
    monkeypatch.setattr(
        module, "sync_serving", lambda: calls.append("sync") or {}
    )

    summary = module.gold_daily.fn(publish=False, sync=False)

    assert calls == ["catalog"]
    assert "published" not in summary
    assert "sync" not in summary


def test_paths_follow_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GOLD_PUBLISH_ROOT", str(tmp_path / "published"))
    monkeypatch.setenv("ICEBERG_ROOT", str(tmp_path / "iceberg"))
    monkeypatch.setenv("GOLD_CATALOG_ROOT", str(tmp_path / "catalog"))

    assert module._gold_root() == tmp_path / "published"
    assert module._iceberg_root() == tmp_path / "iceberg"
    assert module._catalog_root() == tmp_path / "catalog"
