# Streaming Policy: Event Time, Watermark, Late Data, Dedup, Replay

Kebijakan ini berlaku untuk consumer FIRMS (`stream/src/consumer.py`) dan
lapisan Silver (`dbt/models/silver/firms_hotspot.sql`).

## Event time vs processing time

- `event_time`: `acq_ts_utc` (waktu observasi satelit).
- `processing_time`: `ingested_at` (waktu producer memproses event).
- Kedua field wajib ada di schema event v1 (`stream/src/event_schema.py`).

## Watermark dan allowed lateness

- Watermark disimpan per sumber di `data/batch/state/watermark.json` sebagai
  `max(acq_ts_utc)` yang pernah masuk Bronze.
- `ALLOWED_LATENESS_HOURS` default **6 jam**.
- Event yang `acq_ts_utc`-nya lebih tua dari watermark sumber sebesar lebih dari
  `ALLOWED_LATENESS_HOURS` tidak dimasukkan ke buffer Silver window. Event
  dihitung di metrik Prometheus `firms_late_dropped_total{source=...}` dan
  offset tetap di-commit agar consumer tidak berulang pada event yang sama.
- Event tetap dapat diaudit dari topik Redpanda selama retensi 7 hari atau
  spool producer.

## Event tidak berurutan

- Event yang lebih baru boleh datang lebih dulu; watermark hanya naik
  monoton (`max`). Event yang lebih lama dari watermark tetapi masih dalam
  batas allowed lateness tetap diproses normal dan masuk Silver.
- Consumer tidak mengasumsikan urutan offset sama dengan urutan waktu akuisisi.

## Deduplikasi

- Producer menghitung `event_id = sha1(lat|lon|acq_date|acq_time|satellite)` dan
  menyaring duplikat polling lewat state `firms_seen.json`.
- Silver melakukan dedup final berdasarkan `event_id` dengan tie-break
  `ingested_at` terbaru lalu `source_file` terbesar. Satu `event_id` = satu
  baris di `firms_hotspot`.

## DLQ dan replay

- Pesan yang gagal JSON/schema dikirim ke topik `firms.hotspot.dlq`; offset
  tetap di-commit.
- Replay spool producer: `task replay` (`stream/src/replay_spool.py`).
- Replay DLQ dapat dibaca lewat `task dlq-peek` / Redpanda Console.
- Consumer commit manual: offset hanya di-commit setelah objek Bronze tertulis;
  restart memproses ulang pesan yang belum di-commit (at-least-once).
