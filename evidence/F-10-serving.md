# F-10 — Serving SQL dan Interface API

Tanggal verifikasi ulang: 2026-12-19 (Paket E).
Artefak contoh request-response: `evidence/artifacts/f10-api-examples-20261219.json`.

## Ringkasan verifikasi

- 4 mart Postgres (`gold_cell_daily`, `gold_province_daily`,
  `gold_burn_scar_monthly`, `gold_risk_prediction_daily`) disinkronkan dari
  snapshot Iceberg aktif (`sync_marts`), dibaca API read-only.
- SQL eksplisit tersedia di `sql/gold/serving_marts.sql` dan dokumentasi
  endpoint/parameter/status code/freshness di `docs/serving.md`; OpenAPI
  tersedia di `/openapi.json` dan `/docs`.
- Contoh nyata 19 Des 2026 (semua dari API lokal `:8010`, tanpa secret):

| Request | Status | Catatan |
|---|---:|---|
| `GET /health` | 200 | row counts 317.160 / 3.420 / 68, prediksi 8.430, `iceberg.stale=false`, `predictions.stale=false` |
| `GET /meta/provinces?limit=5` | 200 | daftar provinsi |
| `GET /hotspots/daily?start=2026-11-29&end=2026-11-29&limit=5` | 200 | hotspot harian per tier |
| `GET /hotspots/summary?start=2026-09-01&end=2026-09-02` | 200 | 38 provinsi; total hotspot 42.703, FRP 496.474,24 |
| `GET /frp/daily?...` | 200 | FRP harian |
| `GET /burn-scar/monthly?limit=3` | 200 | scar bulanan |
| `GET /weather/daily?...`, `/air-quality/daily?...` | 200 | cuaca & kualitas udara |
| `GET /predictions/daily?date=2026-11-29&horizon_days=0&limit=3` | 200 | same-day, total 190 baris |
| `GET /predictions/daily?date=2026-11-29&horizon_days=2&limit=3` | 200 | D-D+2, total 3.524 baris |
| `GET /cells/hotspots?date=2026-11-29&limit=3` | 200 | peta sel grid |
| `GET /predictions/daily?date=invalid` | **400** | body error validasi parameter (bukan 422/500) |

Contoh request/response JSON lengkap (baris dipotong maks 3 untuk artefak) ada
di `evidence/artifacts/f10-api-examples-20261219.json`.

## Perubahan/pembaruan

- `docs/serving.md` diperbarui: angka prediksi tidak lagi hanya 30 Sep 2026;
  total tabel `risk_prediction_daily` per 2026-12-19 adalah 8.430 baris
  (4.716 snapshot 30 Sep 2026 + 3.714 snapshot 2026-11-29: 190 same-day + 3.524
  D-D+2), sesuai `/health` dan query agregat Postgres.
- Ditambahkan contoh request-response nyata (termasuk status 400 tanggal invalid)
  dan tautan artefak F-10.

## Kesimpulan

Pass criteria F-10 tetap terpenuhi: minimal 5 query/mart dan 3 endpoint read-only
(aktual 13 endpoint), query SQL dan API menghasilkan data sesuai, input tanggal
invalid menghasilkan error 400, dokumentasi/OpenAPI/freshness tersedia.
