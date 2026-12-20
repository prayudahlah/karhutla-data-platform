# Demo — Karhutla Data Platform

Durasi target: **15–20 menit** + tanya jawab. Basis data: snapshot lokal
**2026-11-29**; semua angka di bawah adalah output aktual yang tercatat di
`evidence/`.

## Persiapan sebelum demo

1. Pastikan stack hidup dan sehat:
   ```powershell
   python scripts/verify_deploy.py
   ```
   Harapkan `"ok": true`; Open API `http://127.0.0.1:8010/health`.
2. Buka tab browser:
   - Portal/dashboard: `http://127.0.0.1:8010/dashboard`, `/`, `/peta`,
     `/catalog`, `/lineage`
   - OpenAPI: `http://127.0.0.1:8010/docs`
   - Prefect: `http://127.0.0.1:4200`
   - Grafana: `https://grafana.127.0.0.1.nip.io:18443` (SSO; lokal)
   - MLflow: `http://127.0.0.1:15000`
   - Prometheus `http://127.0.0.1:9090`, Alertmanager `http://127.0.0.1:9093`
   - Redpanda Console `http://127.0.0.1:18080`, Garage WebUI
     `http://127.0.0.1:3909`
3. Siapkan terminal di root repo `E:\karhutla-data-platform`.
4. **Jangan** menampilkan `.env`, token Telegram, `alertmanager.yml`,
   `users.yml`, atau `garage.toml`. Jangan jalankan retrain/backfill berat saat
   demo. Auth aktif secara default (`AUTH_REQUIRED=true`) juga di lokal; bypass
   `AUTH_REQUIRED=false` hanya opsional lewat `.env`. Uji 401/403 ditunjukkan
   lewat test/evidence atau login SSO di `https://app.127.0.0.1.nip.io:18443`
   (Caddy/Authelia).

## Urutan demo (output aktual + evidence)

### 1. Arsitektur dan keputusan teknologi (±2 menit)
- Tunjukkan `docs/topology.md` / slide arsitektur: node stream (Redpanda,
  producer), batch (Garage, consumer, Prefect, MLflow, dbt/DuckDB), core
  (Postgres, FastAPI, dashboard, Prefect Server, Caddy/Authelia, observability).
- Sebutkan pemisahan job/storage, volume persisten, resource limit, port
  loopback (`docs/runbooks/deploy.md`), dan ADR `docs/adr/ADR-001`–`009`.
- Bukti F-01: `evidence/F-01-deployment.md` (clean-clone deploy + restart
  persistence; 14 volume persisten).

### 2. Data contract, katalog, dan lineage (±2 menit)
- Buka `/catalog` dan `/lineage`; tunjukkan 4 tabel Gold:
  - `cell_daily` **317.160** baris, `province_daily` **3.420**,
    `burn_scar_monthly` **68**, `risk_prediction_daily` **8.430**.
- Sebut lineage nyata Bronze→Silver→Gold→Consumer:
  `bronze.open_meteo.ingest` `20261218T210607Z-e2f2e8ea` →
  `silver.open_meteo.normalize` `f09-silver-openmeteo-20261219b` →
  `gold.daily` `65f8ce7e-fbfc-4884-928d-c462c54c738d` →
  `ml.inference` `2026-11-29` (`evidence/F-09-lineage.md`).
- Tunjukkan `metadata/datasets/*.yaml` dan kontrak
  `docs/data-contracts/*.yml`; `docs/data-sources.md`,
  `docs/data-dictionary.md` (tidak ada data sintetis untuk dataset).
- Keterbatasan F-06: MCD64A1 Okt–Nov 0 granule → label scar belum final;
  retrain model ditahan.

### 3. Batch dan stream pipeline (±2 menit)
- Prefect `:4200`: deployment `open-meteo-bronze-daily`, `gold-daily`,
  `ml-inference-daily`; scheduled run otomatis Completed
  (`evidence/artifacts/f02-scheduled-runs-20261219.json`).
- Bukti idempotensi raw & retry: dua run Open-Meteo tetap 5 objek; failure
  Garage → Failed → retry sukses (`evidence/F-02-openmeteo-bronze.md`).
- Backfill/policy merge: FIRMS `SP > non-NRT > NRT`, Silver incremental per
  tanggal setara dbt, backfill FIRMS Nov dua kali 18/18 skip
  (`evidence/F-03-backfill.md`, `docs/transform-policy.md`).
- Stream: Redpanda Console topik `firms.hotspot.raw` (3 partisi, retensi
  7 hari), `firms.hotspot.dlq` (1 partisi, 14 hari). Tunjukkan bukti F-04/F-05:
  consumer otomatis, restart backlog **lag 3 → 0**, late event ditolak
  (`firms_late_dropped_total=1`), out-of-order diterima, malformed → DLQ,
  repair replay + script `stream/src/replay_dlq.py`
  (`evidence/F-04-streaming.md`, `F-05-late-dlq.md`).

### 4. Quality gate dan DQ (±1 menit)
- `docs/data-contracts`, `metadata/datasets`; laporan DQ Open-Meteo terbaru
  `passed` 0 rejected (`f09-silver-openmeteo-20261219b`).
- FIRMS: 1.067.504 ditulis → **1.064.494 unik** (3.010 duplikat), 0 quarantine.
- Perintah cepat (opsional): `python -m batch.gold.publish --check` (exit 0).
- Bukti F-08: `evidence/F-08-dq.md`, `evidence/artifacts/f08-dq-20261219.json`.
- Sebutkan test dbt 202 test lulus/CI dan gate memblokir publish saat DQ gagal.

### 5. Pembelajaran mesin, MLflow, dan inference (±3 menit)
- MLflow `:15000` → experiment `karhutla-hotspot-risk`:
  - `lr-t3-c10` (`079fa8dce45440efa55f3730bbd0f9ab`), artifact 5 file:
    `pipeline.joblib`, metrics/calibration/coefficients/threshold.
  - `lgbm-t3-vif` (`02f8b87edbe04912827146dd42448b4a`), artifact 5 file:
    `model.joblib`, feature importance, metrics/calibration/threshold.
  - Bandingkan test set sama (2026-09-19/23, 5.302 baris, 635 positif):
    PR-AUC 0,6311 vs **0,7156** (+0,0845), ROC-AUC 0,9041 vs 0,9263, F1
    0,5707 vs 0,6301, Brier 0,0865 vs 0,0672. Test window `seen` → bukti
    pengembangan, bukan tuning baru.
  - Tags: `code_version`, `dataset_version`, `test_window`, `model_version`,
    checksum artifact; Model Registry `karhutla-hotspot-cell-fire-lr` v1 &
    `-lgbm` v1 READY.
- Inference batch: `python -m flows.ml_inference --date 2026-11-29` (flow
  `ml-inference-daily` 04:00 WIB). Tunjukkan `/predictions/daily?date=2026-11-29`
  horizon 0 = **190** baris (`lgbm-temporal-29`) dan horizon 2 = **3.524**
  baris (`lgbm-cell-risk-3d`), total 3.714; total tabel 8.430 termasuk 4.716
  historis 30 Sep. Sample row memuat `input_record_id`, `model_version`,
  `predicted_at`, `risk_score`, `risk_tier`, `status`.
- Bukti: `evidence/F-11-mlflow.md`, `F-12-predictions.md`, `f11-*`, `f12-*`.

### 6. Serving, dashboard, dan security (±4 menit)
- Buka `/dashboard` (panel tren hotspot, tier risiko, top provinsi, prediksi
  same-day + D-D+2, filter tanggal/provinsi, freshness).
- Buka `/peta`, `/catalog`, `/lineage`, `/docs` (OpenAPI).
- API contoh:
  ```powershell
  curl http://127.0.0.1:8010/health
  curl "http://127.0.0.1:8010/hotspots/summary?start=2026-09-01&end=2026-09-02"
  curl "http://127.0.0.1:8010/predictions/daily?date=2026-11-29&horizon_days=2&limit=3"
  curl "http://127.0.0.1:8010/predictions/daily?date=invalid"   # 400
  ```
- Rekonsiliasi dashboard/API vs SQL: Sep 1–2 hotspot 42.703/42.703, FRP
  496.474,24/496.474,24; Nov 28–29 3.018/3.018, FRP 27.889,24/27.889,24;
  prediksi h0 190/190, h2 3.524/3.524, score diff 0
  (`evidence/F-13-dashboard.md`).
- Security: tunjukkan access matrix `docs/access-matrix.md`, test 401/403:
  ```powershell
  pytest -q tests/unit/test_access_matrix.py tests/unit/test_serving_auth.py tests/unit/test_compose_hardening.py
  ```
  (35 passed). Tunjukkan sample audit log `data/audit/access.jsonl` /
  `evidence/artifacts/f16-audit-log-sample-20261219.jsonl` (user/groups/path/
  status/run_id). Jelaskan auth aktif secara default (`AUTH_REQUIRED=true`
  termasuk lokal); bypass `false` hanya opsional via `.env`; akses SSO lokal
  lewat `https://app.127.0.0.1.nip.io:18443`; port internal loopback; secret di luar
  Git; risk register & threat checklist; riwayat Git hash demo lama dirotasi
  dan tidak ditulis ulang tanpa persetujuan.

### 7. Observability, fault injection, dan alerts (±3 menit)
- Prometheus `:9090`/targets, Grafana Overview + Logs, Loki/Alloy; structured
  log JSON `trace-f14-alert-a-20261219` / `trace-api-f14-20261219`.
- Tiga alert A/B/C (threshold/window/severity/owner/channel) + timeline:
  - Alert A job Prefect gagal firing 21:32:28Z, delivery Telegram 4→5, resolved
    5→6;
  - Alert B lag/polling freshness firing 21:49:13Z, total 6→7, resolved 7→8;
  - Alert C resource >93% (dua container uji) firing 22:05:58Z, total 8→9,
    resolved 9→10; `failed_total=0`.
  Lihat `evidence/F-15-alerts.md` + `docs/runbooks/alert.md`.
- Fault injection/alerts evidence: late/DLQ/replay F-05, restart consumer lag
  3→0 F-04, recovery API 12,73 dtk F-17, clean-clone/restart F-01.

### 8. Backup, restore, dan benchmark (±2 menit)
- Backup segar `backups/20261219T022547Z`: Postgres 8.687.156 byte, Iceberg
  120.870.197 byte, Garage 2.704 objek/823.120.949 byte, MLflow 40 file/
  9.838.766 byte; checksum tersimpan.
- Restore drill: Postgres+Iceberg `ok=true` RTO **33,64 dtk**, parity 4/4;
  Garage 2.704 objek + 28/28 sampel sha256 cocok; MLflow 40 file checksum
  sama, SQLite integrity ok, 2 model versions READY; failure timeline API
  12,73 dtk. Bukti `evidence/F-17-recovery.md`,
  `docs/runbooks/recovery.md`.
- Benchmark: `docs/benchmark.md` & `docs/screenshots/benchmark.png`; serving
  p95, batch throughput ~31–40 ribu baris/dt, stream freshness event/poll,
  resource 20 container, disk 55,6%; sebelum/sesudah + bottleneck; bukan SLA.
- Test/coverage: 590 unit test/66 berkas, coverage **76,19%**, integration
  4/4 PASS per berkas (`docs/TESTING.md`, `evidence/F-18-tests.md`).

### 9. Batasan jujur & penutup (±1 menit)
- MCD64A1 Okt–Nov 0 granule → label scar belum final, model belum retrain,
  prediksi terbaru 2026-11-29; tidak ada data sintetis untuk dataset.
- Open-Meteo weather November gagal HTTP 400 backfill archive.
- Clean-clone/restore diuji lokal Docker Desktop; VM produksi belum; backup
  belum off-site; Prefect/Redpanda state via rebuild/replay; benchmark bukan SLA;
  integration gabungan timeout lokal (per berkas PASS); screenshot prediksi
  lama historis 30 Sep; hash demo lama dirotasi tanpa rewrite riwayat; operator
  read-only `/ops/status`.
- Tunjukkan bukti: `evidence/README.md`, `docs/pemetaan-spesifikasi.md`.

## Peta bukti cepat

| Bagian | Bukti |
|---|---|
| Deployment/topologi | `evidence/F-01-deployment.md`, `docs/topology.md`, `docs/runbooks/deploy.md` |
| Batch/stream | `evidence/F-02-openmeteo-bronze.md`, `F-03-backfill.md`, `F-04-streaming.md`, `F-05-late-dlq.md` |
| Governance/DQ/lineage | `evidence/F-08-dq.md`, `F-09-lineage.md`, `docs/data-contracts/`, `metadata/datasets/` |
| Storage/Iceberg | `evidence/F-07-iceberg.md` |
| Serving/dashboard | `evidence/F-10-serving.md`, `F-13-dashboard.md`, `docs/serving.md` |
| ML/MLflow/inference | `evidence/F-11-mlflow.md`, `F-12-predictions.md`, `mlflow :15000` |
| Observability/alerts | `evidence/F-14-observability.md`, `F-15-alerts.md`, `docs/runbooks/alert.md` |
| Security | `evidence/F-16-security.md`, `docs/access-matrix.md`, `docs/risk-register.md`, `docs/threat-checklist.md` |
| Recovery/tests/benchmark | `evidence/F-17-recovery.md`, `F-18-tests.md`, `F-19-benchmark.md`, `docs/TESTING.md`, `docs/benchmark.md` |
| Laporan/PPT/video | `docs/final-report.md`, `docs/slides-karhutla.pptx`, `docs/demo-karhutla-20261219.mp4`, `docs/contributions.md` |

## Catatan operasional saat demo

- Jangan menampilkan `.env`, token Telegram, isi `alertmanager.yml`/`users.yml`/
  `garage.toml`, atau dump backup mentah.
- Jika API gagal, cek `python scripts/verify_deploy.py` dan
  `http://127.0.0.1:8010/health` sebelum mengganti skenario.
- Untuk uji fault injection live, gunakan langkah aman (stop/start API seperti
  F-17) dan pastikan stack kembali sehat; jangan `docker compose down -v`.
- Jangan jalankan retrain/backfill saat demo; semua angka bersumber dari snapshot
  dan evidence yang ada.
