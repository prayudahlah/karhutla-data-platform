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

## Update 19 Des 2026 — Paket B (F-03 selesai)

Verifikasi tambahan untuk pass criteria F-03: policy merge sumber, transformasi
incremental, dan backfill idempoten. Dokumen kebijakan: `docs/transform-policy.md`.

### 1. Policy merge FIRMS NRT -> standard (SP)

Policy terpusat:

| Prioritas | Sumber | Rank | Tie-break |
|---|---|---:|---|
| 1 | `*_SP` (standard processing) | 0 | `ingested_at desc nulls last`, lalu `source_file desc` |
| 2 | Non-NRT lain (bukan `*_NRT`) | 1 | sama |
| 3 | `*_NRT` (near-real-time) | 2 | sama |

Implementasi:
- Macro dbt `dbt/macros/firms_source_priority.sql` dipakai oleh
  `dbt/models/silver/firms_hotspot.sql` (`order by firms_source_priority(source) asc,
  ingested_at desc nulls last, source_file desc`).
- Jalur incremental `src/batch/silver/incremental.py` memakai ekspresi rank yang sama;
  unit test menyuntikkan dua baris `event_id` sama (`VIIRS_NOAA20_NRT` dan
  `VIIRS_NOAA20_SP`) dan memastikan baris SP menang meski `ingested_at`-nya lebih lama.
- `dbt compile --project-dir dbt --profiles-dir dbt --select firms_hotspot` berhasil
  mengompilasi model dengan macro tersebut; `dbt build --select firms_hotspot` ke root
  output sementara (90 partisi) lulus `PASS=5 ERROR=0` termasuk test `unique` dan
  `not_null` `event_id`/`date`.
- Catatan data saat ini: data nyata September–November 2026 hanya berisi sumber NRT
  (`VIIRS_NOAA20_NRT`, `VIIRS_NOAA21_NRT`, `MODIS_NRT`); belum ada baris SP di Bronze.
  Policy tetap diuji lewat unit test dan siap ketika revisi SP masuk.

### 2. Transformasi Silver incremental per partisi tanggal

Modul/CLI baru: `src/batch/silver/incremental.py` (task `silver-incremental` di
`Taskfile.yml`), mendukung `firms_hotspot`, `open_meteo_weather`, dan
`open_meteo_air_quality`:

- Hanya partisi `date=YYYY-MM-DD` yang diminta/berubah yang dihitung ulang; file
  partisi tanggal lain tidak disentuh.
- Output ditulis atomik (temporary file di folder partisi yang sama lalu `replace`).
- State fingerprint input normalized, jumlah baris, dan sha256 output disimpan di
  `data/silver/_state/incremental.json`; `--changed-only` melewati partisi yang tidak
  berubah.
- Business key/dedup sama dengan dbt: FIRMS `event_id` + prioritas sumber; Open-Meteo
  `(province, city, ts_utc)` + `ingestion_timestamp` terbaru lalu `run_id` terbesar.

Bukti uji pada data normalized asli (root published sementara, partisi tanggal lain
berisi sentinel):

| Dataset | Tanggal | Baris incremental | Baris referensi dbt | EXCEPT ALL (dua arah) | `--changed-only` |
|---|---:|---:|---:|---:|---|
| `firms_hotspot` | 2026-11-29 | 844 | 844 | 0 / 0 | skip 1 |
| `open_meteo_weather` | 2026-10-31 | 646 | 646 | 0 / 0 | skip 1 |
| `open_meteo_air_quality` | 2026-11-30 | 646 | 646 | 0 / 0 | skip 1 |

- Sentinel partisi tanggal lain tetap utuh (hash sama).
- Unit test: `tests/unit/test_silver_incremental.py` (3 test) lulus; mencakup
  dedup prioritas SP, partisi lain tidak tersentuh, dedup Open-Meteo, `--changed-only`,
  dan penolakan dataset tak dikenal.
- Bukti: `evidence/artifacts/f03-silver-incremental-20261219.json`.

### 3. Backfill dua kali pada rentang sama

Perintah dijalankan dua kali dengan `run_id` sama:

```powershell
python -m flows.firms_backfill --month 2026-11 --run-id 20261219T000200Z-f03backfill
python -m flows.firms_backfill --month 2026-11 --run-id 20261219T000200Z-f03backfill
```

- Keduanya `exit 0`; manifest sama
  `bronze/firms/manifests/ingest_date=2026-12-18/run_id=20261219T000200Z-f03backfill.json`;
  `windows=18`, `windows_written=0`, `windows_skipped=18`, `windows_failed=0`,
  `events_written=0`, `status=success`.
- Tidak ada objek ganda untuk periode November 2026; manifest ditimpa untuk `run_id`
  sama setelah perbaikan `overwrite=True` (lihat F-02).
- Bukti: `evidence/artifacts/f03-backfill-idempotency-20261219.json`.

### 4. Status dan blocker

Pass criteria F-03 (backfill dua kali mempertahankan hasil semantik sama; perubahan
sumber diproses sesuai policy merge) terpenuhi. Blocker sumber MCD64A1 Oktober–November
2026 tetap dicatat untuk **F-06**: label scar belum lengkap, retrain model ditahan, dan
prediksi belum dibuat ulang untuk tanggal baru.
