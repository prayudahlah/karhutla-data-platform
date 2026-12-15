from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from serving.routers.health import _as_datetime, _predictions_status
from serving.settings import Settings


class _FakeStore:
    def __init__(self, row=None, error: Exception | None = None) -> None:
        self._row = row
        self._error = error

    def query_one(self, _sql: str):
        if self._error is not None:
            raise self._error
        return self._row


def _row(now: datetime, hours_ago: float, rows: int = 10) -> dict:
    latest = now - timedelta(hours=hours_ago)
    return {
        "n": rows,
        "latest_date": date(2026, 12, 12),
        "latest_target_date": date(2026, 12, 12),
        "latest_predicted_at": latest,
    }


def test_predictions_fresh_when_inference_recent() -> None:
    now = datetime(2026, 12, 12, 4, 0, tzinfo=UTC)
    status = _predictions_status(
        _FakeStore(_row(now, 1)), Settings(prediction_stale_hours=26), now=now
    )

    assert status["status"] == "ok"
    assert status["stale"] is False
    assert status["rows"] == 10
    assert status["latest_date"] == "2026-12-12"
    assert status["age_hours"] == 1.0


def test_predictions_stale_after_threshold() -> None:
    now = datetime(2026, 12, 12, 4, 0, tzinfo=UTC)
    status = _predictions_status(
        _FakeStore(_row(now, 30)), Settings(prediction_stale_hours=26), now=now
    )

    assert status["status"] == "ok"
    assert status["stale"] is True
    assert status["age_hours"] == 30.0
    assert status["stale_after_hours"] == 26


def test_predictions_missing_table_is_stale() -> None:
    status = _predictions_status(
        _FakeStore(error=RuntimeError("tabel tidak ada")), Settings()
    )

    assert status["status"] == "missing"
    assert status["stale"] is True
    assert status["rows"] == 0


def test_predictions_empty_table_is_stale() -> None:
    now = datetime(2026, 12, 12, 4, 0, tzinfo=UTC)
    status = _predictions_status(_FakeStore(_row(now, 1, rows=0)), Settings())

    assert status["status"] == "missing"
    assert status["stale"] is True


def test_as_datetime_normalises_naive_and_iso() -> None:
    assert _as_datetime("2026-12-12T03:00:00") == datetime(
        2026, 12, 12, 3, 0, tzinfo=UTC
    )
    assert _as_datetime(date(2026, 12, 12)) == datetime(
        2026, 12, 12, tzinfo=UTC
    )
    assert _as_datetime("bukan tanggal") is None
