# F-09 — Metadata, Ownership, dan Lineage

Tanggal verifikasi: 2026-12-19 (Paket D)
Bukti terstruktur: `evidence/artifacts/f09-lineage-chain-20261219.json`,
`f09-catalog-metadata-20261219.json`, `f09-lineage-events-excerpt.jsonl`.

## 1. Rantai lineage nyata Bronze → Silver → Gold → Consumer

Semua event diambil dari `lineage/events.jsonl` hasil job nyata dan dicek
konektivitas input/output-nya oleh skrip bukti (`all_checks_passed=true`):

| Tahap | Job | `run_id` | Input → Output | Manifest / bukti | Status |
|---|---|---|---|---|---|
| Bronze | `bronze.open_meteo.ingest` | `20261218T210607Z-e2f2e8ea` | `api.open-meteo.weather`, `api.open-meteo.air_quality` → `bronze.open_meteo.weather`, `bronze.open_meteo.air_quality` | Manifest `bronze/open_meteo/manifests/ingest_date=2026-12-18/run_id=20261218T210607Z-e2f2e8ea.json` (38 kota, 76 objek, 5.472 record). Objek backfill yang dibaca Silver berada di path `run_id=backfill` dengan manifest `20261129T103420Z-673a6c68` (76 objek, 56.544 record) dan `20261129T104041Z-b25a3624`; keduanya menulis dataset Bronze yang sama. | success |
| Silver | `silver.open_meteo.normalize` | `f09-silver-openmeteo-20261219b` | `bronze.open_meteo.weather`, `bronze.open_meteo.air_quality` → `silver.open_meteo.weather`, `silver.open_meteo.air_quality` | Manifest lokal `data/silver/manifests/run_id=f09-silver-openmeteo-20261219b.json`; DQ report `silver/_dq/open_meteo/dataset=.../run_id=f09-silver-openmeteo-20261219b.json`; job nyata memproses **260 objek backfill** → weather 82.992 baris, air quality 106.032 baris (input = normalized = accepted; 0 rejected, 0 duplikat). | success |
| Gold | `gold.daily` | `65f8ce7e-fbfc-4884-928d-c462c54c738d` | `silver.firms.hotspot`, `silver.open_meteo.weather`, `silver.open_meteo.air_quality`, `silver.mcd64a1.burn_scar` → `gold.cell_daily`, `gold.province_daily`, `gold.burn_scar_monthly` | `data/gold/_catalog/catalog.json` & `lineage.json` memakai `run_id` yang sama; `published_rows=329078`, published + synced true. | success |
| Consumer | `ml.inference` | `2026-11-29` | `gold.cell_daily`, `gold.ml_feature_cell_day` → `gold.risk_prediction_daily` | Event mencatat consumer `serving.postgres`, `fastapi`, `dashboard-react`; model version same-day + D-D+2; output adalah prediksi yang dibaca API/serving. | success |

Pemeriksaan otomatis pada artefak rantai:

- `bronze_outputs_feed_silver_inputs = true`
- `silver_outputs_feed_gold_inputs = true`
- `gold_outputs_feed_ml_inputs = true`
- `catalog_run_id_matches_gold_event = true`
- `lineage_run_id_matches_catalog = true`

Catatan jujur: percobaan pertama normalizer dengan `--run-id 20261129T103420Z-673a6c68`
menghasilkan 0 objek karena objek backfill berada di path `run_id=backfill`;
`lineage/events.jsonl` mencatat event gagal `f09-silver-openmeteo-20261219`
(kegagalan nyata DQ gate) lalu percobaan kedua `--run-id backfill` sukses
(`f09-silver-openmeteo-20261219b`). Semua event (termasuk yang gagal) disertakan
di `lineage.json`; artefak rantai memilih event success.

## 2. Katalog dan metadata

### Gold (`data/gold/_catalog/catalog.json`)

- 4 tabel: `cell_daily`, `province_daily`, `burn_scar_monthly`,
  `risk_prediction_daily`; `run_id=65f8ce7e-fbfc-4884-928d-c462c54c738d`.
- Field baru `refresh_schedule` ditambahkan ke kontrak `docs/data-contracts/*.yml`
  dan `CATALOG_FIELDS` di `src/batch/gold/catalog.py`, sehingga setiap tabel kini
  memuat: `owner`, `layer`, `status`, `classification`, `retention`,
  `refresh_schedule`, `freshness`, `location`, `consumers`, `grain`,
  `business_key`, `quality_rules`, `schema`.
- `data/gold/_catalog/lineage.json` sekarang menyertakan `event_count=18` dan
  daftar `events` (event lineage nyata dengan `run_id`, `job`, `inputs`,
  `outputs`, `consumers`, `status`, timestamp) di samping 13 node/13 edge graf
  dataset Bronze→Silver→Gold. Ini membuat lineage per-run tersedia di katalog,
  bukan hanya log JSONL.

### Raw (`metadata/datasets/*.yaml`, 4 dataset)

Keempat kontrak (`firms_hotspot_raw`, `mcd64a1_burned_area_raw`,
`openmeteo_air_quality_raw`, `openmeteo_weather_raw`) diseragamkan dan kini
memuat field wajib: `name`, `owner` (`Kelompok 8 - Batch`), `layer`, `status`
(`implemented`), `location`, `format`, `grain`, `schema`, `freshness`,
`refresh_schedule`, `retention`, `classification`, `quality_rules`, `consumers`,
`lineage`, `owner_contact`.

Jadwal refresh yang didokumentasikan:

- FIRMS: polling 10 menit oleh producer stream.
- Open-Meteo weather/air quality: harian 02:00 WIB via `open-meteo-bronze-daily`.
- MCD64A1: bulanan via `mcd64a1-bronze-monthly` (tanggal 5).
- Gold: `cell_daily`/`province_daily` setelah dbt Gold selesai (flow `gold-daily`
  03:00 WIB / rebuild manual); `burn_scar_monthly` mengikuti refresh Gold harian
  setelah Silver MCD64A1 tersedia; `risk_prediction_daily` harian via
  `ml-inference-daily` 04:00 WIB.

## 3. Perubahan kode & test

- `src/batch/gold/catalog.py`: `refresh_schedule` masuk `CATALOG_FIELDS`;
  `load_lineage_events`; `build_lineage(..., events_path=...)` menyertakan
  `events`/`event_count`; CLI `--events` default `lineage/events.jsonl`.
- `docs/data-contracts/{cell_daily,province_daily,burn_scar_monthly,risk_prediction_daily}.yml`:
  field `refresh_schedule`.
- `metadata/datasets/*.yaml`: normalisasi field & owner + jadwal refresh + lineage.
- `tests/unit/test_metadata.py`: 2 test metadata raw & kontrak Gold.
- `tests/unit/test_gold_catalog.py`: tambah assertion `refresh_schedule` + 2 test
  event lineage.
- Regenerasi katalog: `python -m batch.gold.catalog --run-id 65f8ce7e-fbfc-4884-928d-c462c54c738d`
  → 4 tabel, 13 node, 13 edge, 18 event.

## 4. Reproduksi

```powershell
# normalisasi Silver Open-Meteo dari Bronze backfill (job nyata)
python -c "from dotenv import load_dotenv; load_dotenv('.env'); from batch.silver.openmeteo import main; raise SystemExit(main(['normalize','--run-id','backfill','--silver-run-id','f09-silver-openmeteo-20261219b']))"

# regenerasi katalog + lineage per-run
python -m batch.gold.catalog --run-id 65f8ce7e-fbfc-4884-928d-c462c54c738d

# test
pytest -q tests/unit/test_metadata.py tests/unit/test_gold_catalog.py tests/unit/test_lineage.py
```

## Kesimpulan

Pass criteria F-09 terpenuhi: ada satu jalur lineage lengkap Bronze → Silver →
Gold → Consumer dengan `run_id` tiap job yang cocok dengan manifest/katalog,
dan metadata owner/skema/klasifikasi/retensi/refresh/lokasi/consumer tersedia
konsisten untuk 4 tabel Gold dan 4 dataset raw.
