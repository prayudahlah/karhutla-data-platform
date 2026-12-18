# Audit Terkini — Karhutla Data Platform

Terakhir diperbarui: **2026-12-19 05:15 WIB** (Audit #3 ? Paket A: observability & alerting selesai)

Acuan: `docs/panduan-uas.md`, `Ketentuan_TBP_Advanced_Data_Platform.md`, `Checklist (2).xlsx`, `docs/rencana-lanjutan.md`.

## Status P0 (selesai 18 Des 2026)

| Kode | Item | Status | Bukti / verifikasi |
|---|---|---|---|
| P0-1 | Prefect scheduled flow berjalan lagi | ✅ Selesai | Worker host Windows via Task Scheduler (`scripts/run_worker.ps1`, API `:4200`); container worker dinonaktifkan di lokal (`profiles: [container-worker]`) karena katalog Iceberg SQLite menyimpan path drive Windows. 6 deployment `READY` dengan working directory `E:\karhutla-data-platform`; `gold-daily` dan `ml-inference-daily` Completed via deployment (lihat `evidence/artifacts/p0-verification-20261218.json`). `PREFECT_SERVER_DATABASE_TIMEOUT=60` ditambahkan. |
| P0-2 | Metrik job Prefect terbaca Prometheus | ✅ Selesai | Root cause: file `.prom` ditulis CRLF dari Windows sehingga textfile collector node-exporter error. `record_job_metrics` sekarang menulis LF; `prefect_job_status`, `prefect_job_duration_seconds`, `prefect_job_rows`, `prefect_model_info` tampil di Prometheus (`exported_job` = nama job). |
| P0-3 | Snapshot serving segar & prediksi terbaru | ✅ Selesai | Gold dipublish ulang + inferensi 2026-11-29 (190 same-day + 3.524 D-D+2) + sync Postgres. `/health`: `latest_date=2026-11-29`, `iceberg.stale=false`, `predictions.rows=8430`, `predictions.latest_date=2026-11-29`, `predictions.stale=false`. |
| P0-4 | Panel prediksi dashboard diperbaiki | ✅ Selesai | `limit=5000` → `1000` di React & legacy; KPI memakai `total`/`tier_counts`; catatan “Menampilkan 1.000 dari … sel teratas”; asset dibangun ulang (`?v=20261218a`). |
| P0-5 | Perubahan di-commit & di-push | ✅ Selesai | Commit baseline P0/P1 + commit P0 18 Des; push ke `origin/dev`. |
| P0-6 | Jadwal Windows terpasang & diuji | ✅ Selesai | Task `Karhutla Backup`, `Karhutla Prefect Worker`, `Karhutla Gold Daily`, `Karhutla Gold Maintenance` terpasang; autostart worker ditulis; task Backup dijalankan manual sukses (`backups/20261218T055940Z`, 1.463 objek Garage, 674.993.303 byte, MLflow 1 file). |

## Status requirement (ringkas, per 18 Des 2026)

- F-01 Sebagian (healthcheck/resource limit/redeploy bersih belum)
- F-02 Sebagian (scheduler sudah jalan; bukti retry gagal & idempotensi raw perlu dilengkapi)
- F-03 Sebagian (Silver incremental & policy merge belum)
- F-04/F-05 Sebagian (bukti restart pending, lag/throughput, late data, replay DLQ belum)
- F-06 Sebagian (scar Okt–Nov belum tersedia)
- F-07 Selesai dengan catatan
- F-08 Selesai dengan catatan
- F-09 Sebagian (lineage per-run lengkap belum)
- F-10 Selesai dengan catatan
- F-11 Sebagian (registry MLflow kosong, run lokal belum sinkron)
- F-12 Selesai dengan catatan (prediksi lokal terbaru 2026-11-29)
- F-13 Sebagian (bug panel prediksi sudah diperbaiki; bukti walkthrough & rekonsiliasi 2 rentang perlu disimpan)
- F-14 Selesai (metrik job/error/model version, structured log JSON, tracing error inference + API via `run_id`/`X-Run-ID`, Loki+Alloy host worker, dashboard Grafana)
- F-15 Selesai (Alert A/B/C diuji end-to-end trigger -> Alertmanager -> Telegram -> clear/resolved; timeline + runbook diperbarui)
- F-16 Sebagian (access matrix/risk register/riwayat Git belum)
- F-17 Sebagian (backup & restore OK; uji restart + timeline belum)
- F-18 Sebagian (artefak coverage belum disimpan)
- F-19 Sebagian (p50/p95 stream & analisis bottleneck belum)
- F-20 Sebagian (dokumen/ADR/spreadsheet/video masih perlu sinkron)

## Langkah berikutnya (P1)

1. Bukti end-to-end Alert A/B/C + delivery Telegram + resolved.
2. Tracing satu error via `run_id` JSON log → Loki → Prefect; simpan contoh.
3. F-02/F-03: retry gagal sukses, policy merge FIRMS, Silver incremental.
4. F-04/F-05: restart pending, lag/throughput, late data, replay DLQ.
5. F-01/F-18/F-19: healthcheck & resource limit, coverage artifact, benchmark stream p50/p95 + analisis.
6. F-09/F-11/F-17: lineage lengkap, sinkron MLflow registry, uji restart komponen.
7. P2: sinkronkan laporan/demo/README/evidence/ADR dan `Checklist (2).xlsx`.

## Update 18 Des 2026 — Mirror Gold/ML ke Garage (selesai)

| Item | Status | Bukti / verifikasi |
|---|---|---|
| Iceberg Gold real di Garage | ✅ | `s3://lakehouse/gold/iceberg` — 208 objek, 12.643.304 byte; 4 tabel (317.160 / 3.420 / 68 / 8.430 baris); parity `ok` lewat `garage_sync verify` (122,8 dtk). Artefak: `evidence/artifacts/gold-garage-verify-20261218.json` |
| Parquet Gold + fitur ML di Garage | ✅ | `gold/published/` — 582 file, 40.940.164 byte (termasuk `hotspot_cell_day`, `ml_feature_cell_day`, `ml_feature_province_day`) |
| Artefak model/ML di Garage | ✅ | `gold/models/` 404 file (93.498.985 byte), `gold/splits/` 1 file, `gold/manifests/` 1 file |
| Bersihkan artefak tes `garage_test_*` | ✅ | `gold/iceberg/` di-reset `--clean`; 0 objek `garage_test_*`; integration test sekarang menghapus prefix S3-nya di `finally` |
| Sinkronisasi otomatis ke depan | ✅ | `flows/batch_daily.py` & `flows/ml_inference.py` memanggil sync Garage; skip publish Iceberg bila `publish_state.json` lokal == mirror; task `gold-sync-garage`, `gold-verify-garage`, `ml-sync-garage` |
| Ringkasan bukti | ✅ | `evidence/artifacts/gold-garage-sync-20261218.json` |

## Update 19 Des 2026 ? Paket A (F-14 & F-15) selesai

| Item | Status | Bukti / verifikasi |
|---|---|---|
| F-14 metrics & structured log | ? | Metrik `prefect_job_*` + `prefect_job_error_rows` + `prefect_model_info` tampil; log JSON API/producer/consumer/flow/worker host; error inference `trace-f14-alert-a-20261219` + error API `trace-api-f14-20261219` terlacak; dashboard Grafana Overview diperbarui; `evidence/F-14-observability.md` + artefak `f14-*` |
| F-15 tiga alert | ? | Alert A (flow gagal) firing 21:32:28Z, delivery Telegram total 4?5, resolved setelah recovery total 5?6; Alert B (polling metric test) firing 21:49:13Z, total 6?7, resolved total 7?8; Alert C (memory >93% via container uji) firing 22:05:58Z, total 8?9, clear setelah container dihentikan (verified 22:06:55Z), resolved Telegram total 9?10 (teramati 22:13:31Z); `failed_total=0`; `evidence/F-15-alerts.md` + timeline A/B/C |
| Tes/validasi | ? | `pytest tests/unit -q` exit 0; `ruff` bersih; `docs-check` 9/9; `promtool check rules` 5 valid; Compose valid |

## Catatan operasional

- Data lokal terbaru yang tersedia: **2026-11-29** (silver FIRMS s.d. 2026-11-29, Open-Meteo s.d. 2026-11-30).
- Worker Prefect lokal = host Windows (Task Scheduler); jangan aktifkan container worker bersamaan tanpa migrasi path katalog Iceberg.
- API lokal `:8010` memakai `AUTH_REQUIRED=false` dari `compose/local.override.yml` (khusus pengembangan); akses publik lewat Caddy/Authelia.
