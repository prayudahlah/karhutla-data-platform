# Daftar Kontribusi Anggota — Kelompok 8

> **Catatan:** isi kolom `Nama Anggota` dengan nama sebenarnya sebelum submit.
> Tabel ini menunjukkan komponen utama yang dapat dijelaskan masing-masing
> anggota saat demo/UAS; satu anggota boleh memiliki lebih dari satu komponen
> dan komponen boleh dikerjakan bersama. Bukti pendukung tiap komponen ada di
> `evidence/README.md` dan `docs/pemetaan-spesifikasi.md`.

| No | Nama Anggota | Peran/komponen utama | Bukti & bagian yang dikuasai | Penjelasan saat demo |
|---:|---|---|---|---|
| 1 | _(isi nama)_ | Data ingestion batch/stream & object storage | `evidence/F-02-openmeteo-bronze.md`, `F-03-backfill.md`, `F-04-streaming.md`, `F-05-late-dlq.md`, `docs/streaming-policy.md`, `docs/transform-policy.md` | Menjelaskan producer FIRMS→Redpanda→consumer→Garage, Prefect scheduled ingestion, idempotensi raw, retry/backfill, DLQ/replay, policy merge FIRMS |
| 2 | _(isi nama)_ | Transformasi Silver/Gold, DQ gate, Iceberg & lineage | `evidence/F-03-backfill.md`, `F-07-iceberg.md`, `F-08-dq.md`, `F-09-lineage.md`, `docs/data-dictionary.md`, `docs/data-contracts/` | Menjelaskan normalisasi/dedup, DQ gate + quarantine, dbt/DuckDB, Iceberg canonical + parity, katalog/metadata/lineage `run_id` |
| 3 | _(isi nama)_ | Machine learning, MLflow, inference & evaluasi | `evidence/F-11-mlflow.md`, `F-12-predictions.md`, `docs/ml-experiment-log.md`, `experiments/registry.yaml`, `docs/benchmark.md` | Menjelaskan split temporal/spasial, baseline LR vs LightGBM, MLflow artifacts/tags/Model Registry, inference batch, prediksi `input_record_id`/status, caveat `seen` test & F-06 |
| 4 | _(isi nama)_ | Serving API, database mart, dashboard & rekonsiliasi | `evidence/F-10-serving.md`, `F-13-dashboard.md`, `F-18-tests.md`, `docs/serving.md`, `docs/api-examples`/`sql/gold/` | Menjelaskan Postgres mart, `sync_marts`, FastAPI read-only + OpenAPI, dashboard React/portal, rekonsiliasi API vs SQL, test unit/integration & coverage |
| 5 | _(isi nama)_ | Observability, alert, dan runbook operasional | `evidence/F-14-observability.md`, `F-15-alerts.md`, `docs/runbooks/alert.md`, `docs/runbooks/logs.md`, `infra/prometheus/`, `infra/grafana/`, `infra/alloy/` | Menjelaskan metrik Prometheus, structured log JSON + `run_id`, Loki/Alloy/Grafana, alert A/B/C end-to-end, timeline trigger→Telegram→resolved, runbook alert |
| 6 | _(isi nama)_ | Deployment, keamanan/audit, recovery/backup | `evidence/F-01-deployment.md`, `F-16-security.md`, `F-17-recovery.md`, `docs/topology.md`, `docs/access-matrix.md`, `docs/risk-register.md`, `docs/threat-checklist.md`, `docs/runbooks/deploy.md`, `recovery.md`, `docs/TESTING.md` | Menjelaskan Compose hardening/healthcheck/resource limit/loopback, clean-clone deploy & restart persistence, Authelia/Caddy + role & audit, config/secret audit, backup/restore + failure timeline, test coverage/CI |
| 7 | _(isi nama)_ | Dokumentasi, presentasi, demo, evidence table, koordinasi | `docs/final-report.md`, `docs/demo.md`, `docs/slides-karhutla.pptx`, `docs/demo-karhutla-20261219.mp4`, `docs/pemetaan-spesifikasi.md`, `evidence/README.md`, `Checklist (2).xlsx` | Menjelaskan pemetaan F-01–F-20 ke bukti, struktur laporan/PPT/demo, batasan jujur (F-06/VM/backup/git history), cara menjalankan ulang bukti & test |

## Pembagian penjelasan minimum saat UAS

| Area | Penanggung jawab (isi nama) | File kunci |
|---|---|---|
| Arsitektur, deployment, isolasi service | _(isi nama)_ | `docs/topology.md`, `docs/architecture.md`, `evidence/F-01-deployment.md` |
| Batch, stream, event-time/dedup/DLQ | _(isi nama)_ | `evidence/F-02`–`F-05`, `docs/streaming-policy.md`, `docs/transform-policy.md` |
| Medallion, DQ, Iceberg, metadata/lineage | _(isi nama)_ | `evidence/F-06`–`F-09`, `docs/data-dictionary.md`, `docs/data-contracts/` |
| Serving, dashboard, SQL/OpenAPI | _(isi nama)_ | `evidence/F-10`, `F-13`, `docs/serving.md` |
| ML, MLflow, inference, benchmark | _(isi nama)_ | `evidence/F-11`, `F-12`, `F-19`, `docs/ml-experiment-log.md`, `docs/benchmark.md` |
| Observability, alert, security, recovery, testing | _(isi nama)_ | `evidence/F-14`–`F-18`, `docs/runbooks/`, `docs/access-matrix.md` |

**Contoh cara mengisi:** ganti setiap `_(isi nama)_` dengan nama anggota; bila
kelompok terdiri dari 4–5 orang, gabungkan baris yang sesuai (misalnya satu
anggota memegang data engineering + governance, anggota lain menjalankan
sementara demo dan menjawab pertanyaan silang). Setiap anggota harus bisa
menjelaskan minimal satu komponen beserta bukti path dan perintah
reproduksinya.
