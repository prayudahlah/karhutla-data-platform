# F-09 — Metadata, Ownership, dan Lineage

Tanggal verifikasi: 2026-12-19 (Paket D); pembaruan live: 2026-12-20
Bukti terstruktur terkini: `evidence/artifacts/f09-lineage-current-20261220.json`,
`evidence/artifacts/f09-catalog-current-20261220.json`.
Bukti historis Paket D tetap dipertahankan: `evidence/artifacts/f09-lineage-chain-20261219.json`,
`f09-catalog-metadata-20261219.json`, `f09-lineage-events-excerpt.jsonl`.

## 0. Pembaruan live 2026-12-20 (perbaikan refresh katalog & tampilan)

- Ditemukan regresi: `flows/batch_daily.py::refresh_catalog()` memanggil
  `build_lineage` tanpa `events_path`, sehingga setiap `gold-daily` menimpa
  `data/gold/_catalog/lineage.json` dan menghapus `events`/`event_count`.
  Katalog live sempat hanya berisi graf 13 node/13 edge tanpa event.
- Perbaikan: `flows/batch_daily.py` menambah `_events_path()` (membaca
  `LINEAGE_LOG_PATH` atau default `lineage/events.jsonl`) dan meneruskan path
  event ke `build_lineage`; return task `refresh_catalog` menyertakan `event_count`.
- Regresi test: `tests/unit/test_batch_daily_flow.py::test_refresh_catalog_preserves_lineage_events`
  memverifikasi refresh flow tetap menulis `event_count` + `events`.
- Kondisi live setelah regenerasi (`run_id=8a7db86b-06d9-40eb-8da7-dcad7732bc9c`):
  katalog 4 tabel, `lineage.json` 13 node/13 edge, **22 event = 18 sukses + 4 gagal**
  (job: `ml.inference` 10, `gold.daily` 8, `bronze.open_meteo.ingest` 2,
  `silver.open_meteo.normalize` 2). `lineage.json.events` identik dengan
  `lineage/events.jsonl`, `catalog.run_id == lineage.run_id`, event `gold.daily`
  sukses untuk run tersebut ada, dan semua check benar di
  `evidence/artifacts/f09-lineage-current-20261220.json` (`all_checks_passed=true`).
- `/lineage` (React dan `?klasik=1`) kini menampilkan bagian **Aktivitas run**:
  waktu, job/status, `run_id`, input → output, consumer, dengan ringkasan
  jumlah event/sukses/gagal; payload React menyertakan `events` dan `event_counts`.
  Bila events belum ada, halaman menampilkan notice dan arahan regenerasi.
- Katalog live juga memuat `raw_datasets` (4 dataset raw: `firms_hotspot_raw`,
  `mcd64a1_burned_area_raw`, `openmeteo_air_quality_raw`, `openmeteo_weather_raw`).
  Metadata `location.publish.iceberg_warehouse` di 4 kontrak diperbarui dari
  `"local (Garage path untested)"` menjadi `"s3://lakehouse/gold/iceberg (mirror Garage)"`
  dan `uploader` menjadi `"python -m batch.gold.garage_sync iceberg"`; katalog
  diregenerasi. `/catalog` (React dan `?klasik=1`) menampilkan bagian
  **Dataset raw (Bronze)** dengan owner, klasifikasi, retensi, jadwal refresh,
  lokasi, dan jumlah kolom; detail `/catalog/<nama-raw>` menampilkan metadata,
  lineage, kualitas, dan skema. Semua check di
  `evidence/artifacts/f09-catalog-current-20261220.json` benar (`all_checks_passed=true`).
- Catatan historis: angka 18 event dan `run_id=65f8ce7e-fbfc-4884-928d-c462c54c738d`
  di bagian 1–4 adalah snapshot 19 Des 2026 02:11 UTC; setelah `gold-daily`
  malamnya katalog live berpindah ke run `8a7db86b...`, lalu events dipulihkan
  dengan perbaikan ini. Artefak 19 Des tidak dihapus.

## 1. Rantai lineage nyata Bronze → Silver → Gold → Consumer

Semua event diambil dari `lineage/events.jsonl` hasil job nyata dan dicek
konektivitas input/output-nya oleh skrip bukti (`all_checks_passed=true`):

| Tahap | Job | `run_id` | Input → Output | Manifest / bukti | Status |
|---|---|---|---|---|---|
| Bronze | `bronze.open_meteo.ingest` | `20261218T210607Z-e2f2e8ea` | `api.open-meteo.weather`, `api.open-meteo.air_quality` → `bronze.open_meteo.weather`, `bronze.open_meteo.air_quality` | Manifest `bronze/open_meteo/manifests/ingest_date=2026-12-18/run_id=20261218T210607Z-e2f2e8ea.json` (38 kota, 76 objek, 5.472 record). Objek backfill yang dibaca Silver berada di path `run_id=backfill` dengan manifest `20261129T103420Z-673a6c68` (76 objek, 56.544 record) dan `20261129T104041Z-b25a3624`; keduanya menulis dataset Bronze yang sama. | success |
| Silver | `silver.open_meteo.normalize` | `f09-silver-openmeteo-20261219b` | `bronze.open_meteo.weather`, `bronze.open_meteo.air_quality` → `silver.open_meteo.weather`, `silver.open_meteo.air_quality` | Manifest lokal `data/silver/manifests/run_id=f09-silver-openmeteo-20261219b.json`; DQ report `silver/_dq/open_meteo/dataset=.../run_id=f09-silver-openmeteo-20261219b.json`; job nyata memproses **260 objek backfill** → weather 82.992 baris, air quality 106.032 baris (input = normalized = accepted; 0 rejected, 0 duplikat). | success |
| Gold | `gold.daily` | `65f8ce7e-fbfc-4884-928d-c462c54c738d` | `silver.firms.hotspot`, `silver.open_meteo.weather`, `silver.open_meteo.air_quality`, `silver.mcd64a1.burn_scar` → `gold.cell_daily`, `gold.province_daily`, `gold.burn_scar_monthly` | Snapshot 19 Des: `data/gold/_catalog/catalog.json` & `lineage.json` memakai `run_id` yang sama; `published_rows=329078`, published + synced true. Run Gold live 20 Des: `8a7db86b-06d9-40eb-8da7-dcad7732bc9c`. | success |
| Consumer | `ml.inference` | `2026-11-29` | `gold.cell_daily`, `gold.ml_feature_cell_day` → `gold.risk_prediction_daily` | Event mencatat consumer `serving.postgres`, `fastapi`, `dashboard-react`; model version same-day + D-D+2; output adalah prediksi yang dibaca API/serving. | success |

Pemeriksaan otomatis pada artefak rantai historis:

- `bronze_outputs_feed_silver_inputs = true`
- `silver_outputs_feed_gold_inputs = true`
- `gold_outputs_feed_ml_inputs = true`
- `catalog_run_id_matches_gold_event = true`
- `lineage_run_id_matches_catalog = true`

Catatan jujur rantai: rantai ini bersifat **dataset-level dengan `run_id` per job**,
bukan satu `run_id` tunggal end-to-end. Percobaan pertama normalizer dengan
`--run-id 20261129T103420Z-673a6c68` menghasilkan 0 objek karena objek backfill
berada di path `run_id=backfill`; `lineage/events.jsonl` mencatat event gagal
`f09-silver-openmeteo-20261219` (kegagalan nyata DQ gate) lalu percobaan kedua
`--run-id backfill` sukses (`f09-silver-openmeteo-20261219b`). Semua event
(termasuk yang gagal) disertakan di `lineage.json`; artefak rantai memilih event
success. Backfill Bronze belum punya event lineage sendiri; manifest dan event
harian dipakai untuk menghubungkan dataset.

## 2. Katalog dan metadata

### Gold (`data/gold/_catalog/catalog.json`)

- 4 tabel: `cell_daily`, `province_daily`, `burn_scar_monthly`,
  `risk_prediction_daily`; snapshot 19 Des `run_id=65f8ce7e-fbfc-4884-928d-c462c54c738d`,
  live 20 Des `run_id=8a7db86b-06d9-40eb-8da7-dcad7732bc9c` (sama dengan `lineage.json`).
- Field baru `refresh_schedule` ditambahkan ke kontrak `docs/data-contracts/*.yml`
  dan `CATALOG_FIELDS` di `src/batch/gold/catalog.py`, sehingga setiap tabel kini
  memuat: `owner`, `layer`, `status`, `classification`, `retention`,
  `refresh_schedule`, `freshness`, `location`, `consumers`, `grain`,
  `business_key`, `quality_rules`, `schema`.
- `data/gold/_catalog/lineage.json` menyertakan `event_count` + daftar `events`
  (snapshot 19 Des: **18 event** saat Paket D; live 20 Des setelah perbaikan
  refresh: **22 event = 18 sukses + 4 gagal**) — event lineage nyata dengan
  `run_id`, `job`, `inputs`, `outputs`, `consumers`, `status`, timestamp — di
  samping 13 node/13 edge graf dataset Bronze→Silver→Gold. Ini membuat lineage
  per-run tersedia di katalog, bukan hanya log JSONL; refresh flow `gold-daily`
  kini mempertahankannya.

### Raw (`metadata/datasets/*.yaml`, 4 dataset)

Keempat kontrak (`firms_hotspot_raw`, `mcd64a1_burned_area_raw`,
`openmeteo_air_quality_raw`, `openmeteo_weather_raw`) diseragamkan dan kini
memuat field wajib: `name`, `owner` (`Kelompok 8 - Batch`), `layer`, `status`
(`implemented`), `location`, `format`, `grain`, `schema`, `freshness`,
`refresh_schedule`, `retention`, `classification`, `quality_rules`, `consumers`,
`lineage`, `owner_contact`. Keempat metadata raw juga disertakan di
`data/gold/_catalog/catalog.json` (`raw_datasets`, `raw_dataset_count=4`) dan
tampil di `/catalog`.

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
- `flows/batch_daily.py`: `_events_path()` + `refresh_catalog()` meneruskan
  `events_path` (env `LINEAGE_LOG_PATH` atau default) dan mengembalikan
  `event_count`; regresi test di `tests/unit/test_batch_daily_flow.py`.
- `docs/data-contracts/{cell_daily,province_daily,burn_scar_monthly,risk_prediction_daily}.yml`:
  field `refresh_schedule`.
- `metadata/datasets/*.yaml`: normalisasi field & owner + jadwal refresh + lineage.
- `tests/unit/test_metadata.py`: 2 test metadata raw & kontrak Gold.
- `tests/unit/test_gold_catalog.py`: tambah assertion `refresh_schedule` + 2 test
  event lineage.
- `src/serving/portal/routes.py`, `frontend/portal/src/pages/LineagePage.jsx`,
  `src/serving/templates/lineage.html`, `src/serving/static/portal.css`:
  `/lineage` menampilkan `events`/`event_counts` + tabel **Aktivitas run**
  (React & klasik); test `tests/unit/test_portal.py`.
- `src/batch/gold/catalog.py`: `load_raw_datasets` + `build_catalog(..., raw_dir=...)`
  memasukkan 4 metadata raw ke `catalog.json`; CLI `--raw` default
  `metadata/datasets`; kontrak Gold memperbarui `iceberg_warehouse`/`uploader`.
- `src/serving/portal/loader.py`, `routes.py`, `frontend/portal/src/pages/CatalogPage.jsx`,
  `DatasetPage.jsx`, `src/serving/templates/catalog.html`, `dataset.html`:
  bagian **Dataset raw (Bronze)** dan halaman detail raw; test regresi di
  `tests/unit/test_gold_catalog.py` dan `tests/unit/test_portal.py`.
- Regenerasi katalog (snapshot 19 Des): `python -m batch.gold.catalog --run-id 65f8ce7e-fbfc-4884-928d-c462c54c738d`
  → 4 tabel, 13 node, 13 edge, 18 event. Regenerasi live 20 Des dengan flow
  `refresh_catalog(run_id="8a7db86b-06d9-40eb-8da7-dcad7732bc9c")`
  → 4 tabel, 13 node, 13 edge, 22 event (18 sukses + 4 gagal).

## 4. Reproduksi

```powershell
# normalisasi Silver Open-Meteo dari Bronze backfill (job nyata)
python -c "from dotenv import load_dotenv; load_dotenv('.env'); from batch.silver.openmeteo import main; raise SystemExit(main(['normalize','--run-id','backfill','--silver-run-id','f09-silver-openmeteo-20261219b']))"

# regenerasi katalog + lineage per-run (snapshot 19 Des)
python -m batch.gold.catalog --run-id 65f8ce7e-fbfc-4884-928d-c462c54c738d

# regenerasi live dengan flow yang sudah diperbaiki (mempertahankan events)
python -c "import json; from flows.batch_daily import refresh_catalog; print(json.dumps(refresh_catalog.fn(run_id='8a7db86b-06d9-40eb-8da7-dcad7732bc9c'), default=str, indent=2))"

# test lineage, flow, portal
pytest -q tests/unit/test_metadata.py tests/unit/test_gold_catalog.py tests/unit/test_lineage.py tests/unit/test_batch_daily_flow.py tests/unit/test_portal.py
```

## Kesimpulan

Pass criteria F-09 terpenuhi: ada satu jalur lineage lengkap Bronze → Silver →
Gold → Consumer dengan `run_id` tiap job yang cocok dengan manifest/katalog,
dan metadata owner/skema/klasifikasi/retensi/refresh/lokasi/consumer tersedia
konsisten untuk 4 tabel Gold dan 4 dataset raw. Rantai bersifat dataset-level
dengan `run_id` per job; event backfill dijelaskan di bagian 1.

Pada 20 Des 2026, regresi `refresh_catalog` yang menghapus events sudah
diperbaiki dan diuji (`test_refresh_catalog_preserves_lineage_events`), katalog
live diregenerasi dengan 22 event yang identik dengan `lineage/events.jsonl`,
dan `/lineage` (React + klasik) menampilkan tabel **Aktivitas run** berisi
job/status, `run_id`, input → output, dan consumer. Dengan demikian status F-09
selesai dan kondisi live sinkron dengan bukti `f09-lineage-current-20261220.json`.
