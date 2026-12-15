from __future__ import annotations

from datetime import date

import pytest

import flows.backfill as module


def test_months_between_inclusive_across_year() -> None:
    assert module.months_between(date(2026, 11, 1), date(2027, 1, 15)) == [
        "2026-11",
        "2026-12",
        "2027-01",
    ]


def test_months_between_single_month() -> None:
    assert module.months_between(date(2026, 11, 3), date(2026, 11, 29)) == ["2026-11"]


def test_months_between_rejects_reverse_range() -> None:
    with pytest.raises(ValueError):
        module.months_between(date(2026, 12, 1), date(2026, 11, 1))


def test_main_runs_firms_then_openmeteo(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, tuple[str, ...]]] = []

    def fake_firms(argv):
        calls.append(("firms", tuple(argv)))
        return 0

    def fake_openmeteo(argv):
        calls.append(("openmeteo", tuple(argv)))
        return 0

    monkeypatch.setattr(module.firms_backfill, "main", fake_firms)
    monkeypatch.setattr(module.openmeteo_backfill, "main", fake_openmeteo)

    code = module.main(
        ["--start", "2026-11-01", "--end", "2026-12-31", "--overwrite"]
    )

    assert code == 0
    assert calls == [
        ("firms", ("--month", "2026-11", "--overwrite")),
        ("firms", ("--month", "2026-12", "--overwrite")),
        ("openmeteo", ("--month", "2026-11", "--overwrite")),
        ("openmeteo", ("--month", "2026-12", "--overwrite")),
    ]


def test_main_can_skip_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        module.firms_backfill, "main", lambda argv: calls.append("firms") or 0
    )
    monkeypatch.setattr(
        module.openmeteo_backfill,
        "main",
        lambda argv: calls.append("openmeteo") or 0,
    )

    assert module.main(
        ["--start", "2026-11-01", "--end", "2026-11-30", "--skip-openmeteo"]
    ) == 0
    assert calls == ["firms"]


def test_main_stops_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        module.firms_backfill, "main", lambda argv: calls.append("firms") or 2
    )
    monkeypatch.setattr(
        module.openmeteo_backfill,
        "main",
        lambda argv: calls.append("openmeteo") or 0,
    )

    assert module.main(["--start", "2026-11-01", "--end", "2026-11-30"]) == 2
    assert calls == ["firms"]
