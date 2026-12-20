# F-04 — Stream Processing: Consumer Otomatis, Restart Backlog, Lag/Throughput

Tanggal verifikasi: 2026-12-19 (UTC 2026-12-18 23:xx)
Environment: Windows, Docker Desktop, Redpanda `v26.2.7`, image consumer
`karhutla/firms-consumer:local` (dibangun ulang dari source commit kerja Paket B).

## Implementasi

- Producer FIRMS: `stream/src/firms_stream.py` (event `schema_version=1`, `event_id`,
  `acq_ts_utc` sebagai event time, `ingested_at` sebagai processing time, key Kafka =
  `event_id`, spool lokal sebagai WAL, alert Telegram).
- Topic produksi (lihat `evidence/artifacts/f04-topics-config-20261219.txt`):
  - `firms.hotspot.raw`: 3 partisi, 1 replica, retensi 7 hari.
  - `firms.hotspot.dlq`: 1 partisi, 1 replica, retensi 14 hari.
- Consumer: `stream/src/consumer.py` (`enable.auto.commit=false`,
  `auto.offset.reset=earliest`, commit manual setelah objek Bronze tertulis, retry tulis
  Bronze, flush berbasis `CONSUMER_FLUSH_SECONDS`/`CONSUMER_MAX_EVENTS`).
- Metrik Prometheus consumer (`:9102/metrics`): `firms_events_consumed_total`,
  `firms_bronze_batches_total`, `firms_consumer_lag`, `firms_dlq_messages_total`,
  `firms_late_dropped_total`.
- Producer & consumer dimonitor Prometheus; dashboard/alert sudah diverifikasi pada
  Paket A (F-14/F-15).

## Bukti consumer otomatis dan restart saat backlog pending

Uji end-to-end memakai **topik/group terisolasi** (`firms.hotspot.test`,
`firms.hotspot.test.dlq`, group `pkgb-test-20261219`) dan **salinan event asli** dari
spool `stream/data/spool/firms/**.jsonl.sent` (bukan data sintetis). Sink lokal
`/tmp/testdata` di-bind ke `data/batch/_pkgb_test_data` agar file Bronze bisa diperiksa.

| Langkah | Aksi | Bukti | Hasil |
|---|---|---|---|
| 1 | Consumer test start; producer mengirim 1 event asli (`2e91bbaf...`, `MODIS_NRT`, `2026-12-18T20:04:00Z`) ke `firms.hotspot.test` tanpa trigger manual | Log `logs/f04-test-consumer-initial.log`: `+ .../part-p0-000000000000-000000000000.jsonl (1 event)`, `commit 1 partisi \| 1 event tertulis` | `firms_events_consumed_total=1`, `firms_bronze_batches_total=1`, `firms_consumer_lag=0`; Bronze 1 file |
| 2 | Consumer dihentikan (`docker stop`), lalu 3 event asli diproduksi (`c356b055...`, `01016f77...`, `bb71468b...`) | `rpk group describe pkgb-test-20261219` (`logs/f04-lag-before-restart.txt`): `STATE Empty`, `MEMBERS 0`, `TOTAL-LAG 3`, offset `CURRENT 1`, `LOG-END 4`; Bronze tetap 1 file | Backlog pending terlihat: lag=3, belum ada event ditulis |
| 3 | Consumer di-restart (`docker start`) | Log `logs/f04-consumer-restart.log`: run_id baru, `+ ...part-p0-000000000001-000000000002.jsonl (2 event)`, `+ ...part-p0-000000000003-000000000003.jsonl (1 event)`, `commit 1 partisi \| 3 event tertulis`; `rpk group describe` (`logs/f04-lag-after-restart.txt`): `STATE Stable`, `MEMBERS 1`, `TOTAL-LAG 0`, offset `CURRENT 4`, `LOG-END 4` | Lag 3 → 0 tanpa trigger manual; Bronze 1 → 3 file; metrik setelah restart `consumed=3`, `batches=2`, `lag=0` (counter proses reset saat restart) |

Catatan jujur: counter Prometheus proses consumer reset ke 0 saat container restart,
sehingga bukti drain membaca log commit + offset group + jumlah file Bronze, bukan hanya
counter kumulatif.

## Topik, partisi, dan konfigurasi

- Konfigurasi topik produksi tersimpan di
  `evidence/artifacts/f04-topics-config-20261219.txt` (buatan `rpk topic list -d`):
  `firms.hotspot.raw` 3 partisi, `firms.hotspot.dlq` 1 partisi; topik uji
  `firms.hotspot.test` dan `firms.hotspot.test.dlq` 1 partisi (dibersihkan setelah uji).
- Snapshot produksi (`logs/f04-production-*.txt`):
  container `karhutla-firms-consumer` healthy, group `bronze-firms` `Stable`,
  `TOTAL-LAG 0` pada offset `6439/6248/6241` untuk tiga partisi, metrik
  `firms_consumer_lag=0`, `firms_dlq_messages_total=0`.

## Grafik/CSV lag-throughput

Diambil dari Prometheus (`query_range`, step 60 detik, jendela 6 jam):

- CSV: `evidence/artifacts/f04-prometheus-lag-throughput-20261219.csv`
  (kolom `metric`, `labels`, `timestamp`, `iso_time`, `value`; berisi 5 seri yang
  tersedia saat query: `firms_events_produced_total`, `firms_events_consumed_total`,
  `firms_bronze_batches_total`, `firms_consumer_lag`, `firms_dlq_messages_total`;
  query `firms_late_dropped_total` juga dijalankan tetapi belum ada seri di produksi
  karena belum ada event late — buktinya ada di F-05 topik terisolasi).
- Grafik SVG: `evidence/artifacts/f04-lag-throughput-20261219.svg`
  (panel throughput kumulatif + panel consumer lag; anotasi reset counter saat redeploy
  consumer 2026-12-18T23:42Z/23:48Z untuk memuat perbaikan bug offset late/DLQ).

## Bukti terstruktur & reproduksi

- Ringkasan JSON: `evidence/artifacts/f04-streaming-20261219.json`.
- Uji ulang manual (topik uji terpisah, jangan pakai topik produksi):
  1. buat topik uji 1 partisi, jalankan consumer dengan env `REDPANDA_TOPIC`,
     `REDPANDA_DLQ_TOPIC`, `CONSUMER_GROUP`, `BRONZE_SINK=local`, `DATA_DIR=/tmp/testdata`;
  2. kirim event asli dari spool ke topik uji, cek log + file Bronze + `/metrics`;
  3. stop consumer, kirim 3 event, cek `rpk group describe` (lag=3), start consumer,
     cek lag=0 dan log commit.
- Log mentah lokal berada di `logs/` (gitignored); kutipan terstruktur & metrik sudah disematkan di `evidence/artifacts/f04-streaming-20261219.json` agar bukti tetap ada di repo.
- Catatan: bug pemanggilan `msg.offset` pada cabang commit late/DLQ ditemukan saat uji
  F-05; jalur normal F-04 tidak terpengaruh, image consumer kemudian dibangun ulang dan
  production diredeploy dengan perbaikan + test regresi.
- Validasi kode: `pytest -q tests/unit/test_stream_consumer_policy.py` lulus;
  `ruff check stream/src` bersih.
