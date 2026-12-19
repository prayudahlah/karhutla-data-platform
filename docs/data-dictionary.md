# Data Dictionary

Diperbarui: 2026-12-19. Dokumen ini merangkum kontrak dataset proyek; sumber detail:
- Raw/Bronze: `metadata/datasets/*.yaml`
- Gold/Silver: `docs/data-contracts/*.yml`
- Katalog runtime: `data/gold/_catalog/catalog.json` + `lineage.json`

## Prinsip

- Tipe ditulis dalam tipe logis (string, integer, double, boolean, date, timestamp); implementasi fisik Parquet/Arrow/Iceberg memakai padanan tipe tersebut.
- `nullable: true` berarti nilai null diperbolehkan; kolom tanpa keterangan nullable dianggap wajib/tidak diisi sengaja null.
- Dataset tidak memuat data pribadi; klasifikasi `public`.

## Raw / Bronze (Garage `s3://lakehouse/bronze/...`)

### `firms_hotspot_raw`

- Owner: Kelompok 8 - Batch; layer: bronze; status: implemented; klasifikasi: public
- Lokasi: `bronze/firms` - source=<SOURCE>/ingest_date=<YYYY-MM-DD>/ingest_hour=<HH>/ part-p<partition>-<offset_awal>-<offset_akhir>.jsonl
- Grain: Satu baris = satu deteksi hotspot dari satu satelit pada satu waktu akuisisi. Kunci alaminya adalah event_id.
- Refresh: polling setiap 10 menit oleh producer stream (flow FIRMS -> Redpanda -> consumer -> Garage Bronze)
- Retensi: {'topic': '7 hari di firms.hotspot.raw', 'bronze': 'tanpa batas, dikompaksi berkala di Silver'}
- Konsumen: silver_firms_hotspot (DuckDB, dedup per event_id), alerting hotspot (Telegram, filter confidence dan FRP)

| Kolom | Tipe | Deskripsi |
|---|---|---|
| `event_id` | string | sha1 dari lat|lon|acq_date|acq_time|satellite |
| `schema_version` | integer |  |
| `source` | string | contoh: ['VIIRS_NOAA20_NRT', 'VIIRS_NOAA21_NRT', 'MODIS_NRT'] |
| `satellite` | string | contoh: ['Terra', 'Aqua', 'N20', 'N21', 'SNPP'] |
| `instrument` | string | contoh: ['MODIS', 'VIIRS'] |
| `latitude` | number | degrees |
| `longitude` | number | degrees |
| `brightness` | number | Kelvin |
| `bright_t31` | number | Kelvin |
| `scan` | number |  |
| `track` | number |  |
| `acq_date` | string |  |
| `acq_time` | integer | HHMM dalam UTC |
| `acq_ts_utc` | string |  |
| `acq_wib` | string | waktu akuisisi dalam WIB |
| `confidence` | string|integer | VIIRS l/n/h |
| `frp` | number | MW |
| `daynight` | string |  |
| `version` | string |  |
| `latency_min` | number | ingested_at - acq_ts_utc |
| `ingested_at` | string |  |

### `mcd64a1_burned_area_raw`

- Owner: Kelompok 8 - Batch; layer: bronze; status: implemented; klasifikasi: public
- Lokasi: `bronze/mcd64a1` - dataset=burned_area/period=YYYY-MM/tile=<tile>/<granule>.hdf
- Grain: Satu file HDF per granule/tile per periode bulanan.
- Refresh: bulanan via deployment mcd64a1-bronze-monthly (tanggal 5)
- Retensi: tanpa batas di Bronze; Silver dapat dibangun ulang
- Konsumen: batch.silver.mcd64a1.normalize, dbt mcd64a1_burn_scar, gold.burn_scar_monthly, gold.cell_daily

| Kolom | Tipe | Deskripsi |
|---|---|---|
| `granule` | string |  |
| `tile` | string |  |
| `period` | string |  |
| `run_id` | string |  |
| `source_file` | string |  |

### `openmeteo_air_quality_raw`

- Owner: Kelompok 8 - Batch; layer: bronze; status: implemented; klasifikasi: public
- Lokasi: `bronze/open_meteo` - dataset=air_quality/ingest_date=YYYY-MM-DD/<nn>_<city>.json
- Grain: Satu objek JSON per kota per ingest_date untuk dataset air_quality.
- Refresh: harian 02:00 WIB via deployment open-meteo-bronze-daily
- Retensi: tanpa batas di Bronze; Silver dapat dibangun ulang
- Konsumen: batch.silver.openmeteo.normalize, dbt open_meteo_air_quality, gold.province_daily, gold.cell_daily

| Kolom | Tipe | Deskripsi |
|---|---|---|
| `schema_version` | integer |  |
| `batch_id` | string |  |
| `run_id` | string |  |
| `source` | string |  |
| `dataset` | string |  |
| `city` | object |  |
| `request_parameters` | object |  |
| `record_count` | integer |  |
| `response` | object | respons Open-Meteo air quality berisi hourly time-series |

### `openmeteo_weather_raw`

- Owner: Kelompok 8 - Batch; layer: bronze; status: implemented; klasifikasi: public
- Lokasi: `bronze/open_meteo` - dataset=weather/ingest_date=YYYY-MM-DD/<nn>_<city>.json
- Grain: Satu objek JSON per kota per ingest_date untuk dataset weather.
- Refresh: harian 02:00 WIB via deployment open-meteo-bronze-daily
- Retensi: tanpa batas di Bronze; Silver dapat dibangun ulang
- Konsumen: batch.silver.openmeteo.normalize, dbt open_meteo_weather, gold.province_daily, ml.training

| Kolom | Tipe | Deskripsi |
|---|---|---|
| `schema_version` | integer |  |
| `batch_id` | string |  |
| `run_id` | string |  |
| `source` | string |  |
| `dataset` | string |  |
| `city` | object |  |
| `request_parameters` | object |  |
| `record_count` | integer |  |
| `response` | object | respons Open-Meteo berisi hourly time-series |

## Silver (validated, Parquet zstd, dedup + DQ gate)

Ringkasan tabel Silver beserta kontrak detail:

| Tabel | Owner | Grain/label | Retensi/klasifikasi |
|---|---|---|---|
| `firms_hotspot` | Kelompok 8 - Yuda | Satu baris per event_id setelah dedup. | mengikuti kebijakan Silver; public |
| `hotspot_scar_label` | Kelompok 8 - Yuda | Satu baris per event_id. Setiap hotspot muncul tepat sekali, termasuk yang tidak punya scar. | mengikuti kebijakan Silver; public |
| `mcd64a1_burn_scar` | Kelompok 8 - Yuda | Satu baris per piksel terbakar per tile setelah filter bbox, memakai pixel_row dan pixel_col. | mengikuti kebijakan Silver; public |
| `open_meteo_air_quality` | Kelompok 8 - Aulia | Satu baris per provinsi, kota, dan jam setelah dedup. | mengikuti kebijakan Silver; public |
| `open_meteo_weather` | Kelompok 8 - Aulia | Satu baris per provinsi, kota, dan jam setelah dedup. | mengikuti kebijakan Silver; public |

Detail kolom lengkap setiap tabel Silver ada di `docs/data-contracts/*.yml`; normalizer Python dan DQ gate memastikan schema/baris valid sebelum tabel Silver published/DBT dipakai Gold.

## Gold (curated, Iceberg v2 canonical + Postgres serving cache)

### `cell_daily`

- Owner: Kelompok 8 - Batch; layer: gold; status: implemented; klasifikasi: public
- Grain: Satu baris per sel grid 0,25 derajat per tanggal.
- Business key: `cell_id, date`
- Retensi: mengikuti Silver; Gold selalu bisa dibangun ulang dari Silver.
- Refresh: harian setelah dbt Gold selesai (flow gold-daily 03:00 WIB; rebuild manual task gold-build)
- Lokasi: `gold/cell_daily` (local root `data/gold/published/cell_daily`; Iceberg `gold/iceberg/cell_daily`)
- Freshness: dibangun ulang setiap hari setelah Silver selesai (threshold: build Gold lebih dari 26 jam)
- Konsumen: ml training (fase berikutnya), province_daily, dashboard analitik

| Kolom | Tipe | Deskripsi |
|---|---|---|
| `cell_id` | string | indeks sel rrrr_cccc dari int_grid_cell |
| `date` | date | tanggal fitur |
| `cell_lat` | double | lintang pusat sel |
| `cell_lon` | double | bujur pusat sel |
| `province` | string | provinsi dari centroid provinsi terdekat |
| `distance_km` | double | jarak pusat sel ke centroid provinsi |
| `hotspot_count` | integer |  |
| `hotspot_kuat` | integer |  |
| `hotspot_sedang` | integer |  |
| `hotspot_lemah` | integer |  |
| `hotspot_kandidat` | integer |  |
| `hotspot_day` | integer |  |
| `hotspot_night` | integer |  |
| `frp_sum` | double |  |
| `frp_mean` | double |  |
| `frp_max` | double |  |
| `confidence_mean` | double |  |
| `gap_days_min` | integer |  |
| `scar_pixels_cum` | integer | piksel scar sampai tanggal ini |
| `scar_area_km2_cum` | double |  |
| `scar_pixels_30d` | integer |  |
| `scar_area_km2_30d` | double |  |
| `days_since_last_scar` | integer |  |
| `temp_mean` | double |  |
| `temp_max` | double |  |
| `rh_mean` | double |  |
| `rh_min` | double |  |
| `precip_sum` | double |  |
| `wind_speed_max` | double |  |
| `vpd_max` | double |  |
| `soil_moisture_mean` | double |  |
| `et0_sum` | double |  |
| `weather_hours` | integer |  |
| `weather_complete` | boolean | weather_hours >= 20 |
| `pm25_mean` | double |  |
| `pm25_max` | double |  |
| `pm10_mean` | double |  |
| `co_mean` | double |  |
| `no2_mean` | double |  |
| `so2_mean` | double |  |
| `o3_mean` | double |  |
| `aod_mean` | double |  |
| `aq_hours` | integer |  |
| `label_risk` | integer | 1 bila ada hotspot tier kuat/sedang pada D..D+2 |
| `label_hotspot_count` | integer |  |
| `label_window_end` | date |  |
| `label_complete` | boolean | false untuk dua tanggal terakhir |

### `province_daily`

- Owner: Kelompok 8 - Batch; layer: gold; status: implemented; klasifikasi: public
- Grain: Satu baris per provinsi per tanggal.
- Business key: `province, date`
- Retensi: mengikuti Silver; bisa dibangun ulang dari cell_daily.
- Refresh: harian setelah dbt Gold selesai (flow gold-daily 03:00 WIB; rebuild manual task gold-build)
- Lokasi: `gold/province_daily` (local root `data/gold/published/province_daily`; Iceberg `gold/iceberg/province_daily`)
- Freshness: mengikuti build Gold harian (threshold: tidak ada baris baru lebih dari 26 jam)
- Konsumen: FastAPI read-only, dashboard React, laporan harian

| Kolom | Tipe | Deskripsi |
|---|---|---|
| `province` | string |  |
| `date` | date |  |
| `hotspot_count` | integer |  |
| `hotspot_kuat` | integer |  |
| `hotspot_sedang` | integer |  |
| `hotspot_lemah` | integer |  |
| `hotspot_kandidat` | integer |  |
| `active_cells` | integer | jumlah sel dengan hotspot > 0 |
| `frp_sum` | double |  |
| `frp_mean` | double |  |
| `frp_max` | double |  |
| `scar_pixels_cum` | integer | piksel scar kumulatif per provinsi |
| `scar_area_km2_cum` | double |  |
| `temp_max` | double |  |
| `rh_min` | double |  |
| `precip_sum` | double |  |
| `wind_speed_max` | double |  |
| `vpd_max` | double |  |
| `weather_hours` | integer |  |
| `weather_complete` | boolean |  |
| `pm25_mean` | double |  |
| `pm25_max` | double |  |
| `freshness_at` | timestamp | ingested_at terbaru hotspot provinsi itu |

### `burn_scar_monthly`

- Owner: Kelompok 8 - Batch; layer: gold; status: implemented; klasifikasi: public
- Grain: Satu baris per bulan terbakar per provinsi.
- Business key: `burn_month, province`
- Retensi: mengikuti Silver; bisa dibangun ulang dari mcd64a1_burn_scar.
- Refresh: mengikuti refresh Gold harian setelah Silver MCD64A1 tersedia; rebuild manual task gold-build
- Lokasi: `gold/burn_scar_monthly` (local root `data/gold/published/burn_scar_monthly`; Iceberg `gold/iceberg/burn_scar_monthly`)
- Freshness: bulanan, mengikuti ingestion MCD64A1 tanggal 5 (threshold: tidak ada bulan baru setelah granule MCD64A1 tersedia)
- Konsumen: FastAPI read-only, dashboard React, laporan luas terbakar bulanan

| Kolom | Tipe | Deskripsi |
|---|---|---|
| `burn_month` | string | YYYY-MM dari MCD64A1 |
| `province` | string |  |
| `scar_pixels` | integer |  |
| `scar_area_km2` | double | scar_pixels x 0 |
| `tile_count` | integer |  |
| `qa_mean` | double |  |
| `uncertainty_mean` | double |  |
| `first_burn_date` | date |  |
| `last_burn_date` | date |  |

### `risk_prediction_daily`

- Owner: Kelompok 8 - Batch; layer: gold; status: implemented; klasifikasi: public
- Grain: Satu baris per tanggal prediksi, target date, dan sel grid.
- Business key: `date, target_date, cell_id`
- Retensi: mengikuti cell_daily; dibangun ulang oleh inference ML.
- Refresh: harian via deployment ml-inference-daily 04:00 WIB setelah gold-daily
- Lokasi: `gold/risk_prediction_daily` (local root `data/gold/published/risk_prediction_daily`; Iceberg `gold/iceberg/risk_prediction_daily`)
- Freshness: harian setelah Gold dan model inference selesai (threshold: tidak ada prediksi baru setelah Gold terbaru lebih dari 26 jam)
- Konsumen: FastAPI read-only, dashboard prediksi, laporan evaluasi model

| Kolom | Tipe | Deskripsi |
|---|---|---|
| `date` | date | tanggal prediksi D |
| `target_date` | date | akhir jendela prediksi |
| `horizon_days` | integer | 0 untuk same-day |
| `cell_id` | string | indeks sel rrrr_cccc |
| `input_record_id` | string | id baris input Gold: cell_id|tanggal_prediksi |
| `province` | string |  |
| `cell_lat` | double | lintang pusat sel |
| `cell_lon` | double | bujur pusat sel |
| `risk_score` | double | probabilitas risiko 0..1 |
| `risk_tier` | string | rendah |
| `model_version` | string |  |
| `predicted_at` | timestamp | waktu inference UTC tanpa timezone |
| `status` | string | success atau error (baris tanpa fitur wajib) |

## Catatan tipe & null

- Kolom tanggal di Parquet disimpan sebagai tipe tanggal (partisi Hive `date=YYYY-MM-DD` tetap disertakan pada pembaca DuckDB/Iceberg).
- Kolom timestamp dalam UTC pada data telemetri; `acq_ts_local`/`ts_local` menyimpan waktu lokal Asia/Jakarta.
- Nilai `risk_tier` Gold: `tinggi`/`sedang`/`rendah`; `status` prediksi: `success`/`error`; `label_risk` biner 0/1.
- Keterbatasan data yang memengaruhi null: weather November 2026 belum lengkap; label scar Oktober?November belum final karena MCD64A1 0 granule.
