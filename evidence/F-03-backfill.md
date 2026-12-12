# F-03 — Backfill Sep–Nov 2026

Tanggal verifikasi: 2026-11-30
Environment: Windows, Docker Desktop, Python 3.13, Garage lokal,
dataset Gold 1 September–29 November 2026.

## Tujuan

Mendokumentasikan backfill data Oktober–November 2026, hasil rebuild
Silver/Gold, kualitas label, dan blocker yang masih tersisa.

## Sumber data

| Sumber | Periode | Hasil |
|---|---:|---:|
| FIRMS | Oktober 2026 | 509.011 event |
| FIRMS | November 2026 | 71.898 event |
| Open-Meteo weather | Oktober 2026 | 56.544 record |
| Open-Meteo weather | November 2026 | gagal, HTTP 400 |
| Open-Meteo air quality | November 2026 | 27.094 baris |
| MCD64A1 | Oktober 2026 | 0 granule |
| MCD64A1 | November 2026 | 0 granule |

MCD64A1 diperiksa ulang pada 29 November 2026 dan belum menghasilkan granule
untuk kedua bulan. Tanggal 30 November perlu dicek ulang sebelum retrain.

## Manifest

| Proses | Manifest |
|---|---|
| FIRMS Oktober | `bronze/firms/manifests/ingest_date=2026-11-29/run_id=20261129T103420Z-0788241b.json` |
| FIRMS November | `bronze/firms/manifests/ingest_date=2026-11-29/run_id=20261129T104043Z-0c0c32f9.json` |
| Open-Meteo Oktober | `bronze/open_meteo/manifests/ingest_date=2026-11-29/run_id=20261129T103420Z-673a6c68.json` |
| MCD64A1 Oktober gagal | `bronze/mcd64a1/manifests/ingest_date=2026-11-29/run_id=20261129T104212Z-1a3f5d6e.json` |
| MCD64A1 November gagal | `bronze/mcd64a1/manifests/ingest_date=2026-11-29/run_id=20261129T121011Z-39b8c642.json` |

Open-Meteo November weather gagal pada request archive (HTTP 400); air quality
tetap masuk. Manifest weather November tidak dipakai sebagai bukti sukses.

## Hasil Silver dan Gold

| Tabel | Baris |
|---|---:|
| Silver hotspot | 1.064.494 |
| `cell_daily` | 317.160 |
| `province_daily` | 3.420 |
| `burn_scar_monthly` | 68 |
| `risk_prediction_daily` | 4.716 |
| `hotspot_cell_day_labeled` | 79.111 |

Cakupan `cell_daily`: 1 September–29 November 2026, 90 tanggal.
Rincian prediksi: 1.192 same-day (`horizon_days=0`) + 3.524 D-D+2
(`horizon_days=2`), semuanya untuk tanggal prediksi 30 September 2026.

## Label dan kualitas data

| Pemeriksaan | Hasil |
|---|---|
| FIRMS duplicate event | 3.010 |
| FIRMS DQ status | `passed` |
| dbt build | 202/202 lulus |
| `hotspot_cell_day_labeled` incomplete | 62.834 dari 79.111 |
| Label scar September | 2.066 positif, 14.211 negatif |
| Label scar Oktober | seluruhnya incomplete |
| Label scar November | seluruhnya incomplete |
| `cell_daily.label_risk` September | 6.493 positif dari 105.720 sel-hari |
| `cell_daily.label_risk` Oktober | 471 positif dari 109.244 sel-hari |
| `cell_daily.label_risk` November | 0 positif dari 102.196 sel-hari |

Catatan: `cell_daily.label_risk` adalah label risiko berbasis aturan hotspot,
bukan pengganti label scar MCD64A1. Karena scar Oktober–November belum final,
data tersebut belum layak dipakai untuk retrain label scar.

## Perintah reproduksi

```powershell
# Bronze
python -m flows.firms_backfill --month 2026-10
python -m flows.firms_backfill --month 2026-11
python -m flows.openmeteo_backfill --month 2026-10
python -m flows.openmeteo_backfill --month 2026-11
python -m flows.burned_area_ingestion --month 2026-10
python -m flows.burned_area_ingestion --month 2026-11

# Silver
python -m batch.silver.firms normalize
python -m batch.silver.openmeteo normalize
python -m batch.silver.mcd64a1_event_evidence

# Gold
python -m batch.silver.prepare --clean
dbt build --project-dir dbt --profiles-dir dbt

# Prediksi
python -m ml.predict --model-dir data/gold/models/temporal/<run>/lgbm-temporal-29 --date 2026-09-30
python -m ml.predict --model-dir data/gold/models/cell-risk-3d/<run>/lgbm-cell-risk-3d --date 2026-09-30

# Publish dan serving
python -m batch.gold.catalog
python -m batch.gold.publish --table all --mode full --strict
python -m batch.gold.publish --check
python -m serving.sync_marts
```

## Blocker

1. **MCD64A1 Oktober–November belum tersedia**; label scar tidak lengkap.
2. **Open-Meteo weather November gagal**; fitur cuaca November belum lengkap.
3. **Model belum dilatih ulang**; prediksi masih 30 September 2026.
4. **Prediksi tanggal baru belum dibuat** setelah backfill.

## Kesimpulan

Data Oktober–November sudah masuk Silver dan Gold, dan Gold dapat dipakai untuk
serving/dashboard. Namun label scar Oktober–November belum final, sehingga
retrain model harus ditunda sampai MCD64A1 tersedia. Model dan prediksi yang
ada masih merupakan hasil training September 2026.
