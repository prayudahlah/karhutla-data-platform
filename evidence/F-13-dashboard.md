# F-13 — Dashboard, Portal, dan Rekonsiliasi API vs SQL

Tanggal verifikasi: 2026-12-19 (Paket E).
Artefak: `evidence/artifacts/f13-reconciliation-walkthrough-20261219.json`.

## 1. Walkthrough halaman

Semua halaman diakses dari API lokal `http://127.0.0.1:8010` (tanpa secret):

| Path | Status | Content-Type | Ukuran | Catatan |
|---|---:|---|---:|---|
| `/` | 200 | HTML | 2.765 B | halaman/portal |
| `/dashboard` | 200 | HTML | 2.880 B | dashboard React aktif (memuat aset dashboard) |
| `/peta` | 200 | HTML | 2.499 B | peta sel |
| `/catalog` | 200 | HTML | 27.645 B | katalog 4 tabel + metadata/lineage |
| `/lineage` | 200 | HTML | 8.513 B | graf lineage + event run/job |

Halaman dashboard memuat panel same-day dan D-D+2; data panel berasal dari API
serving yang membaca Postgres/Parquet, bukan data statis.

## 2. Rekonsiliasi API vs SQL — 2 rentang tanggal (hotspot/FRP)

Sumber SQL: DuckDB membaca Parquet Gold published
`data/gold/published/province_daily/date=*/data_0.parquet`; API:
`GET /hotspots/summary?start=...&end=...` (dijumlahkan per provinsi).

| Rentang | Provinsi | API hotspot | SQL hotspot | Match | API FRP sum | SQL FRP sum | Δ FRP |
|---|---:|---:|---:|---|---:|---:|---:|
| 2026-09-01..2026-09-02 | 38 | 42.703 | 42.703 | ✅ | 496.474,24 | 496.474,24 | 0,00 |
| 2026-11-28..2026-11-29 | 38 | 3.018 | 3.018 | ✅ | 27.889,24 | 27.889,24 | 0,00 |

## 3. Rekonsiliasi API vs SQL — 2 horizon prediksi

Sumber SQL: DuckDB membaca Parquet Gold published
`risk_prediction_daily/date=*/part-*.parquet` untuk `date=2026-11-29`; API:
`GET /predictions/daily?date=2026-11-29&horizon_days=...` dipaginasi.

| Horizon | API total | SQL count | Match | API score sum | SQL score sum | Δ score |
|---|---:|---:|---|---:|---:|---:|
| 0 (same-day) | 190 | 190 | ✅ | 10,436687 | 10,436687 | 0,000000 |
| 2 (D-D+2) | 3.524 | 3.524 | ✅ | 31,852775 | 31,852775 | 0,000000 |

Unit test yang mendukung: `test_hotspot_api_matches_sql_for_two_ranges`,
`test_predictions_api_matches_sql_for_both_horizons` di
`tests/unit/test_serving_api.py`; full suite Paket E lulus exit 0.

## 4. Kesimpulan

Pass criteria F-13 terpenuhi: dashboard/portal dapat diakses dan menampilkan
kontrol/panel prediksi same-day & D-D+2; rekonsiliasi API vs SQL pada 2 rentang
tanggal dan 2 horizon prediksi cocok sempurna (0 selisih).
