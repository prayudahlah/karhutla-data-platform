# F-12 — Integrasi Inference ML (Prediksi Terkini)

Tanggal verifikasi ulang: 2026-12-19 (Paket E).
Artefak: `evidence/artifacts/f12-predictions-20261219.json`.

## Data aktual per 2026-12-19

`/health` API (snapshot lokal):

- `latest_date`: `2026-11-29`
- `predictions.rows`: **8.430** baris
- `predictions.latest_date`: `2026-11-29`
- `predictions.latest_target_date`: `2026-12-01`
- `predictions.latest_predicted_at`: `2026-12-18T21:35:30.551554`
- `predictions.stale`: **false** (umur < 26 jam pada saat verifikasi)

Rekonsiliasi API `/predictions/daily` (dipaginasi `limit=1000`) dengan query
agregat Postgres `gold_risk_prediction_daily`:

| Snapshot tanggal (`date`) | Horizon | Model version | Rows API | Rows SQL | Score sum API | Score sum SQL | Status |
|---|---:|---|---:|---:|---:|---:|---|
| 2026-11-29 | 0 (same-day) | `20261122T072446Z/lgbm-temporal-29` | **190** | 190 | 10,436687 | 10,436687 | success |
| 2026-11-29 | 2 (D-D+2) | `20261130T023327Z/lgbm-cell-risk-3d` | **3.524** | 3.524 | 31,852775 | 31,852775 | success |
| 2026-09-30 | 0 + 2 (snapshot historis) | model lama | — | 4.716 | — | — | tersimpan |

Total tabel = 4.716 (snapshot 30 Sep 2026) + 190 + 3.524 = **8.430 baris**,
konsisten dengan `predictions.rows` di `/health` dan event lineage
`ml.inference` `2026-11-29`.

Setiap baris prediksi memuat kolom kontrak: `input_record_id` (mis.
`0008_0183|2026-11-29`), `model_version`, `predicted_at`, `risk_score`,
`risk_tier`, `status` (`success`); contoh sample rows ada di artefak JSON.
`raw` file prediksi tersimpan di
`data/gold/published/risk_prediction_daily/date=2026-11-29/part-00000.parquet`
dan tabel Postgres.

## Catatan jujur & residual

- Evidence README lama mencampur angka 30 Sep 2026 (4.716 / 1.192+3.524) dengan
  snapshot lokal 2026-11-29; dokumen ini mengambil angka aktual dari API/SQL.
- Screenshot lama `docs/screenshots/same-day-inference.jpg` dan
  `prediction-table-end-to-end.jpg` adalah bukti historis 30 Sep; bukti terkini
  berupa artefak JSON API/agregat SQL (tidak ada screenshot baru pada Paket E).
- Retrain model tetap ditahan karena blocker F-06 (scar MCD64A1 Okt–Nov belum
  tersedia); prediksi 2026-11-29 memakai model yang sudah ada.
- Same-day/weather Desember tidak tersedia; model D-D+2 tetap berjalan dengan
  fitur yang ada.

## Kesimpulan

Pass criteria F-12 terpenuhi: scheduled batch inference menghasilkan prediksi
yang dapat dikaitkan ke `input_record_id` dan `model_version`, dengan
`predicted_at`, score/tier, dan `status`; prediksi 2026-11-29 terverifikasi di
API, Postgres, dan Parquet; stale=false.
