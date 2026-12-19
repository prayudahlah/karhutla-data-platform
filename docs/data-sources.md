# Sumber Data

Diperbarui: 2026-12-19 (Paket E/F). Semua dataset proyek berasal dari sumber
publik NASA/Open-Meteo; **tidak ada data sintetis** untuk dataset. Data mentah
tidak di-commit ke repository dan kredensial hanya berada di `.env` yang
gitignored.

## Ringkasan sumber

| Sumber | Jenis | Frekuensi refresh | Lisensi/atribusi | Volume & cakupan terverifikasi | Status/keterbatasan |
|---|---|---|---|---|---|
| **NASA FIRMS** (FIRMS Area API, mendukung MODIS/VIIRS NRT) | Stream near-real-time (polling), JSON per hotspot | Producer polling tiap 10 menit, lookback 2 hari (`firms_stream.py`); backfill bulanan | Data terbuka NASA FIRMS; atribusi NASA FIRMS; gunakan `FIRMS_MAP_KEY` pribadi dan patuhi batas API | Snapshot normalized 19 Des 2026: **1.067.504** baris ditulis, **1.064.494** `event_id` unik setelah dedup (3.010 duplikat); sumber VIIRS_NOAA20_NRT 486.856 unik / 487.996 baris, VIIRS_NOAA21_NRT 478.510 / 480.062, MODIS_NRT 99.128 / 99.446. Cakupan Silver/Gold 1 Sep–29 Nov 2026, grid 0,25° | Sumber utama fitur hotspot dan label ML; NRT dapat direvisi oleh produk standard; latensi acquisitions bervariasi (median jam-an). Event NRT saja di data historis—policy merge SP>NRT sudah ada dan diuji unit test |
| **Open-Meteo Weather** (forecast + historical archive API) | Batch JSON per kota/provinsi | Harian 02:00 WIB via `open-meteo-bronze-daily`; backfill bulanan manual | Data Open-Meteo gratis untuk penggunaan non-komersial dengan atribusi; cek ketentuan API Open-Meteo sebelum penggunaan komersial | Forecast harian 38 lokasi (level provinsi); record bulanan Oktober 2026 **56.544** record; snapshot DQ terbaru run `f09-silver-openmeteo-20261219b`: **82.992** baris weather (input=normalized, 0 rejected) | Backfill weather November 2026 gagal HTTP 400 dari endpoint archive (dicatat di F-03); forecast harian tetap berjalan; fitur cuaca November tidak lengkap untuk training/backfill |
| **Open-Meteo Air Quality** (forecast + archive API) | Batch JSON per kota/provinsi | Harian 02:00 WIB via `open-meteo-bronze-daily`; backfill bulanan manual | Sama dengan Open-Meteo (atribusi, cek ketentuan API) | Snapshot DQ terbaru run `f09-silver-openmeteo-20261219b`: **106.032** baris air quality (0 rejected); November backfill 27.094 baris; cakupan s/d 2026-11-30 | Digunakan untuk fitur kualitas udara (PM2.5/PM10/CO/NO2/SO2/O3/AOD) pada grid/provinsi |
| **NASA MCD64A1** (burned area HDF granule via NASA CMR/LAADS) | Batch biner HDF per tile/bulan | Bulanan via `mcd64a1-bronze-monthly` (tanggal 5) | Data NASA LP DAAC/Earthdata terbuka; atribusi/kutipan MCD64A1 sesuai ketentuan NASA; token Earthdata di `.env` (`EARTHDATA_TOKEN`) | Granule Agustus–September 2026 tersedia; **Oktober–November 2026 = 0 granule** saat pemeriksaan | **Blocker F-06:** label scar Oktober–November belum lengkap; MCD64A1 tidak dipakai untuk klaim final; retrain model ditahan sampai granule tersedia |
| **Approved reference/static files** (grid/provinsi/kota) | File referensi di repo (`resources/`) | Statis | Data administratif Indonesia, hanya untuk referensi lokasi/grid | `indonesia_provinces.csv` 38 provinsi; grid 0,25°; bbox 95,-11,141,6 | Bukan data sintetis; tidak mengandung data pribadi |

## Alur dan lokasi

- **Bronze (raw):** Garage bucket `lakehouse`, prefix `bronze/firms`,
  `bronze/open_meteo`, `bronze/mcd64a1`; manifest per run memuat `run_id`,
  `source`, `ingest_time`, jumlah objek/record, checksum/sha256 per objek.
  Metadata kontrak: `metadata/datasets/*.yaml`.
- **Silver (validated):** normalisasi + DQ gate + dedup ke Parquet zstd
  (`data/silver/_normalized`, `data/silver/published`, dan mirror Garage);
  laporan DQ `silver/_dq/...`; quarantine kosong pada run final.
- **Gold (curated):** dbt + DuckDB → Parquet staging →
  Iceberg v2 canonical (`data/gold/_iceberg`, mirror Garage
  `s3://lakehouse/gold/iceberg`) → Postgres serving cache
  (`gold_cell_daily`, `gold_province_daily`, `gold_burn_scar_monthly`,
  `gold_risk_prediction_daily`).
- **Kontrak skema:** `docs/data-contracts/*.yml` (Gold/Silver) dan
  `metadata/datasets/*.yaml` (raw); kamus ringkas di
  `docs/data-dictionary.md`.

## Lisensi dan atribusi

Kode repository berlisensi MIT (`LICENSE`). Data pihak ketiga tetap mengikuti
lisensi/ketentuan sumber masing-masing: NASA FIRMS, NASA Earthdata/MCD64A1, dan
Open-Meteo. Setiap publikasi/demo yang menampilkan data harus mencantumkan
atribusi sumber; jangan mengklaim kepemilikan data mentah. Kredensial API
(`FIRMS_MAP_KEY`, `EARTHDATA_TOKEN`, kredensial Garage/Postgres/Telegram) tidak
pernah disimpan di repo; hanya placeholder di `.env.example`.

## Keterbatasan yang diakui

1. **MCD64A1 Oktober–November 2026 belum tersedia** → label scar belum final
   (62.834 dari 79.111 sel-hari labeled berstatus incomplete pada audit
   sebelumnya); model belum dilatih ulang dengan data Oktober–November dan
   prediksi terakhir adalah snapshot 2026-11-29.
2. **Open-Meteo weather November** mengalami HTTP 400 pada backfill archive;
   data forecast harian tetap tersedia tetapi fitur historis November tidak
   lengkap.
3. **FIRMS NRT** dapat direvisi oleh standard processing (SP); policy merge
   SP>non-NRT>NRT sudah diterapkan di dbt/Silver incremental dan diuji dengan
   data sintetis unit test (bukan dataset), tetapi data historis saat ini hanya
   berisi NRT.
4. **Event latency** FIRMS bervariasi (p50 ~3,5 jam, p95 ~28 jam pada sampel
   spool 5.158 event Des 2026) karena lookback/sumber, bukan SLA.
5. **Tidak ada data sintetis untuk dataset**; data uji fault injection/DLQ
   memakai salinan event asli yang dimodifikasi di topik/prefix terisolasi dan
   didokumentasikan di `evidence/F-04-streaming.md`, `F-05-late-dlq.md`.
