# Audit Terkini — Karhutla Data Platform

Terakhir diperbarui: **2026-12-19 08:40 WIB** (Audit #5 ? Paket C: F-01 & F-16 selesai)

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

## Status requirement (ringkas, per 19 Des 2026)

- F-01 Selesai (healthcheck seluruh long-running service atau exemption terdokumentasi, resource limit seluruh service long-running (20 aktif profil lokal + `prefect-worker` container; `redpanda-init` one-shot), port host lokal loopback, topologi/inventory, clean-clone deploy + restart persistence data identik; VM produksi belum)
- F-02 Selesai (3 run Prefect auto_scheduled Completed; idempotensi raw Open-Meteo 4 data + 1 manifest tetap 5 objek pada dua run; kegagalan Garage → Failed lalu retry sukses; perbaikan overwrite manifest)
- F-03 Selesai (policy merge FIRMS SP > non-NRT > NRT; Silver incremental per tanggal setara output dbt pada 3 dataset; backfill FIRMS Nov dua kali skip 18/18 tanpa objek ganda; blocker scar Okt–Nov dicatat di F-06)
- F-04/F-05 Selesai (uji topik terisolasi dengan salinan event asli: consumer otomatis, restart backlog lag 3→0, late dropped metric, out-of-order accepted, malformed → DLQ, replay manual + `stream/src/replay_dlq.py`; bug `msg.offset` pada cabang late/DLQ ditemukan dan diperbaiki)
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
- F-16 Selesai (access matrix + require_user seluruh router data, 35 test auth/access/config, audit log run_id, config/secret audit 0 temuan tracked, port loopback, socket proxy read-only, risk register + threat checklist; riwayat Git lama dicatat tanpa rewrite)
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

## Update 19 Des 2026 — Paket B (F-02, F-03, F-04, F-05 selesai)

| Item | Status | Bukti / verifikasi |
|---|---|---|
| F-02 penjadwalan otomatis & idempotensi/retry | ✅ Selesai | Tiga deployment Prefect (`open-meteo-bronze-daily`, `gold-daily`, `ml-inference-daily`) `auto_scheduled=true` & `Completed` (expected 19:00/20:00/21:00Z, start 21:06Z) → `evidence/artifacts/f02-scheduled-runs-20261219.json`. Dua run Open-Meteo `run_id=20261219T000000Z-f02idem` (`--limit 2`, prefix uji terisolasi) exit 0, total objek tetap 5 (4 data + 1 manifest), 288 record/run → `f02-raw-idempotency-20261219.json`. Attempt 1 Garage mati (`127.0.0.1:1`) exit !=0 `Failed` ConnectTimeout; attempt 2 dependency pulih exit 0 `Completed` 2 objek/144 record → `f02-failure-retry-20261219.json`. Bug manifest `ObjectAlreadyExistsError` pada rerun `run_id` sama diperbaiki (`overwrite=True` di ingest Open-Meteo/FIRMS) + unit test. `evidence/F-02-openmeteo-bronze.md` diperbarui. |
| F-03 merge policy & Silver incremental/backfill | ✅ Selesai | Policy merge FIRMS `*_SP` rank 0 > non-NRT rank 1 > `*_NRT` rank 2, tie-break `ingested_at desc nulls last`, `source_file desc` di macro `dbt/macros/firms_source_priority.sql`, `dbt/models/silver/firms_hotspot.sql`, dan `src/batch/silver/incremental.py`; dokumen `docs/transform-policy.md`; `dbt compile --select firms_hotspot` sukses; `dbt build --select firms_hotspot` (root output sementara, 90 partisi) `PASS=5 ERROR=0`. Silver incremental per partisi tanggal (atomic replace + state fingerprint + `--changed-only`) setara output dbt: FIRMS 2026-11-29 844=844, Open-Meteo weather 2026-10-31 646=646, air quality 2026-11-30 646=646, `EXCEPT ALL` 0/0, sentinel partisi lain utuh, changed-only skip 3 → `f03-silver-incremental-20261219.json`; 3 unit test `test_silver_incremental.py`. Backfill FIRMS Nov dua kali `run_id=20261219T000200Z-f03backfill` exit 0, 18/18 window skipped, 0 written/failed, manifest sama → `f03-backfill-idempotency-20261219.json`. `evidence/F-03-backfill.md` diperbarui. Scar Okt–Nov tetap blocker F-06 (retrain ditahan). |
| F-04 & F-05 streaming | ✅ Selesai | Uji terisolasi topik `firms.hotspot.test`/`.dlq` + group `pkgb-test-20261219` dengan salinan event asli spool: consumer otomatis committed event pertama (consumed 1, lag 0); stop → 3 event pending, lag 3 (offset 1/4), Bronze tetap 1; restart → lag 0, commit 3 event, Bronze 3 file. Topik produksi `firms.hotspot.raw` 3 partisi retensi 7 hari, DLQ 1 partisi 14 hari; group produksi `bronze-firms` Stable dan lag 0; CSV/SVG Prometheus `f04-prometheus-lag-throughput-20261219.csv` & `f04-lag-throughput-20261219.svg`. Late 10:00Z (watermark 20:08Z) ditolak (`firms_late_dropped_total{source="MODIS_NRT"}=1`), out-of-order 18:30Z accepted & watermark tetap; malformed tanpa `acq_ts_utc` → DLQ header `error=field wajib kosong: acq_ts_utc`; repaired replay masuk Bronze; script baru `stream/src/replay_dlq.py` dry-run/real seen2 valid1 invalid1 replayed0/1, 1 valid masuk Bronze; dedup data nyata normalized 1.067.504 → 1.064.494 unik = 1.064.494 Silver published (3.010 duplikat). Bug `msg.offset` tanpa `()` pada cabang commit late/DLQ menyebabkan `TypeError`; diperbaiki via `BatchBuffer.mark_offset` + 5 test `test_stream_consumer_policy.py`, image consumer dibangun ulang & production diredeploy, uji diulang lulus. Bukti `evidence/F-04-streaming.md`, `evidence/F-05-late-dlq.md`, `f04-*`, `f05-*`; `docs/streaming-policy.md` & `stream/README.md` diperbarui. |
| Validasi & kebersihan | ? | `pytest tests/unit -q --disable-warnings` exit 0 (573 test function / 61 berkas, termasuk `test_silver_incremental.py`, `test_stream_consumer_policy.py`, `test_openmeteo_ingest.py`); `ruff check .` bersih; `docs-check` 9/9; `dbt build --select firms_hotspot` (root output sementara, 90 partisi) `PASS=5 ERROR=0`; Compose `config --quiet` valid; topik/container/prefix uji dibersihkan setelah artefak disimpan; prod consumer healthy (`bronze-firms` lag 0). |


## Update 19 Des 2026 ? Paket C (F-01, F-16 selesai)

| Item | Status | Bukti / verifikasi |
|---|---|---|
| F-01 deployment hardening & clean-clone deploy | ? Selesai | Healthcheck ditambahkan ke Prometheus, Alertmanager, node-exporter, docker-socket-proxy, Alloy, Redpanda Console, Prefect Services, Prefect Worker container, Garage WebUI; healthcheck lama dipertahankan; exemption terdokumentasi: Loki (image tanpa shell/wget; probe `/ready`), `redpanda-init` (one-shot). `mem_limit`/`cpus` diterapkan ke seluruh service long-running (20 aktif profil lokal + `prefect-worker` container; `redpanda-init` one-shot); semua port host lokal bind `127.0.0.1`; topology+inventory di `docs/topology.md` & `docs/runbooks/deploy.md`; helper `scripts/verify_deploy.py`. Clean clone `origin/dev` commit `f6a1b98` (setelah provisioning `.env`, `users.yml`, `garage.toml` gitignored dari secret store + render config + restore data host) berhasil `up -d --build`; `verify_deploy` `ok=true`; snapshot kunci identik sebelum/sesudah deploy (`baseline_equals_after_deploy=true`), setelah restart `postgres/garage/redpanda/api/prefect-server/prefect-services/mlflow` (`baseline_equals_after_restart=true`), dan setelah main stack dipulihkan (`baseline_equals_post_restore=true`): API row counts/snapshot, Garage 2.699 objek/823.071.166 byte, Postgres 4 tabel, 6 deployment Prefect, MLflow experiments. Attempt 1 gagal karena `garage.toml` gitignored belum ada (Docker membuat direktori di bind mount) ? runbook diperbarui, attempt 2 sukses. Artefak `f01-*`, laporan `evidence/F-01-deployment.md`. |
| F-16 keamanan, access matrix, audit | ? Selesai | Seluruh router data JSON (`/hotspots`, `/frp`, `/burn-scar`, `/weather`, `/air-quality`, `/cells`, `/meta`, `/predictions`) kini memakai `require_user`; `/admin` admin-only, `/ops/status` operator/admin; `tests/unit/test_access_matrix.py` + `test_serving_auth.py` + `test_compose_hardening.py` = **35 passed** (401/403/200 + audit log). Audit log `/admin`, `/ops`, `/predictions` kini mencatat `run_id` (perbaikan `request.state.run_id` di `request_log.py` + fallback header di `audit.py`); sample 5 record `f16-audit-log-sample-20261219.jsonl`. Config audit: 556 tracked files, tidak ada secret ter-track, fallback secret scan 0 temuan (gitleaks CI job `secrets`; host lokal tanpa gitleaks), semua port host lokal loopback, socket proxy `:ro` `POST=0`. Access matrix `docs/access-matrix.md`; risk register 14 risiko; threat checklist 15 kontrol; `docs/security.md` diperbarui; rendering config `render_authelia.py`/`render_alertmanager.py` kini memuat `.env` root otomatis. Residual dicatat: hash demo di 3 commit Git lama sudah dirotasi dan tidak ditulis ulang tanpa persetujuan pemilik; operator read-only; `latest` tags; VM produksi belum. |
| Validasi & kebersihan | ? | `pytest tests/unit -q --disable-warnings` exit 0 (583 test function / 63 berkas); `pytest` F-16 terkait (`test_access_matrix.py`, `test_serving_auth.py`, `test_compose_hardening.py`) 35 passed; `ruff check .` bersih; `scripts/check_docs_numbers.py` 9/9; `docker compose ... config --quiet` valid; clean clone + restart + restore main stack terverifikasi `verify_deploy` ok; 14 named volume persisten utuh; clone temp & `.env` salinan dihapus; API health fresh, group `bronze-firms` Stable lag 0, task `Karhutla Prefect Worker` Running. |

## Catatan operasional

- Data lokal terbaru yang tersedia: **2026-11-29** (silver FIRMS s.d. 2026-11-29, Open-Meteo s.d. 2026-11-30).
- Topik/container/prefix uji Paket B (`firms.hotspot.test`, `bronze/_pkgb_test/...`) dibersihkan setelah artefak bukti disimpan; group uji kosong `pkgb-test-20261219` masih tercatat di coordinator Redpanda (offset committed, tidak dipakai produksi). Data produksi tidak diubah selain redeploy consumer untuk perbaikan bug offset.
- Worker Prefect lokal = host Windows (Task Scheduler); jangan aktifkan container worker bersamaan tanpa migrasi path katalog Iceberg.
- API lokal `:8010` memakai `AUTH_REQUIRED=false` dari `compose/local.override.yml` (khusus pengembangan); akses publik lewat Caddy/Authelia.
