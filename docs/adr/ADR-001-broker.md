# ADR-001: Broker dan Delivery Semantics

## Status

Accepted — 19 Desember 2026 (diperbarui dari draft TBD setelah Paket A–E).

## Context

- Sumber stream adalah hotspot NASA FIRMS (near-real-time); data datang kecil
  tetapi bergelombang, dengan latensi sumber bervariasi dari detik hingga jam.
- Pipeline harus tetap tidak kehilangan event saat producer/consumer/broker
  restart, tetapi hasil akhir Silver/Gold harus idempoten dan dapat direplay.
- Lingkungan demo/proyek adalah satu laptop/host Docker Desktop (rencana awal
  tiga node: stream, batch, core), sehingga broker berat seperti Kafka+ZooKeeper
  atau Spark streaming tidak proporsional.
- Event membawa `event_id` (sha1 identitas hotspot), `event_time`
  (`acq_ts_utc`), `processed_time` (`ingested_at`), `schema_version=1`.

## Decision

- **Broker: Redpanda single-node** (`redpandadata/redpanda:v26.2.7`) pada
  Compose `compose/vps-stream.yml`; hanya satu broker, data persisten di volume
  `redpanda-data`.
- **Topik:**
  - `firms.hotspot.raw` — 3 partisi, 1 replica, retensi 7 hari; key Kafka =
    `event_id`; event hotspot FIRMS.
  - `firms.hotspot.dlq` — 1 partisi, 1 replica, retensi 14 hari; pesan gagal
    validasi JSON/schema, dengan header `error`, `source`, `failed_at`,
    `src_partition`, `src_offset`.
- **Producer** (`stream/src/firms_stream.py`): Python `confluent-kafka`,
  idempotent producer (`enable.idempotence`, `acks=all`, `retries=5`), spool
  JSONL lokal sebagai WAL sebelum publish; state dedup polling
  `firms_seen.json`.
- **Consumer** (`stream/src/consumer.py`): group `bronze-firms`, manual commit
  (`enable.auto.commit=false`), offset di-commit setelah objek Bronze tertulis
  (at-least-once); micro-batch per sumber/partisi/jam; retry tulis Bronze;
  DLQ untuk payload rusak; allowed lateness 6 jam dengan watermark per sumber.
- **Delivery semantics: at-least-once.** Duplikat setelah crash/replay
  diselesaikan secara resmi di Silver melalui dedup `event_id` (`row_number()`
  dengan prioritas sumber), bukan exactly-once.
- **Acknowledgement & partisi:** key `event_id` menentukan partisi; producer
  menunggu ack semua replica (`acks=all`); offset commit hanya setelah
  `put_bytes`/sink berhasil atau pesan tercatat ke DLQ.

## Alternatives

- **Apache Kafka + ZooKeeper/KRaft**: berat untuk 1 host/laptop; Redpanda
  kompatibel API Kafka tanpa ZooKeeper dan lebih ringan.
- **RabbitMQ**: semantics queue/ack berbeda, tidak sepadan untuk replay
  offset-based dan retensi event; tidak dipilih.
- **Exactly-once end-to-end**: tidak dapat dijamin saat sink object storage
  (Garage/S3) tanpa transaksi lintas sistem; dedup downstream lebih jujur dan
  murah.
- **Kafka Connect S3 sink**: aturan DLQ, watermark, dan commit menjadi
  konfigurasi kotak hitam; sulit dipertanggungjawabkan pada demo.
- **Spark/Flink Structured Streaming**: terlalu berat untuk beban hotspot
  kecil dan host 16 GB.

## Consequences

- Consumer boleh restart kapan saja; paling buruk objek Bronze duplikat, tidak
  kehilangan data yang sudah di-commit.
- Key objek Bronze memuat rentang offset sehingga retry offset sama menulis key
  yang sama (idempoten pada sink); duplikat antar-replay diselesaikan di Silver.
- Pesan rusak tidak menghentikan pipeline: masuk DLQ dan memicu alert; offset
  tetap di-commit agar tidak looping.
- Replay tersedia dari spool producer (`stream/src/replay_spool.py`), dari topik
  selama retensi, dan dari DLQ yang sudah diperbaiki (`stream/src/replay_dlq.py`).
- Kekurangan yang diakui: single broker (tidak HA), tanpa TLS/auth broker pada
  jaringan internal demo, dan offset/state broker tidak di-backup penuh—cukup
  dibuat ulang `redpanda-init` + replay spool/Bronze.

## Bukti

- `docs/streaming-policy.md`, `evidence/F-04-streaming.md`,
  `evidence/F-05-late-dlq.md`.
- Uji topik terisolasi dengan salinan event asli: consumer otomatis, restart
  backlog lag 3→0, late drop metric, out-of-order accepted, malformed → DLQ,
  replay manual + script (`evidence/artifacts/f04-*`, `f05-*`).
- Integration test `tests/integration/test_garage_bronze.py` PASS; 590 unit
  test/66 berkas lulus (Paket E).
