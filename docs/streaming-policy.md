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
- Silver melakukan dedup final berdasarkan `event_id` dengan prioritas sumber:
  `*_SP` (standard processing) rank 0, non-NRT lain rank 1, `*_NRT` rank 2; lalu
  `ingested_at` terbaru (`desc nulls last`) dan `source_file` terbesar (`desc`).
  Satu `event_id` = satu baris di `firms_hotspot`. Policy detail ada di
  `docs/transform-policy.md`.
- Bukti data nyata (19 Des 2026): normalized FIRMS 1.067.504 baris -> 1.064.494
  `event_id` unik (3.010 duplikat dibuang) = 1.064.494 baris Silver published
  (`evidence/artifacts/f05-dedup-realdata-20261219.json`).

## DLQ dan replay

- Pesan yang gagal JSON/schema dikirim ke topik `firms.hotspot.dlq` dengan header
  `error`, `source`, `failed_at`, `src_partition`, `src_offset`; offset tetap
  di-commit dan `firms_dlq_messages_total` bertambah.
- Replay spool producer: `task replay` (`stream/src/replay_spool.py`).
- Replay DLQ: perbaiki payload sesuai `event_schema`, lalu jalankan
  `python stream/src/replay_dlq.py --dry-run` lalu tanpa `--dry-run`
  (opsi `--dlq-topic`, `--raw-topic`, `--limit`, `--idle-seconds`). Script memakai
  group sementara, tidak commit offset DLQ, melewati record invalid (tetap di DLQ),
  dan mem-publish record valid ke topik raw dengan key `event_id`.
- Consumer commit manual: offset hanya di-commit setelah objek Bronze tertulis;
  restart memproses ulang pesan yang belum di-commit (at-least-once). Offset untuk
  event late dan pesan DLQ juga dicatat dan di-commit melalui
  `BatchBuffer.mark_offset(partition, offset)`.

## Bukti verifikasi Paket B (19 Des 2026)

- F-04 (`evidence/F-04-streaming.md`): consumer otomatis memproses event asli di
  topik uji terisolasi; saat consumer dihentikan 3 event pending menumpuk
  (`TOTAL-LAG 3`, offset 1/4), setelah restart lag menjadi 0 dan ketiganya tertulis
  ke Bronze. Konfigurasi topik produksi: `firms.hotspot.raw` 3 partisi retensi
  7 hari, `firms.hotspot.dlq` 1 partisi retensi 14 hari. CSV/grafik Prometheus ada
  di `evidence/artifacts/f04-prometheus-lag-throughput-20261219.csv` dan
  `f04-lag-throughput-20261219.svg`.
- F-05 (`evidence/F-05-late-dlq.md`): memakai salinan event asli `MODIS_NRT`
  (`acq_ts_utc` 2026-12-18T20:04:00Z) yang dimodifikasi untuk skenario terkontrol di
  topik terisolasi. Event late 10:00 (watermark 20:08) ditolak dengan
  `firms_late_dropped_total{source="MODIS_NRT"}=1`; event out-of-order 18:30 tetap
  diterima dan watermark tidak turun; event malformed tanpa `acq_ts_utc` masuk DLQ
  dengan header `error=field wajib kosong: acq_ts_utc`; event diperbaiki lalu
  direplay dan masuk Bronze. Script `stream/src/replay_dlq.py` diuji: dari 2 record
  DLQ (1 invalid, 1 valid), 1 valid berhasil direplay ke raw dan masuk Bronze.
- Bug yang ditemukan saat uji: `msg.offset` tanpa tanda kurung pada cabang commit
  offset late/DLQ menyebabkan `TypeError`; diperbaiki dengan `mark_offset` dan test
  regresi `tests/unit/test_stream_consumer_policy.py`.
