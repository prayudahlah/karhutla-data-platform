from __future__ import annotations

import json
from typing import Any

import consumer


class FakeMessage:
    def __init__(
        self, payload: dict[str, Any] | bytes, *, partition: int = 0, offset: int = 7
    ) -> None:
        self._raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self._partition = partition
        self._offset = offset

    def value(self) -> bytes:
        return self._raw

    def partition(self) -> int:
        return self._partition

    def offset(self) -> int:
        return self._offset


class FakeDLQ:
    def __init__(self) -> None:
        self.published: list[dict[str, Any]] = []

    def publish(self, raw: bytes, reason: str, **kwargs: Any) -> None:
        self.published.append({"raw": raw, "reason": reason, **kwargs})


def _event(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "event_id": "e-test",
        "schema_version": 1,
        "source": "MODIS_NRT",
        "latitude": 0.4,
        "longitude": 116.2,
        "acq_date": "2026-12-18",
        "acq_time": 2004,
        "satellite": "Aqua",
        "acq_ts_utc": "2026-12-18T20:04:00Z",
        "ingested_at": "2026-12-18T23:00:00Z",
    }
    payload.update(overrides)
    return payload


def _write_watermark(tmp_path) -> None:
    from pathlib import Path

    path = Path(tmp_path) / "watermark.json"
    path.write_text(
        json.dumps({"MODIS_NRT": "2026-12-18T20:08:00Z"}),
        encoding="utf-8",
    )
    consumer.WATERMARK_FILE = path


def test_late_event_is_dropped_and_offset_recorded(tmp_path) -> None:
    _write_watermark(tmp_path)
    buffer = consumer.BatchBuffer()
    dlq = FakeDLQ()
    msg = FakeMessage(_event(acq_ts_utc="2026-12-18T10:00:00Z"), offset=7)

    outcome = consumer.handle_message(msg, object(), buffer, dlq)

    assert outcome == "late"
    assert buffer.count == 0
    assert dlq.published == []
    buffer.mark_offset(msg.partition(), msg.offset())
    assert buffer.high == {0: 7}


def test_out_of_order_within_lateness_is_accepted(tmp_path) -> None:
    _write_watermark(tmp_path)
    buffer = consumer.BatchBuffer()
    dlq = FakeDLQ()
    msg = FakeMessage(_event(acq_ts_utc="2026-12-18T18:30:00Z"), offset=8)

    outcome = consumer.handle_message(msg, object(), buffer, dlq)

    assert outcome is True
    assert buffer.count == 1
    assert buffer.high == {0: 8}
    assert buffer.acq_max["MODIS_NRT"] == "2026-12-18T18:30:00Z"


def test_invalid_event_is_published_to_dlq(tmp_path) -> None:
    _write_watermark(tmp_path)
    buffer = consumer.BatchBuffer()
    dlq = FakeDLQ()
    malformed = _event()
    malformed.pop("acq_ts_utc")
    msg = FakeMessage(malformed, offset=9)

    outcome = consumer.handle_message(msg, object(), buffer, dlq)

    assert outcome is False
    assert buffer.count == 0
    assert len(dlq.published) == 1
    assert "acq_ts_utc" in dlq.published[0]["reason"]
    assert dlq.published[0]["offset"] == 9


def test_mark_offset_is_monotonic() -> None:
    buffer = consumer.BatchBuffer()
    buffer.mark_offset(0, 5)
    buffer.mark_offset(0, 3)
    buffer.mark_offset(1, 2)
    assert buffer.high == {0: 5, 1: 2}
    assert buffer


def test_watermark_module_roundtrip(tmp_path) -> None:
    from pathlib import Path

    import watermark

    path = Path(tmp_path) / "wm.json"
    watermark.update(path, "MODIS_NRT", "2026-12-18T20:04:00Z")
    watermark.update(path, "MODIS_NRT", "2026-12-18T19:00:00Z")
    assert watermark.load(path) == {"MODIS_NRT": "2026-12-18T20:04:00Z"}
