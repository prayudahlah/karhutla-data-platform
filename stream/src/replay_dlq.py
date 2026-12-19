"""Replay pesan valid dari topik DLQ ke topik raw.

Pesan DLQ yang sudah diperbaiki (valid menurut kontrak ``event_schema``) dapat
dikirim ulang ke topik raw. Pesan yang masih invalid dilewati dan tetap berada
di DLQ untuk diperiksa operator; script memakai group sementara dan tidak
melakukan commit offset DLQ.

Pakai:
    python stream/src/replay_dlq.py --dry-run
    python stream/src/replay_dlq.py --limit 100
    python stream/src/replay_dlq.py \
        --dlq-topic firms.hotspot.test.dlq --raw-topic firms.hotspot.test
"""

from __future__ import annotations

import argparse
import json
import os
import time
import uuid
from typing import Any

import event_schema
from confluent_kafka import Consumer, Producer

DEFAULT_BROKERS = os.environ.get("REDPANDA_BROKERS", "redpanda:9092")
DEFAULT_RAW_TOPIC = os.environ.get("REDPANDA_TOPIC", "firms.hotspot.raw")
DEFAULT_DLQ_TOPIC = os.environ.get("REDPANDA_DLQ_TOPIC", "firms.hotspot.dlq")


def replay_dlq(
    *,
    brokers: str = DEFAULT_BROKERS,
    raw_topic: str = DEFAULT_RAW_TOPIC,
    dlq_topic: str = DEFAULT_DLQ_TOPIC,
    dry_run: bool = False,
    limit: int = 0,
    idle_seconds: float = 5.0,
) -> dict[str, Any]:
    """Baca DLQ dari earliest sampai idle, publish pesan valid ke raw topic."""
    consumer = Consumer(
        {
            "bootstrap.servers": brokers,
            "group.id": f"replay-dlq-{uuid.uuid4().hex[:8]}",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    producer: Producer | None = None
    if not dry_run:
        producer = Producer(
            {
                "bootstrap.servers": brokers,
                "enable.idempotence": True,
                "acks": "all",
                "retries": 5,
            }
        )
    consumer.subscribe([dlq_topic])
    stats: dict[str, Any] = {
        "brokers": brokers,
        "dlq_topic": dlq_topic,
        "raw_topic": raw_topic,
        "dry_run": dry_run,
        "seen": 0,
        "valid": 0,
        "invalid": 0,
        "replayed": 0,
        "invalid_examples": [],
    }
    started_at = time.time()
    assigned_at: float | None = None
    idle_since: float | None = None
    try:
        while True:
            if limit and stats["seen"] >= limit:
                break
            now = time.time()
            if consumer.assignment():
                if assigned_at is None:
                    assigned_at = now
                if idle_since is None:
                    idle_since = now
            if idle_since is not None and now - idle_since >= idle_seconds:
                break
            if assigned_at is None and now - started_at >= max(15.0, idle_seconds * 3):
                break
            message = consumer.poll(0.5)
            if message is None:
                continue
            if message.error():
                continue
            idle_since = time.time()
            stats["seen"] += 1
            raw = message.value()
            try:
                event = json.loads(raw) if raw is not None else None
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                stats["invalid"] += 1
                stats["invalid_examples"].append(f"JSON tidak valid: {exc}")
                continue
            problems = (
                event_schema.validate_event(event)
                if event is not None
                else ["payload kosong"]
            )
            if problems:
                stats["invalid"] += 1
                stats["invalid_examples"].append("; ".join(problems))
                continue
            stats["valid"] += 1
            if dry_run or producer is None:
                print(
                    f"[dry-run] valid DLQ offset {message.offset()} -> "
                    f"{raw_topic} event_id={event.get('event_id')}"
                )
                continue
            producer.produce(
                raw_topic,
                key=str(event.get("event_id") or "").encode(),
                value=raw,
            )
            stats["replayed"] += 1
    finally:
        if producer is not None:
            remaining = producer.flush(10)
            if remaining:
                stats["flush_remaining"] = remaining
        consumer.close()
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay pesan valid dari topik DLQ ke raw")
    parser.add_argument("--brokers", default=DEFAULT_BROKERS)
    parser.add_argument("--raw-topic", default=DEFAULT_RAW_TOPIC)
    parser.add_argument("--dlq-topic", default=DEFAULT_DLQ_TOPIC)
    parser.add_argument("--dry-run", action="store_true", help="hanya validasi, tidak publish")
    parser.add_argument(
        "--limit", type=int, default=0, help="maksimal pesan DLQ dibaca (0 = semua)"
    )
    parser.add_argument("--idle-seconds", type=float, default=5.0)
    args = parser.parse_args()
    stats = replay_dlq(
        brokers=args.brokers,
        raw_topic=args.raw_topic,
        dlq_topic=args.dlq_topic,
        dry_run=args.dry_run,
        limit=args.limit,
        idle_seconds=args.idle_seconds,
    )
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    return 0 if not stats.get("flush_remaining") else 1


if __name__ == "__main__":
    raise SystemExit(main())
