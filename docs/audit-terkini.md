# Audit Terkini — Karhutla Data Platform

Terakhir diperbarui: **2026-12-19 09:45 WIB** (Audit #6 ? Paket D: F-09, F-11, F-17 selesai)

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
- F-09 Selesai (rantai lineage nyata Bronze?Silver?Gold?Consumer dengan run_id cocok manifest/katalog; lineage.json memuat 18 event; metadata owner/schema/classification/retention/refresh/location/consumers lengkap untuk 4 Gold + 4 raw)
- F-10 Selesai dengan catatan
- F-11 Selesai (MLflow server memuat 2 run temporal sinkron: lr-t3-c10 vs lgbm-t3-vif, test set sama 5.302/635, PR-AUC 0,6311 vs 0,7156; code/dataset/model version + artifacts + Model Registry v1 READY; bug artifact serving MLflow diperbaiki)
- F-12 Selesai dengan catatan (prediksi lokal terbaru 2026-11-29)
- F-13 Sebagian (bug panel prediksi sudah diperbaiki; bukti walkthrough & rekonsiliasi 2 rentang perlu disimpan)
- F-14 Selesai (metrik job/error/model version, structured log JSON, tracing error inference + API via `run_id`/`X-Run-ID`, Loki+Alloy host worker, dashboard Grafana)
- F-15 Selesai (Alert A/B/C diuji end-to-end trigger -> Alertmanager -> Telegram -> clear/resolved; timeline + runbook diperbarui)
- F-16 Selesai (access matrix + require_user seluruh router data, 35 test auth/access/config, audit log run_id, config/secret audit 0 temuan tracked, port loopback, socket proxy read-only, risk register + threat checklist; riwayat Git lama dicatat tanpa rewrite)
- F-17 Selesai (backup segar 20261219T022547Z + checksum; restore Postgres/Iceberg RTO 33,64 dtk ok, Garage 2.704 objek verified, MLflow 40 file verified, failure/recovery API 12,73 dtk; cleanup; recovery runbook)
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


## Update 19 Des 2026 ? Paket D (F-09, F-11, F-17 selesai)

| Item | Status | Bukti / verifikasi |
|---|---|---|
| F-09 metadata, ownership, lineage | ? Selesai | Event lineage nyata `lineage/events.jsonl`: rantai sukses Bronze `bronze.open_meteo.ingest` (`20261218T210607Z-e2f2e8ea`, manifest backfill `20261129T103420Z-673a6c68`) ? Silver `silver.open_meteo.normalize` (`f09-silver-openmeteo-20261219b`, 260 objek backfill, weather 82.992 baris, air quality 106.032 baris) ? Gold `gold.daily` (`65f8ce7e-fbfc-4884-928d-c462c54c738d`) ? Consumer `ml.inference` (`2026-11-29`); `all_checks_passed=true` dan catalog run_id cocok. `src/batch/gold/catalog.py` + `docs/data-contracts/*.yml` menambah `refresh_schedule`; `lineage.json` memuat 18 event + 13 node/13 edge; 4 `metadata/datasets/*.yaml` diseragamkan (owner `Kelompok 8 - Batch`, status, schema, classification, retention, refresh_schedule, location, consumers, lineage, owner_contact). `tests/unit/test_metadata.py` (2) + `test_gold_catalog.py` (+2) + `test_lineage.py` lulus. Bukti `evidence/F-09-lineage.md`, `f09-lineage-chain-20261219.json`, `f09-catalog-metadata-20261219.json`, `f09-lineage-events-excerpt.jsonl`. |
| F-11 MLflow, eksperimen, versioning | ? Selesai | `scripts/sync_mlflow_experiments.py` idempotent (tag `source_local_run_id`) menyinkronkan 2 run lokal ke MLflow `:15000` experiment `karhutla-hotspot-risk`: `lr-t3-c10` (`079fa8dce45440efa55f3730bbd0f9ab`) & `lgbm-t3-vif` (`02f8b87edbe04912827146dd42448b4a`), keduanya FINISHED, 5 artifact di `mlflow-artifacts:/1/<run>/...`; tag `code_version=79e891d1...`, `dataset_version` (label_fingerprint+manifest_hash+rule+horizon+grid), `test_window=2026-09-19/2026-09-23`, `model_version`, checksum artifact. Test set sama 5.302 baris/635 positif: PR-AUC 0,6311 vs 0,7156 (+0,0845), ROC-AUC 0,9041 vs 0,9263, F1 0,5707 vs 0,6301, Brier 0,0865 vs 0,0672. Model Registry `karhutla-hotspot-cell-fire-lr` v1 & `-lgbm` v1 READY. Bug Compose MLflow artifact root diperbaiki (`--serve-artifacts --artifacts-destination /mlflow/artifacts`); artifact lama disalin ke volume; download artifact via server terverifikasi. `tests/unit/test_mlflow_sync.py` 2 lulus; bukti `evidence/F-11-mlflow.md`, `f11-mlflow-sync-20261219.json`, `f11-experiment-comparison-20261219.json`, bagian baru `docs/ml-experiment-log.md`. Caveat: test window seen ? bukti pengembangan, bukan tuning baru; tidak retrain scar. |
| F-17 recovery, backup, restore | ? Selesai | Recovery runbook `docs/runbooks/recovery.md` memuat state inventory (Garage, Postgres, Iceberg, MLflow, Prefect, Redpanda, watermark/spool, config/secret) + RPO/RTO. Backup segar `backups/20261219T022547Z` (commit `6aff910`): Postgres dump 8.687.156 byte sha256, Iceberg 2.034 file/120.870.197 byte tree sha256, Garage 2.704 objek/823.120.949 byte + sha256 per objek, MLflow 40 file/9.838.766 byte + sha256 DB. Restore Postgres+Iceberg `ok=true` RTO 33,64 dtk (317.160/3.420/68/8.430; parity check_exit=0); restore Garage ke bucket uji 2.704 objek/byte sama, 28/28 sampel sha256 cocok, bucket dihapus; restore MLflow (script baru `scripts/restore_mlflow.py`) 40 file checksum sama, SQLite integrity ok, 2 experiments/5 runs/377 metrics/2 registered models/2 model versions READY, target dihapus. Failure/recovery timeline API: stop 02:32:44Z ? `/livez` gagal 02:32:48Z ? start 02:32:49Z ? `/livez` 200 02:32:55Z (12,73 dtk), `/health` ok data utuh. Cleanup DB `karhutla_restore`, `_iceberg_restore`, bucket uji, temp MLflow selesai. `tests/unit/test_restore_mlflow.py` lulus; bukti `evidence/F-17-recovery.md` + `f17-*`; restart stateful Paket C `f01-restart-persistence-20261219.json`. |
| Validasi & kebersihan | ? | `pytest tests/unit -q --disable-warnings` **exit 0** (590 test function / 66 berkas); targeted Paket D (`test_metadata`, `test_gold_catalog`, `test_lineage`, `test_mlflow_sync`, `test_restore_mlflow`, `test_portal`) lulus; `ruff check .` bersih; `scripts/check_docs_numbers.py` 9/9; `docker compose ... config --quiet` valid; `scripts/verify_deploy.py` `ok=true` seluruh stack sehat (MLflow healthy, artifact container 40 file); resource restore sudah dibersihkan (DB `karhutla_restore`, `_iceberg_restore`, bucket uji Garage, target restore MLflow); MLflow container memakai `--serve-artifacts --artifacts-destination /mlflow/artifacts`; commit & push dilakukan. |

## Catatan operasional
- Resource restore Paket D sudah dibersihkan: DB uji `karhutla_restore` di-drop, `_iceberg_restore` dihapus, bucket uji `lakehouse-f17-restore` dihapus, target restore MLflow sementara dihapus. Compose MLflow kini memakai `--serve-artifacts --artifacts-destination /mlflow/artifacts` agar artifact tersimpan di volume dan ikut backup.

- Data lokal terbaru yang tersedia: **2026-11-29** (silver FIRMS s.d. 2026-11-29, Open-Meteo s.d. 2026-11-30).
- Topik/container/prefix uji Paket B (`firms.hotspot.test`, `bronze/_pkgb_test/...`) dibersihkan setelah artefak bukti disimpan; group uji kosong `pkgb-test-20261219` masih tercatat di coordinator Redpanda (offset committed, tidak dipakai produksi). Data produksi tidak diubah selain redeploy consumer untuk perbaikan bug offset.
- Worker Prefect lokal = host Windows (Task Scheduler); jangan aktifkan container worker bersamaan tanpa migrasi path katalog Iceberg.
- API lokal `:8010` memakai `AUTH_REQUIRED=false` dari `compose/local.override.yml` (khusus pengembangan); akses publik lewat Caddy/Authelia.
