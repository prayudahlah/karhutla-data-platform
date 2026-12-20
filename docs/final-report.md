# Laporan Akhir — Karhutla Data Platform

Tanggal: **19 Desember 2026**
Branch: `dev` (basis commit `906f043`, finalisasi Paket F)
Kelompok: **Kelompok 8**

## 1. Ringkasan Eksekutif

Karhutla Data Platform adalah pipeline data lokal/on-premise untuk memantau
dan memprediksi risiko hotspot kebakaran hutan dan lahan di Indonesia dari
sumber publik NASA FIRMS, Open-Meteo, dan NASA MCD64A1. Sistem mencakup batch
processing dan stream processing, medallion Bronze/Silver/Gold, table format
Iceberg v2, serving API read-only + dashboard, ML terdaftar di MLflow,
observability + alert Telegram, keamanan berbasis role, serta backup/restore.

Seluruh requirement **F-01–F-20** telah diimplementasikan dan memiliki bukti di
`evidence/` dan `evidence/artifacts/`, kecuali **F-06** yang tetap tercatat
**sebagian karena blocker eksternal**: granule MCD64A1 Oktober–November 2026
belum tersedia sehingga label scar belum final dan retrain model ditahan.
Aplikasi, pipeline, bukti, dan pengujian tetap berjalan penuh dengan data yang
tersedia; tidak ada data sintetis yang dipakai untuk dataset.

## 2. Arsitektur dan Keputusan Teknologi

Topologi lengkap + inventory port/volume/healthcheck/limit ada di
`docs/topology.md` dan `docs/runbooks/deploy.md`; ringkasan arsitektur di
`docs/architecture.md`. Keputusan teknologi utama:

| Keputusan | Pilihan | Alasan/bukti |
|---|---|---|
| Broker stream | Redpanda single-node + producer/consumer Python | Ringan untuk host lokal, kompatibel Kafka API, retensi topik 7/14 hari; `docs/adr/ADR-001-broker.md`, `F-04` |
| Batch/stream processing | Prefect (batch), Python consumer (stream), dbt + DuckDB | Retry/backfill/observability; beban kecil tidak membutuhkan Spark; `ADR-003`, `F-02`–`F-05` |
| Object storage | Garage S3-compatible (`lakehouse`) | On-premise, bucket persisten + mirror Gold; `F-01`, `F-17` |
| Table format Gold | Parquet zstd staging → **Iceberg v2 canonical**; Postgres serving cache | Satu kebenaran Gold, parity, snapshot/upsert/schema evolution; `ADR-002`, `F-07` |
| Inference | Scheduled batch inference Prefect (`ml-inference-daily`) | Data harian, audit/reproducible, model version per baris; `ADR-004`, `F-12` |
| Security | Caddy + Authelia SSO, role viewer/operator/admin, audit JSONL, loopback ports | Default `AUTH_REQUIRED=true`, 401/403 tests, risk register; `F-16` |
| Recovery | Backup logis per komponen + restore ke target isolasi + failure timeline | `ADR-005`, `docs/runbooks/recovery.md`, `F-17` |

## 3. Sumber Data dan Kontrak

Detail: `docs/data-sources.md`, `docs/data-dictionary.md`,
`docs/data-contracts/*.yml`, `metadata/datasets/*.yaml`.

- **FIRMS** (stream near-real-time, polling 10 menit lookback 2 hari): normalized
  1.067.504 baris ditulis → **1.064.494 `event_id` unik** setelah dedup (3.010
  duplikat). Sumber: VIIRS_NOAA20_NRT 486.856 unik, VIIRS_NOAA21_NRT 478.510,
  MODIS_NRT 99.128.
- **Open-Meteo Weather & Air Quality** (batch harian): snapshot DQ terbaru run
  `f09-silver-openmeteo-20261219b` → 82.992 baris weather & 106.032 baris air
  quality, 0 rejected. Backfill weather November 2026 gagal HTTP 400 dari API
  archive (dicatat); forecast harian tetap berjalan.
- **MCD64A1 burned area** (batch biner bulanan): granule Agustus–September 2026
  tersedia; **Oktober–November 2026 = 0 granule** (blocker F-06).
- **Tidak ada data sintetis** untuk dataset. Uji fault injection/DLQ memakai
  salinan event asli yang dimodifikasi di topik/prefix terisolasi dan
  didokumentasikan.

Medallion + governance:

- **Bronze:** Garage `bronze/firms`, `bronze/open_meteo`, `bronze/mcd64a1`,
  manifest per run (source, ingest_time, row count, sha256 per objek).
- **Silver:** normalisasi + DQ gate + dedup ke Parquet zstd; laporan DQ JSON;
  0 quarantine pada run final.
- **Gold:** 4 tabel Iceberg canonical + Postgres serving cache:
  - `cell_daily` **317.160** baris (grain `cell_id, date`, grid 0,25°),
  - `province_daily` **3.420** baris (`province, date`),
  - `burn_scar_monthly` **68** baris (`burn_month, province`),
  - `risk_prediction_daily` **8.430** baris total = 4.716 snapshot historis
    30 Sep 2026 + **3.714 snapshot 2026-11-29** (190 same-day + 3.524 D-D+2).
- **Metadata/ownership/lineage:** `data/gold/_catalog/catalog.json` (4 tabel,
  owner, skema, klasifikasi, retensi, refresh_schedule, location, consumers)
  dan `lineage.json` (13 node/13 edge + event run; snapshot live 20 Des 2026: 22 event = 18 sukses + 4 gagal, `run_id`); rantai nyata
  Bronze→Silver→Gold→Consumer: `bronze.open_meteo.ingest`
  (`20261218T210607Z-e2f2e8ea`) → `silver.open_meteo.normalize`
  (`f09-silver-openmeteo-20261219b`) → `gold.daily`
  (`65f8ce7e-fbfc-4884-928d-c462c54c738d`) → `ml.inference` (`2026-11-29`).
  Katalog live 20 Des juga memuat `raw_datasets` 4 dataset raw; metadata
  `iceberg_warehouse` sudah mencerminkan mirror Garage terverifikasi, dan
  `/catalog` menampilkan bagian Dataset raw (Bronze) beserta detailnya.

## 4. Batch dan Stream Processing

- **Batch/Prefect (F-02/F-03):** tiga deployment scheduled
  (`open-meteo-bronze-daily` 02:00, `gold-daily` 03:00, `ml-inference-daily`
  04:00 WIB) berjalan otomatis (`auto_scheduled=true`, Completed). Idempotensi
  raw Open-Meteo diuji dua run `run_id` sama → tetap 5 objek (4 data + 1
  manifest), 288 record/run. Kegagalan Garage → status Failed → retry sukses
  (2 objek/144 record). Policy merge FIRMS `SP > non-NRT > NRT`; Silver
  incremental per partisi tanggal setara output dbt (`EXCEPT ALL` 0/0); backfill
  FIRMS November dua kali 18/18 window skipped, 0 written/failed.
- **Stream (F-04/F-05):** Redpanda topik `firms.hotspot.raw` 3 partisi retensi
  7 hari, `firms.hotspot.dlq` 1 partisi retensi 14 hari. Uji terisolasi salinan
  event asli: consumer otomatis, stop → backlog 3 event (`TOTAL-LAG 3`), restart
  → lag 0 & 3 event tertulis; late event 10:00Z vs watermark 20:08Z ditolak
  (`firms_late_dropped_total=1`); out-of-order 18:30Z diterima; malformed tanpa
  `acq_ts_utc` → DLQ (`error=field wajib kosong: acq_ts_utc`); repaired replay
  masuk Bronze; script `stream/src/replay_dlq.py` dry-run/real (1 valid dari 2
  record DLQ berhasil direplay). Bug `msg.offset` tanpa `()` pada cabang late/DLQ
  ditemukan saat uji, diperbaiki + 5 test regresi, consumer production
  diredeploy.

## 5. Machine Learning dan Inference (F-11/F-12)

- Split temporal/spasial menghindari leakage, seed konsisten, dataset/feature
  versioning (`label_fingerprint`, `manifest_hash`, `code_version`). Test window
  2026-09-19/23 berstatus `seen` untuk baseline LR → perbandingan LR vs LGBM
  dilaporkan sebagai bukti pengembangan, bukan tuning baru.
- MLflow server `:15000` menyimpan experiment `karhutla-hotspot-risk`; dua run
  sinkron pada test set sama (5.302 baris, 635 positif):
  - `lr-t3-c10` (server run `079fa8dce45440efa55f3730bbd0f9ab`): PR-AUC 0,6311,
    ROC-AUC 0,9041, F1 0,5707, Brier 0,0865.
  - `lgbm-t3-vif` (server run `02f8b87edbe04912827146dd42448b4a`): PR-AUC
    0,7156 (+0,0845), ROC-AUC 0,9263, F1 0,6301, Brier 0,0672.
  - Artifact 5 file/run tersimpan via `mlflow-artifacts:/1/...` di volume
    container; tags `code_version`, `dataset_version`, `test_window`,
    `model_version`, checksum artifact; Model Registry
    `karhutla-hotspot-cell-fire-lr` v1 dan `-lgbm` v1 **READY**.
- Inference batch harian (Prefect `ml-inference-daily`): output
  `risk_prediction_daily` memuat `input_record_id`, `model_version`,
  `predicted_at`, `risk_score`, `risk_tier`, `status`. Snapshot 2026-11-29:
  190 baris same-day (model `20261122T072446Z/lgbm-temporal-29`) + 3.524 baris
  D-D+2 (model `20261130T023327Z/lgbm-cell-risk-3d`); `/health` menunjukkan
  prediksi total 8.430, `latest_date=2026-11-29`, `stale=false` (pada
  verifikasi). Rekonsiliasi API vs SQL score sum cocok 0,000000.
- Model D-D+2 mencakup hari D sehingga merupakan “risiko tiga hari termasuk hari
  ini”, bukan early-warning murni—dicatat sebagai batasan interpretasi.

## 6. Serving dan Dashboard (F-10/F-13)

- FastAPI read-only membaca Postgres/Parquet, **17 endpoint serving di OpenAPI**:
  14 endpoint data (`/meta/provinces`, `/meta/latest`, `/hotspots/daily`,
  `/hotspots/daily/total`, `/hotspots/summary`, `/frp/daily`,
  `/burn-scar/monthly`, `/burn-scar/cumulative`, `/weather/daily`,
  `/weather/summary`, `/air-quality/daily`, `/air-quality/summary`,
  `/cells/hotspots`, `/predictions/daily`) + 3 endpoint kesehatan (`/health`,
  `/livez`, `/readyz`); ditambah `/metrics` (Prometheus, di luar OpenAPI) dan
  10 route portal/operator (total **27 path OpenAPI**). `/docs` &
  `/openapi.json` aktif.
- Kontrak kesehatan dipisahkan: `/livez` liveness murni (healthcheck container),
  `/readyz` readiness tabel Gold tanpa `count(*)`, `/health` deep diagnostics
  dengan query gabungan + cache TTL 10 detik; peta React memakai `/meta/latest`.
- Contoh nyata 20 Des 2026 (`evidence/artifacts/f10-api-examples-20261220b.json`):
  seluruh 17 endpoint serving diuji 200 + validasi parameter → **400**
  (tanggal invalid, `limit=1001`, `horizon_days=1`, `horizon_days=3`).
  `/weather/summary` dan `/air-quality/summary` terdokumentasi & teruji;
  `horizon_days` hanya 0/2. 4 mart Postgres disinkronkan dari Iceberg.
- Dashboard/portal: `/dashboard`, `/peta`, `/catalog`, `/lineage`, `/` semua
  200; dashboard menampilkan panel hotspot, tier risiko, top provinsi, prediksi
  same-day/D-D+2, filter waktu/provinsi, freshness. Rekonsiliasi API vs SQL
  DuckDB Parquet 2 rentang (Sep 1–2: hotspot 42.703/42.703, FRP 496.474,24;
  Nov 28–29: 3.018/3.018, FRP 27.889,24) & 2 horizon (190/190, 3.524/3.524;
  score diff 0) — `evidence/F-13-dashboard.md`.
- Screenshot lama `docs/screenshots/same-day-inference.jpg` &
  `prediction-table-end-to-end.jpg` adalah bukti historis 30 Sep 2026; bukti
  terkini berupa artefak API/SQL JSON.

## 7. Observability, Alert, dan Security (F-14/F-15/F-16)

- **Metrics & logs:** Prometheus scrape API/producer/consumer/node-exporter;
  metrik job Prefect (`prefect_job_status`, durasi, rows, error_rows,
  model_info); structured log JSON `timestamp/severity/service/run_id` untuk
  API, producer, consumer, flow, dan worker host via Alloy; Loki retensi 7 hari
  + redaksi secret; tracing error inference + API lewat `run_id`/`X-Run-ID`
  (`evidence/F-14-observability.md`).
- **Tiga alert end-to-end (F-15):** Alert A `KarhutlaPrefectJobFailed` firing
  21:32:28Z, Telegram total 4→5, resolved 5→6; Alert B
  `KarhutlaConsumerLagOrFreshnessHigh` firing 21:49:13Z, total 6→7, resolved
  7→8; Alert C `KarhutlaNodeResourceHigh` (threshold 93% karena baseline laptop
  85–90%) firing 22:05:58Z, total 8→9, resolved 9→10; `failed_total=0`;
  runbook `docs/runbooks/alert.md`.
- **Security (F-16):** Authelia/Caddy SSO; role viewer/operator/admin;
  seluruh router data JSON `require_user`, `/admin` admin-only, `/ops/status`
  operator/admin; access matrix `docs/access-matrix.md`; test matriks
  401/403/200 + audit log `run_id` **35 passed**; audit log
  `data/audit/access.jsonl`; secret di luar Git, Compose `${VAR:?}`; audit
  konfigurasi 556 file tracked 0 temuan secret fallback (gitleaks CI), semua
  port lokal loopback, socket Docker proxy read-only `POST=0`; risk register 14
  risiko + threat checklist 15 kontrol; `gitleaks` tidak tersedia di host lokal
  (fallback scan) dan 3 commit lama hash demo sudah dirotasi tanpa rewrite
  riwayat (perlu persetujuan pemilik).

## 8. Testing, Benchmark, dan Recovery (F-18/F-19/F-17)

- **F-18:** 590 unit test/66 berkas lulus exit 0; coverage **76,19%**
  (5.867/7.700 statement; ambang 40% via `fail_under=40`); integration test
  per berkas: Feast PIT, Garage Bronze, Iceberg Garage, Postgres serving semua
  **PASS** (catatan: satu invocation gabungan timeout lokal 280 dtk, per berkas
  PASS); `docs/TESTING.md`; CI lint/check_docs/pytest+cov/dbt/gitleaks.
- **F-19:** benchmark input sama `2026-09-30`, warm-up 2, 30 sampel, hardware
  AMD Ryzen 7 7435HS/16GB/Win11/Docker 29.2.1. Serving before (16 Des) vs after
  (19 Des): health p95 110,16→329,19 ms, hotspots 23,51→22,51 ms, predictions
  84,00→166,28 ms, cells 75,74→529,94 ms (varians antar-run ~320–531 ms);
  batch `publish --check` 5 sampel p50 **10,60 dtk**/p95 **12,24 dtk**
  (~31–40 ribu baris/dt dari 329.078 baris); stream event latency 5.158 event
  p50 12.672 dtk/p95 101.124 dtk + poll recency Prometheus 1.059 sampel
  p50 341 dtk/p95 654 dtk; resource 20 container, disk root 55,6% terpakai;
  CSV/grafik/config diff/analisis bottleneck di `docs/benchmark.md` &
  `evidence/F-19-benchmark.md`. Bukan SLA.
- **F-17:** backup segar `backups/20261219T022547Z` (commit `6aff910`): Postgres
  8.687.156 byte + sha256, Iceberg 2.034 file/120.870.197 byte + tree sha256,
  Garage 2.704 objek/823.120.949 byte + sha256 per objek, MLflow 40 file/
  9.838.766 byte + sha256 DB. Restore Postgres+Iceberg `ok=true` RTO **33,64
  dtk** (317.160/3.420/68/8.430 baris; parity `check_exit=0`); restore Garage
  2.704 objek/byte sama + 28/28 sampel sha256 cocok; restore MLflow 40 file
  checksum sama, SQLite integrity ok, 2 experiments/5 runs/2 registered models/
  2 model versions READY; failure timeline API stop→`/livez` gagal→start→healthy
  **12,73 dtk** data utuh. Cleanup DB/folder/bucket/temp selesai.
- **F-01 deployment:** clean clone `origin/dev` commit `f6a1b98` (attempt 1
  gagal karena `garage.toml` gitignored belum diprovisikan → runbook
  diperbarui; attempt 2 sukses), semua service ready; data inti identik
  sebelum/sesudah deploy, setelah restart 7 container, dan setelah stack utama
  dipulihkan. Resource limit/healthcheck/loopback/topologi di
  `docs/runbooks/deploy.md` & `docs/topology.md`; clean-clone diuji lokal
  Docker Desktop, VM produksi terpisah belum.

## 9. Status Requirement F-01–F-20

| Req | Status | Ringkasan bukti |
|---|---|---|
| F-01 | ✅ Selesai | Clean-clone deploy, healthcheck, resource limit, topologi, restart persistence — `evidence/F-01-deployment.md` |
| F-02 | ✅ Selesai | Scheduled Prefect, idempotensi raw, retry gagal→sukses — `evidence/F-02-openmeteo-bronze.md` |
| F-03 | ✅ Selesai | Merge policy FIRMS, Silver incremental, backfill dua kali sama — `evidence/F-03-backfill.md` |
| F-04-F-05 | ✅ Selesai | `evidence/F-04-streaming.md`, `evidence/F-05-late-dlq.md` |
| F-06 | 🟡 Sebagian (blocker eksternal) | Medallion + lineage lengkap; MCD64A1 Okt–Nov 0 granule → label scar belum final, retrain ditahan — `evidence/F-09-lineage.md`, `F-08-dq.md` |
| F-07 | ✅ Selesai | Parquet + Iceberg v2 canonical, snapshot 4 tabel, parity, upsert, schema evolution, expire, backup/restore — `evidence/F-07-iceberg.md` |
| F-08 | ✅ Selesai | DQ report Open-Meteo/FIRMS, 0 quarantine, gate; `evidence/F-08-dq.md` |
| F-09 | ✅ Selesai | Katalog/metadata 4 Gold + 4 raw, lineage nyata `run_id` — `evidence/F-09-lineage.md` |
| F-10 | ✅ Selesai | 4 mart Postgres, 17 endpoint serving (14 data + `/health` + `/livez` + `/readyz`), OpenAPI, contoh seluruh endpoint + error 400 — `evidence/F-10-serving.md` |
| F-11 | ✅ Selesai | MLflow 2 run test set sama, artifacts/tags/version + Model Registry — `evidence/F-11-mlflow.md` |
| F-12 | ✅ Selesai | Prediksi 2026-11-29 (190 + 3.524), total 8.430, stale=false, `input_record_id`/`status` — `evidence/F-12-predictions.md` |
| F-13 | ✅ Selesai | Dashboard walkthrough + rekonsiliasi API vs SQL 2 rentang/2 horizon — `evidence/F-13-dashboard.md` |
| F-14 | ✅ Selesai | Metrik, structured log JSON, tracing error via `run_id`, Grafana/Loki/Alloy — `evidence/F-14-observability.md` |
| F-15 | ✅ Selesai | Alert A/B/C end-to-end trigger→Telegram→resolved, runbook — `evidence/F-15-alerts.md` |
| F-16 | ✅ Selesai | Access matrix, 401/403 tests 35 passed, audit log `run_id`, config/secret audit, risk register, threat checklist — `evidence/F-16-security.md` |
| F-17 | ✅ Selesai | Backup segar + checksum, restore Postgres/Iceberg/Garage/MLflow, failure timeline — `evidence/F-17-recovery.md` |
| F-18 | ✅ Selesai | Coverage 76,19%, 590 unit test/66 berkas, integration 4/4 PASS per berkas, `docs/TESTING.md` — `evidence/F-18-tests.md` |
| F-19 | ✅ Selesai | Benchmark serving before/after, batch, stream freshness, resource/disk, config diff, bottleneck — `evidence/F-19-benchmark.md` |
| F-20 | ✅ Selesai | Laporan, PPTX, demo script + video, evidence table, daftar kontribusi, spreadsheet checklist — `evidence/F-20-demo-report.md` |

## 10. Batasan, Residual, dan Hal yang Perlu Disampaikan Jujur

1. **F-06:** scar MCD64A1 Oktober–November 2026 belum tersedia (0 granule);
   label scar belum final, model belum dilatih ulang, prediksi terbaru
   2026-11-29 memakai model yang ada; jangan mengklaim retrain dengan data
   Oktober–November.
2. **Open-Meteo weather November** gagal HTTP 400 pada backfill archive;
   forecast harian tetap tersedia.
3. **Clean-clone deployment & restore** dibuktikan di Docker Desktop lokal
   (VM produksi terpisah belum diuji); backup berada di disk lokal yang sama
   (belum off-site); state Prefect/Redpanda dipulihkan via rebuild/replay.
4. **Benchmark bukan SLA**; bervariasi di laptop dan dipengaruhi beban stack.
5. **Integration test** per berkas PASS; satu invocation gabungan timeout lokal
   (280 dtk) karena kontensi DuckDB/Postgres extension.
6. **Screenshot prediksi** lama adalah bukti historis 30 Sep 2026; bukti terkini
   berupa API/SQL JSON 2026-11-29.
7. **Git history** lama pernah memuat hash demo yang sudah dirotasi; tidak
   ditulis ulang tanpa persetujuan pemilik (risk register R-02).
8. **Operator** scope read-only `/ops/status`; API serving belum punya endpoint
   mutasi data operator.
9. **Model D-D+2** mencakup hari D (risiko 3 hari termasuk hari ini), bukan
   early-warning murni.

## 11. Demo, Video, dan Kontribusi

- Skrip demo langkah-demi-langkah: `docs/demo.md`.
- Video demo (visual walkthrough dari output aktual/evidence):
  `docs/demo-karhutla-20261219.mp4` (lihat catatan di `evidence/F-20-demo-report.md`).
- Slide: `docs/slides-karhutla.pptx`.
- Daftar kontribusi anggota: `docs/contributions.md` (isi nama anggota sebelum
  submit).
- Pemetaan spesifikasi ↔ bukti: `docs/pemetaan-spesifikasi.md`,
  `evidence/README.md`.

## 12. Evidence Utama

- Indeks bukti F-01–F-20: `evidence/README.md`.
- Laporan per requirement: `evidence/F-01-deployment.md` … `F-20-demo-report.md`.
- Artefak JSON/CSV/SVG/PNG: `evidence/artifacts/`.
- Runbook: `docs/runbooks/deploy.md`, `alert.md`, `recovery.md`, `logs.md`,
  `garage-bronze.md`.
- Keputusan: `docs/adr/ADR-001`–`ADR-009`.
- Panduan UAS: `docs/panduan-uas.md`.

## 13. Langkah Setelah Ini

1. Isi nama anggota & pembagian pada `docs/contributions.md` dan
   `Checklist (2).xlsx` bila diperlukan.
2. Latih ulang/evaluasi ulang model setelah granule MCD64A1 Oktober–November
   tersedia (cek CMR berkala); perbarui evidence F-06/F-11/F-12.
3. Deploy ke VM produksi terpisah bila host tersedia; uji ulang clean-clone,
   backup off-site, dan benchmark di lingkungan produksi.
4. Pertimbangkan operator job mutasi data bila kebutuhan operasional
   menuntut; tetap jaga audit/role.
