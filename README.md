# Karhutla Data Platform

Platform data untuk memantau dan memprediksi risiko hotspot karhutla dari FIRMS, Open-Meteo, dan MCD64A1.

Status final (19 Desember 2026, Paket A-F): **Bronze, Silver, Gold, stream,
serving read-only, ML/MLflow, observability, alert, security, dan recovery
berjalan dan terverifikasi**. Snapshot data aktif: **2026-11-29**; Gold:
`cell_daily=317.160`, `province_daily=3.420`, `burn_scar_monthly=68`,
`risk_prediction_daily=8.430` (4.716 historis 30 Sep + 3.714 snapshot terkini:
190 same-day + 3.524 D-D+2). Coverage unit **76,19%** (590 test/66 berkas);
integration test 4/4 PASS per berkas. Status requirement: F-01-F-05 dan
F-07-F-20 selesai; **F-06 sebagian/blocker eksternal** (scar MCD64A1 Okt-Nov
belum tersedia, retrain ditahan).

- Laporan akhir: `docs/final-report.md`
- Slide demo: `docs/slides-karhutla.pptx`
- Demo script & video: `docs/demo.md`, `docs/demo-karhutla-20261219.mp4`
- Panduan testing: `docs/TESTING.md`
- Pemetaan spesifikasi ke bukti: `docs/pemetaan-spesifikasi.md`
- Daftar kontribusi: `docs/contributions.md`
- Index bukti F-01-F-20: `evidence/README.md`

## Arsitektur singkat

| VM | Peran | Isi |
|---|---|---|
| `stream` | Near-stream ingestion | Redpanda, producer FIRMS |
| `batch` | Batch, lakehouse | Garage, consumer, Prefect worker, DuckDB + dbt |
| `core` | Serving, portal, observability | Postgres, Prefect server, FastAPI, portal, Prometheus, Alertmanager, Grafana, Loki, Alloy, Caddy, Authelia |

Detail ada di `docs/architecture.md`.

## Sumber data

- FIRMS hotspot, near-stream.
- Open-Meteo historis dan forecast, batch.
- MCD64A1 burned area, batch bulanan (blokir F-06: granule Oktober-November belum tersedia).

Detail ada di `docs/data-sources.md`.

## Quick start

1. Copy `.env.example` menjadi `.env` untuk node batch dan core, lalu `stream/.env.example` menjadi `stream/.env` untuk node stream. Keduanya `chmod 600`.
2. Install [Task](https://taskfile.dev): `winget install Task.Task` di Windows.
3. Lihat daftar perintah: `task --list`.
4. Nyalakan observability: `task up-obs`.
5. Nyalakan API/serving sesuai kebutuhan: lihat `docs/runbooks/deploy.md`.

```bash
task --list
task dev
```

## Open-Meteo ke Bronze

Ingestion weather dan air quality ke Garage Bronze sudah tersedia:

```bash
python -m flows.openmeteo_ingestion --limit 2
python -m flows.openmeteo_ingestion
python -m flows.openmeteo_ingestion --verify-only <run_id>
```

Panduan lengkap, termasuk menjalankan Garage lokal, ada di
`docs/runbooks/garage-bronze.md`.

## Gold

Gold dibangun dbt dari Silver, tanpa menyentuh Bronze. Jalankan `task dbt-build`
dulu sekali supaya view Silver ada di DuckDB lokal:

```bash
task gold-build   # bersihkan tabel Gold dbt, dbt build --select tag:gold, lalu katalog
task gold-test    # uji model Gold saja
task gold-catalog # catalog.json + lineage.json di data/gold/_catalog/
task gold-publish # publish Iceberg canonical + parity + pointer
task gold-refresh # gold-build lalu gold-publish
task gold-maintenance # expire snapshot + backup katalog + verify
```

| Tabel | Grain | Baris |
|---|---|---|
| `cell_daily` | `cell_id` × `date` (grid 0,25°) | 317.160 |
| `province_daily` | `province` × `date` | 3.420 |
| `burn_scar_monthly` | `burn_month` × `province` | 68 |

Semua uji rekonsiliasi lulus: 1.064.494 hotspot, 36.924 piksel scar (7.923,89 km²),
6.493 label positif September. Katalog Gold memuat 4 tabel (4 `implemented`) beserta owner, klasifikasi, retensi, dan lineage Bronze → Silver →
Gold. **Iceberg v2 adalah jalur resmi Gold**: Parquet hanya staging dbt,
Postgres adalah serving cache, dan Gold canonical berada di Iceberg. Detail ada di
`docs/roadmap-gold.md` dan `docs/adr/ADR-002-storage.md`.

Catatan transisi: baseline same-day masih membaca Parquet `hotspot_cell_day`
agar 29 fitur tidak berubah; model D-D+2 sudah membaca `cell_daily`. Migrasi
konsumen ML ke Iceberg belum selesai.

Garage dan browser bucket-nya jalan lewat Compose, lalu web UI ada di
<http://localhost:3909>:

```bash
docker compose -f compose/base.yml -f compose/vps-batch.yml up -d
```

## Machine learning

Dataset ML adalah tabel Gold `hotspot_cell_day`: satu baris per sel 0,25° per
hari. Label biner bernilai 1 bila ada hotspot `kuat` atau `sedang` di sel-hari
itu, dan 0 bila hanya `lemah`/`kandidat`.

Pasang extra ML, bangun Gold, lalu audit sebelum training:

```bash
pip install -e ".[dev,ml]"
task dbt-build
task ml-audit
task ml-dataset
```

`dbt-build` menulis parquet Gold ke `data/gold/published/`. `ml-audit` menulis
laporan ke `data/gold/audit/`, dan `ml-dataset` menulis manifest split temporal
ke `data/gold/splits/`.

Hanya baris dengan jendela label lengkap yang dipakai: burn scar harus tersedia
pada rentang tanggal -7 sampai +7 hari. Dengan scar Agustus-September 2026,
rentang lengkap adalah 1-23 September (23 tanggal). Default split 5/5/3
menyisakan 7 hari training; ubah lewat environment atau CLI:

```bash
task ml-dataset -- --test-days 4 --valid-days 4 --purge-days 2 --min-train-rows 0
```

MCD64A1 Oktober 2026 belum dirilis saat dataset ini dibangun, jadi 24-30
September belum punya jendela lengkap. Setelah produk itu tersedia, jalankan
`task silver-mcd64a1 -- 2026-10` lalu `task dbt-build` lagi.

`--include-incomplete` ikut menyertakan baris yang jendela labelnya belum
lengkap; jangan dipakai untuk angka laporan.

Latih baseline Logistic Regression setelah dataset siap:

```bash
task ml-train -- --model lr --features t3
task ml-train -- --model lr --features nhotspot
```

Artefak tersimpan di `data/gold/models/lr-<grup>/`: pipeline `joblib`, metrik,
koefisien, ambang, dan tabel kalibrasi. `nhotspot` adalah pembanding satu fitur
untuk mengukur berapa besar performa yang berasal dari kepadatan deteksi. Tanpa
`MLFLOW_TRACKING_URI`, run dicatat ke folder `mlruns/` lokal.

MLflow berjalan di node batch:

```bash
docker compose -f compose/base.yml -f compose/vps-batch.yml up -d mlflow
```

UI: <http://localhost:15000> (lokal; Compose internal tetap `mlflow:5000`).

### Pipeline temporal (Feast + Prefect)

Dua konfigurasi temporal (`lr-temporal-29` dan `lgbm-temporal-29`) dilatih
lewat satu flow Prefect. Fitur siap-model ditulis ke Gold, didaftarkan di
Feast, lalu diambil kembali dengan point-in-time join sebelum training.

```bash
pip install -e ".[dev,ml,feast]"

task ml-features        # tabel fitur Gold untuk Feast
task feast-apply        # daftarkan entity + feature view
task feast-materialize  # isi online store SQLite
task ml-pipeline        # flow Prefect manual, tanpa jadwal
```

Output ada di `data/gold/models/temporal/<run_id>/`, termasuk
`comparison.json` dan `pipeline_manifest.json`. MLflow mencatat satu parent
run, dua nested run, dan dua registered model dengan alias `candidate`.
Alias `champion` hanya di-set bila flow dijalankan dengan `promote=true`.

Detail arsitektur, kontrak fitur, dan kriteria promosi ada di
`docs/ml-temporal-pipeline.md`. Deployment Prefect-nya bernama
`ml-temporal-training` dan sengaja tidak punya jadwal.

### Inferensi harian

Setelah Gold dan artefak model tersedia, jalankan flow inferensi:

```bash
python -m flows.ml_inference --date 2026-11-30
```

Flow membangun fitur, menjalankan semua model di direktori run terbaru
(`lgbm-temporal-29` untuk same-day, `cell-risk-3d` untuk D-D+2), publish
`risk_prediction_daily` ke Iceberg dengan parity check, lalu sync ke Postgres
bila `DATABASE_DSN` diisi. Deployment `ml-inference-daily` berjalan 04:00 WIB.
`/health` memuat blok `predictions` dan menandai `stale` bila inference terakhir
lebih dari `PREDICTION_STALE_HOURS` (default 26 jam).

## Serving dan dashboard

API read-only membaca **Postgres** yang disalin dari Iceberg. Tanpa
`DATABASE_DSN`, API memakai Parquet Gold untuk lokal/tes. Dashboard React tersedia di `/dashboard`.

```bash
task serving-dev    # http://127.0.0.1:8000/docs
task serving-sync   # salin 4 mart dari Iceberg ke Postgres (butuh DATABASE_DSN)
task up-core        # Prefect + Postgres + API
```

Endpoint read-only: health, provinsi, hotspot harian/ringkasan, FRP, scar
bulanan/kumulatif, cuaca, kualitas udara, peta sel 0,25°, prediksi, dan
liveness.
`/health` menyertakan snapshot Iceberg dan status `stale`.
`/predictions/daily` mengembalikan 200 dengan `rows` kosong bila tabel prediksi
belum terisi; 503 hanya dipakai kalau pembacaan data gagal.
Portal HTML disajikan di `/portal` bila `src/serving/portal/index.html` ada.
Detail ada di `docs/serving.md`.

## Operasional

| Perintah | Fungsi |
|---|---|
| `task up-obs` | Prometheus, Alertmanager, Grafana, Loki, dan Alloy |
| `task backup` | Backup Postgres + Iceberg + Garage + MLflow ke `backups/` (retensi 7 harian + 4 mingguan) |
| `task restore -- --postgres ... --iceberg ...` | Restore ke DB/folder uji; lihat `docs/runbooks/recovery.md` |
| `task benchmark` | Benchmark API + Gold check, CSV dan grafik (profil lengkap: `scripts/benchmark_profile.py`; lihat `docs/benchmark.md`) |

Endpoint operasional:

- Prometheus: <http://127.0.0.1:9090>
- Alertmanager: <http://127.0.0.1:9093>
- Grafana: lewat SSO di `https://grafana.127.0.0.1.nip.io:18443`
- Loki: <http://127.0.0.1:3100> (debug lokal)
- Alloy: <http://127.0.0.1:12345> (debug lokal)
- MLflow: <http://127.0.0.1:15000>
- Runbook log: `docs/runbooks/logs.md`
- Audit log: `data/audit/access.jsonl`

`AUTH_REQUIRED` default `true` di kode, Compose VPS, dan `compose/local.override.yml`. Untuk bypass lokal yang disadari, set `AUTH_REQUIRED=false` di `.env` (gitignored) lalu recreate API. Akses SSO lokal melalui `https://app.127.0.0.1.nip.io:18443` (Authelia `https://auth.127.0.0.1.nip.io:18443`); trust root CA Caddy lokal sekali di Windows agar Chrome tanpa warning sertifikat. Untuk produksi, jalankan API hanya di belakang Caddy dan biarkan `AUTH_REQUIRED=true`.

## Struktur

- `src/` kode aplikasi
- `compose/` Compose per VM
- `docs/` arsitektur, ADR, runbook, laporan akhir, demo, testing, pemetaan spesifikasi
- `evidence/` indeks bukti F-01 sampai F-20 + `evidence/artifacts/`
- `metadata/` data contract
- `lineage/` event lineage

## Lisensi

Kode berlisensi MIT. Data pihak ketiga mengikuti lisensi masing-masing sumber.

## Aturan tim

Baca `CONTRIBUTING.md`.
