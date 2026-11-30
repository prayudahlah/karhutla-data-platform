# Laporan Akhir — Karhutla Data Platform

Tanggal: 30 November 2026
Branch kerja: `feat/centralized-log`
Status: siap demo; beberapa item operasional dan retrain masih tertunda.

## 1. Ringkasan

Platform ini membangun pipeline data kebakaran hutan dan lahan dari ingestion
hotspot FIRMS, cuaca/kualitas udara Open-Meteo, dan scar MCD64A1, lalu
menyajikannya sebagai Gold, model risiko, API, dan dashboard.

Yang sudah berjalan:

- Bronze → Silver → Gold dengan dbt/DuckDB.
- Gold canonical di Iceberg v2, serving cache di Postgres.
- Model risiko same-day dan D-D+2.
- API read-only, dashboard HTML, katalog, dan lineage.
- Prometheus, Alertmanager/Telegram, Grafana, Loki + Alloy.
- Auth/admin, audit log, backup/restore, dan benchmark.

## 2. Arsitektur

| Node | Isi |
|---|---|
| Stream | Redpanda, producer FIRMS, consumer, Redpanda Console |
| Batch | Prefect, MLflow, dbt/DuckDB, Feast, Gold builder |
| Core | Postgres, FastAPI, dashboard, Metabase, Caddy/Authelia, observability |

Alur utama:

```text
FIRMS/Open-Meteo/MCD64A1
        ↓
Bronze (Garage)
        ↓
Silver (Parquet normalized)
        ↓
Gold (dbt + Iceberg canonical)
        ↓
Postgres (serving cache)
        ↓
FastAPI → dashboard/portal
        ↓
ML training/inference → risk_prediction_daily
```

## 3. Data dan Gold

Periode Gold: 1 September–29 November 2026.

| Tabel | Baris |
|---|---:|
| `cell_daily` | 317.160 |
| `province_daily` | 3.420 |
| `burn_scar_monthly` | 68 |
| `risk_prediction_daily` | 4.716 |
| `hotspot_cell_day_labeled` | 79.111 |

Backfill Oktober–November:

- FIRMS Oktober 509.011 event; November 71.898 event.
- Open-Meteo Oktober 56.544 record.
- Open-Meteo November: weather gagal, air quality 27.094 baris.
- MCD64A1 Oktober/November: 0 granule.

Karena MCD64A1 belum tersedia, label scar Oktober–November belum final:
62.834 dari 79.111 sel-hari berstatus `incomplete`.

## 4. Model

### Same-day

- Target: risiko hotspot kuat/sedang pada hari D.
- Inference: 1.192 baris untuk 30 September 2026.
- Threshold dan artefak tersimpan di `data/gold/models/temporal/`.

### D-D+2

- Model: `cell-risk-3d`.
- Target: `cell_daily.label_risk` pada D..D+2.
- Fitur: 41; fitur label dan hotspot tier langsung dikeluarkan untuk
  mengurangi leakage.
- Valid PR-AUC: 0,8605.
- Test PR-AUC: 0,8154; ROC-AUC 0,9847; Brier 0,0453;
  precision@100 0,848.
- Threshold tinggi: 0,9125; status model: `candidate`.
- Prediksi: 3.524 baris untuk 30 September 2026.
- Tier: 168 tinggi, 113 sedang, 3.243 rendah.
- Retrain 30 November tercatat di MLflow: run
  `1d4de84b91b34012ad411b212ad11d5b`, artefak
  `20261130T023327Z/lgbm-cell-risk-3d`.

Catatan: target D-D+2 masih mencakup hari D, jadi model ini adalah “risiko
tiga hari termasuk hari ini”, bukan early warning murni.

## 5. Serving

- API `/predictions/daily` mendukung `horizon_days=0` dan `horizon_days=2`.
- API lokal sekarang memakai `DATABASE_DSN` ke Postgres.
- Tabel Postgres: `gold_cell_daily`, `gold_province_daily`,
  `gold_burn_scar_monthly`, `gold_risk_prediction_daily`.
- Dashboard menampilkan panel same-day dan D-D+2.
- Dashboard default memakai 30 hari terakhir dari `latest_date`; filter tersimpan di URL, ada preset 7/30/90 hari, toggle horizon, CSV, dan quick link layanan.
- Metabase **Karhutla Overview** menampilkan tren hotspot, tier risiko, top provinsi, dan prediksi terbaru; screenshot `docs/screenshots/metabase-overview.jpg`.
- Katalog dan lineage tersedia di `/catalog` dan `/lineage`.

## 6. Observability dan alert

| Komponen | Fungsi |
|---|---|
| Prometheus | scrape API, producer, consumer |
| Alertmanager | routing alert ke Telegram |
| Grafana | Karhutla Overview dan Karhutla Logs |
| Loki | penyimpanan log, retensi 7 hari |
| Alloy | collector Docker, filter project, redaksi secret |

Tiga alert Prometheus:

1. Producer down.
2. Consumer lag/freshness tinggi.
3. API error rate tinggi.

Telegram sudah diuji: 1 notifikasi Alertmanager, 0 gagal. Log terpusat sudah
diuji untuk API, producer, dan consumer; token/Authorization/password
teredaksi.

## 7. Keamanan

- SSO Authelia/Caddy untuk portal dan Grafana.
- Dependency `require_admin`/`require_user`.
- Audit akses di `data/audit/access.jsonl`.
- Secret hanya di `.env` dan file hasil render yang gitignored.
- Docker socket Alloy read-only; untuk produksi perlu socket proxy.
- Loki menyimpan log 7 hari dan meredaksi secret umum.

## 8. Backup, restore, benchmark

- Backup Postgres + Iceberg tersedia di `scripts/backup.py`.
- Restore diuji untuk 4 tabel dan Iceberg `--check`.
- Benchmark 5 sampel tersedia di `docs/benchmark-results.csv` dan
  `docs/screenshots/benchmark.png`.

## 9. Batasan

1. MCD64A1 Oktober–November belum tersedia; label scar belum final.
2. Weather November belum lengkap.
3. Model belum dilatih ulang dengan data Oktober–November.
4. Prediksi yang disajikan masih untuk 30 September 2026.
5. Role operator baru tersedia untuk `/ops/status`; job yang mengubah data belum ada.
6. Benchmark belum mewakili SLA produksi.
7. Laporan/PPT ini adalah versi demo, bukan dokumen final yang sudah
   disetujui.

## 10. Next step

1. Review/merge PR #26, lalu PR `feat/cell-risk-3d` dan
   `feat/centralized-log`.
2. Setelah MCD64A1 tersedia: rebuild label, retrain, evaluasi, dan buat
   prediksi tanggal terbaru.
3. Lengkapi benchmark/SLA dan deploy VM produksi.
4. Tambahkan job operator yang mengubah data bila dibutuhkan.

## 11. Evidence

- `evidence/README.md`
- `evidence/F-02-openmeteo-bronze.md`
- `evidence/F-03-backfill.md`
- `evidence/F-07-iceberg.md`
- `docs/benchmark-results.csv`
- `docs/screenshots/benchmark.png`
- `docs/demo.md`
