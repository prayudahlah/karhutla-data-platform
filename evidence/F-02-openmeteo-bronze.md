# F-02: Open-Meteo Bronze Ingestion

Tanggal verifikasi: 2026-11-14
Environment: Windows, Python 3.13.7, Docker 29.7.2, Garage `dxflrs/garage:v2.3.0`

## Konfigurasi

| Item | Nilai |
|---|---|
| Endpoint Garage | `http://127.0.0.1:3900` |
| Region | `garage` |
| Bucket | `lakehouse` |
| Prefix | `bronze/open_meteo` |
| Sumber kota | `resources/indonesia_cities.csv` (98 kota) |
| Weather | `https://api.open-meteo.com/v1/forecast` |
| Air quality | `https://air-quality-api.open-meteo.com/v1/air-quality` |
| Timezone | `Asia/Jakarta` |
| Forecast days | 3 (72 hourly records per kota per dataset) |

Tidak ada credential di source code atau repository. Credential hanya ada di
`.env` lokal yang diabaikan git.

## Hasil run nyata

### Smoke test 2 kota

```text
run_id=20261114T034816Z-5d21667a
status=success
cities_requested=2
cities_succeeded=2
objects_written=4
records_written=288
```

### Full run 98 kota

```text
run_id=20261114T034919Z-ecedb67b
status=success
cities_requested=98
cities_succeeded=98
cities_failed=0
objects_written=196
records_written=14112
```

Manifest:

```text
s3://lakehouse/bronze/open_meteo/manifests/ingest_date=2026-11-14/run_id=20261114T034919Z-ecedb67b.json
```

### Contoh objek dan checksum

Weather:

```text
key=  bronze/open_meteo/weather/ingest_date=2026-11-14/run_id=20261114T034919Z-ecedb67b/kota_banda_aceh_aceh.json
sha256=fdfaf71543205098d5af091077679cff53cfcd35cd25b8b9c160d881e638bd7f
record_count=72
variables=temperature_2m, relative_humidity_2m, precipitation, wind_speed_10m,
          wind_direction_10m, soil_moisture_0_to_7cm, vapour_pressure_deficit,
          et0_fao_evapotranspiration
```

Air quality:

```text
key=  bronze/open_meteo/air_quality/ingest_date=2026-11-14/run_id=20261114T034919Z-ecedb67b/kota_banda_aceh_aceh.json
sha256=412d583ddbd76e18c9611ea7a648c86888afb0b4e2de5c3f2d6cfcc09c472412
record_count=72
variables=pm2_5, pm10, carbon_monoxide, nitrogen_dioxide, sulphur_dioxide,
          ozone, aerosol_optical_depth
```

Metadata yang tersimpan pada objek weather:

```json
{
  "source": "open-meteo",
  "dataset": "weather",
  "ingestion_timestamp": "2026-11-14T03:49:36Z",
  "run_id": "20261114T034919Z-ecedb67b",
  "record_count": 72
}
```

Raw response Open-Meteo tersimpan utuh di field `response`.

## Readback dan persistensi

Readback sebelum restart:

```text
objects_expected=196
objects_verified=196
records_verified=14112
ok=True
failures=0
```

Setelah `docker restart karhutla-garage`:

```text
objects_expected=196
objects_verified=196
records_verified=14112
ok=True
failures=0
```

Listing bucket setelah run penuh dan smoke test:

```text
total_objects=202
weather=100
air_quality=100
manifests=2
```

Angka 202 terdiri dari 196 objek full run, 4 objek smoke test, dan 2 manifest.

## dlt compatibility

`dlt 1.32.0` dengan destination `filesystem` + `s3fs` berhasil menulis, listing,
dan readback JSONL ke `s3://lakehouse/bronze/_dlt_test` menggunakan:

```python
credentials = {
    "aws_access_key_id": ...,
    "aws_secret_access_key": ...,
    "region_name": "garage",
    "endpoint_url": "http://127.0.0.1:3900",
    "s3_url_style": "path",
}
```

Objek uji dlt kemudian dihapus. Jalur raw Bronze tetap memakai boto3 agar raw
response JSON tidak dinormalisasi.

## Test

```text
ruff check .                 -> All checks passed
pytest -q                    -> 24 passed
pytest -q -m integration     -> 1 passed (Garage live)
```

## Perintah reproduksi

```powershell
pip install -e ".[dev]"
# jalankan Garage sesuai docs/runbooks/garage-bronze.md
python -m flows.openmeteo_ingestion --limit 2
python -m flows.openmeteo_ingestion
python -m flows.openmeteo_ingestion --verify-only <run_id>
```

## Update 19 Des 2026 — Paket B (F-02 selesai)

Verifikasi tambahan untuk pass criteria F-02: penjadwalan otomatis, idempotensi raw,
dan kegagalan yang bisa dicoba ulang. Artefak JSON ada di `evidence/artifacts/`.

### 1. Run terjadwal otomatis (Prefect scheduler)

Diambil dari Prefect API (`POST /api/flow_runs/filter`), ketiganya `auto_scheduled=true`
dan `Completed` (bukan trigger manual):

| Deployment | expected_start_time (UTC) | start_time (UTC) | end_time (UTC) | State |
|---|---|---|---|---:|---|
| `open-meteo-bronze-daily` | 2026-12-18T19:00:00Z (02:00 WIB) | 2026-12-18T21:06:10Z | 2026-12-18T21:06:45Z | Completed |
| `gold-daily` | 2026-12-18T20:00:00Z (03:00 WIB) | 2026-12-18T21:06:28Z | 2026-12-18T21:07:49Z | Completed |
| `ml-inference-daily` | 2026-12-18T21:00:00Z (04:00 WIB) | 2026-12-18T21:06:29Z | 2026-12-18T21:07:49Z | Completed |

Catatan jujur: start ketiga run tertunda beberapa menit karena host worker Windows
baru online setelah P0; scheduler tetap menandainya `auto_scheduled=true` dan ketiganya
selesai `Completed` pada 2026-12-18 21:06–21:07 UTC. Lihat nilai persis di
`evidence/artifacts/f02-scheduled-runs-20261219.json`.

### 2. Idempotensi raw Open-Meteo (dua kali ingest snapshot sama)

Perintah (prefix terisolasi `bronze/_pkgb_test/open_meteo`, `--limit 2`,
`run_id=20261219T000000Z-f02idem`, dijalankan dua kali):

```powershell
$env:BRONZE_PREFIX='bronze/_pkgb_test/open_meteo'
python -m flows.openmeteo_ingestion --limit 2 --run-id 20261219T000000Z-f02idem
python -m flows.openmeteo_ingestion --limit 2 --run-id 20261219T000000Z-f02idem
```

- Run 1 dan Run 2 sama-sama `exit 0`, `Completed`; masing-masing
  `cities_requested=2`, `cities_succeeded=2`, `objects_written=4`,
  `records_written=288`.
- Jumlah objek di prefix tetap **5** setelah kedua run: 4 objek data + 1 manifest
  (`bronze/_pkgb_test/open_meteo/manifests/ingest_date=2026-12-19/run_id=20261219T000000Z-f02idem.json`);
  tidak ada objek ganda.
- Temuan saat uji: run kedua awalnya gagal `ObjectAlreadyExistsError` karena manifest
  ditulis tanpa `overwrite=True`. Diperbaiki di `src/ingest/openmeteo/ingest.py`,
  `src/ingest/openmeteo/backfill.py`, dan `src/ingest/firms_backfill/ingest.py` agar
  manifest untuk `run_id` yang sama ditimpa. Ditambah unit test
  `test_reingest_same_run_id_is_idempotent_and_overwrites_manifest` di
  `tests/unit/test_openmeteo_ingest.py`.
- Bukti: `evidence/artifacts/f02-raw-idempotency-20261219.json` dan log
  `logs/f02-idem-run1.log`, `logs/f02-idem-run2.log` (log lokal, gitignored).

### 3. Kegagalan di tengah job → status gagal → retry sukses

Perintah sama diulang dengan `run_id=20261219T000100Z-f02retry`:

- Attempt 1: `GARAGE_ENDPOINT=http://127.0.0.1:1`, `GARAGE_MAX_ATTEMPTS=1`,
  `GARAGE_CONNECT_TIMEOUT_SECONDS=2` → exit != 0, state Prefect `Failed`
  (`botocore.exceptions.ConnectTimeoutError` saat menghubungi Garage).
- Attempt 2: dependency dipulihkan (`GARAGE_ENDPOINT=http://127.0.0.1:3900`), perintah
  dan `run_id` sama → exit 0, state `Completed`, manifest `status=success`,
  `cities_requested=1`, `cities_succeeded=1`, `objects_written=2`,
  `records_written=144`; total objek setelah retry 3 (2 data + 1 manifest).
- Bukti: `evidence/artifacts/f02-failure-retry-20261219.json`.

### 4. Validasi terkait

`pytest tests/unit/test_openmeteo_ingest.py` lulus; `ruff check` bersih pada file yang
diubah. Prefix uji `bronze/_pkgb_test/...` di Garage dipakai hanya untuk bukti dan tidak
mengubah data produksi.
