from __future__ import annotations

from common.lineage import lineage_for_run, read_lineage_events, record_lineage_event


def test_record_lineage_event_appends_and_filters(tmp_path) -> None:
    target = tmp_path / "events.jsonl"
    first = record_lineage_event(
        run_id="run-1",
        job="silver.firms.normalize",
        inputs=["bronze.firms.hotspot"],
        outputs=["silver.firms.hotspot"],
        details={"rows": 10},
        path=target,
    )
    second = record_lineage_event(
        run_id="run-2",
        job="gold.daily",
        inputs=["silver.firms.hotspot"],
        outputs=["gold.cell_daily"],
        status="failed",
        consumers=["fastapi"],
        path=target,
    )

    events = read_lineage_events(target)

    assert events == [first, second]
    assert first["run_id"] == "run-1"
    assert first["details"] == {"rows": 10}
    assert second["status"] == "failed"
    assert second["consumers"] == ["fastapi"]
    assert lineage_for_run("run-2", target) == [second]
    assert lineage_for_run("tidak-ada", target) == []


def test_lineage_default_path_uses_env(tmp_path, monkeypatch) -> None:
    target = tmp_path / "custom.jsonl"
    monkeypatch.setenv("LINEAGE_LOG_PATH", str(target))

    record_lineage_event(
        run_id="run-env",
        job="test",
        inputs=["a"],
        outputs=["b"],
    )

    assert target.is_file()
    assert read_lineage_events()[0]["run_id"] == "run-env"
