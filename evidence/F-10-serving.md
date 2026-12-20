# F-10 — Serving SQL dan Interface API

Tanggal verifikasi ulang: **2026-12-20** (sinkronisasi API + pemisahan
liveness/readiness dan optimasi `/health`).
Artefak contoh request-response terkini:
`evidence/artifacts/f10-api-examples-20261220b.json` (`all_checks_passed=true`).
Artefak historis 20 Des (`f10-api-examples-20261220.json`, sebelum `/readyz`
dan `/meta/latest`) serta 19 Des (`f10-api-examples-20261219.json`) tetap
dipertahankan.

## Ringkasan verifikasi

- 4 mart Postgres (`gold_cell_daily`, `gold_province_daily`,
  `gold_burn_scar_monthly`, `gold_risk_prediction_daily`) disinkronkan dari
  snapshot Iceberg aktif (`sync_marts`), dibaca API read-only.
- SQL eksplisit tersedia di `sql/gold/serving_marts.sql`; dokumentasi
  endpoint/parameter/status code/freshness di `docs/serving.md`; OpenAPI
  tersedia di `/openapi.json` dan `/docs`.
- **17 endpoint serving** di OpenAPI:
  - **14 endpoint data read-only**: `/meta/provinces`, `/meta/latest`,
    `/hotspots/daily`, `/hotspots/daily/total`, `/hotspots/summary`,
    `/frp/daily`, `/burn-scar/monthly`, `/burn-scar/cumulative`,
    `/weather/daily`, `/weather/summary`, `/air-quality/daily`,
    `/air-quality/summary`, `/cells/hotspots`, `/predictions/daily`;
  - **3 endpoint kesehatan**: `/health`, `/livez`, `/readyz`.
- OpenAPI live juga memuat **10 route portal/HTML/operator** (`/`, `/dashboard`,
  `/dashboard/klasik`, `/peta`, `/peta/klasik`, `/catalog`, `/catalog/{name}`,
  `/lineage`, `/admin`, `/ops/status`), sehingga total **27 path**.
  `/metrics` (Prometheus) tersedia di luar OpenAPI.

### Kontrak kesehatan layanan

- `GET /livez`: **liveness** murni, tanpa DB/Gold; dipakai healthcheck
  container `karhutla-api` (bukan `/health`).
- `GET /readyz`: **readiness** dependensi, publik; memeriksa tabel Gold dapat
  diakses dengan query ringan tanpa `count(*)`; mengembalikan **200**
  `{"status":"ok"}` atau **503** `{"detail":"Gold belum siap"}`.
- `GET /meta/latest`: endpoint ringan ber-auth user; mengembalikan
  `latest_date` + `latest_ingest` dari `province_daily`; dipakai `/peta` React
  saat inisialisasi supaya tidak memanggil `/health` berat.
- `GET /health`: **deep diagnostics/freshness**; response schema tetap
  (`row_counts`, `latest_date`, `latest_ingest`, `province_count`, `iceberg`,
  `predictions`). Query row count + latest/province digabung dalam satu SQL;
  hasil di-cache TTL **10 detik**. Bukan liveness/readiness probe.

### Ringkasan endpoint agregat

- `GET /weather/summary`: agregat per provinsi di SQL; parameter
  `province`, `start`, `end`; tanpa `limit`/`offset`; field
  `temp_max_mean`, `temp_max_max`, `rh_min_mean`, `precip_mean`,
  `precip_sum`, `wind_speed_max`, `vpd_max`, `days`,
  `weather_complete_days`.
- `GET /air-quality/summary`: agregat per provinsi di SQL; parameter
  `province`, `start`, `end`; tanpa `limit`/`offset`; field `pm25_mean`,
  `pm25_max`, `days`.
- **Validasi horizon prediksi**: `PredictionHorizon` (`0` = same-day D,
  `2` = risiko D-D+2); `horizon_days` 1/3/-1 ditolak **400**
  (`Parameter tidak valid`); OpenAPI mencantumkan enum `[0, 2]`.

### Contoh live 20 Des 2026

Semua request diambil dari API lokal `:8010` dengan identitas SSO viewer;
response dipotong maksimal 3 baris di artefak. **18 contoh sukses 200**
mencakup seluruh 17 endpoint serving (prediksi diuji untuk horizon 0 dan 2),
ditambah **4 contoh validasi 400**:

| Request | Status | Catatan |
|---|---:|---|
| `GET /health` | 200 | row counts 317.160 / 3.420 / 68, prediksi 8.430, `iceberg.stale=false`, `predictions.stale=false` |
| `GET /livez` | 200 | liveness proses tanpa DB/Gold |
| `GET /readyz` | 200 | readiness dependensi tabel Gold |
| `GET /meta/provinces` | 200 | 38 provinsi |
| `GET /meta/latest` | 200 | `latest_date=2026-11-29` |
| `GET /hotspots/daily?start=2026-11-29&end=2026-11-29&limit=2` | 200 | hotspot harian per tier |
| `GET /hotspots/daily/total?start=2026-09-01&end=2026-09-02&limit=2` | 200 | total harian |
| `GET /hotspots/summary?start=2026-09-01&end=2026-09-02` | 200 | 38 provinsi |
| `GET /frp/daily?start=2026-11-29&end=2026-11-29&limit=2` | 200 | FRP harian |
| `GET /burn-scar/monthly?limit=2` | 200 | scar bulanan |
| `GET /burn-scar/cumulative?start=2026-09-01&end=2026-09-02&limit=2` | 200 | scar kumulatif |
| `GET /weather/daily?start=2026-09-01&end=2026-09-02&limit=2` | 200 | cuaca harian |
| `GET /weather/summary?start=2026-09-01&end=2026-09-02` | 200 | **38 provinsi**; agregat SQL |
| `GET /air-quality/daily?start=2026-09-01&end=2026-09-02&limit=2` | 200 | PM2.5 harian |
| `GET /air-quality/summary?start=2026-09-01&end=2026-09-02` | 200 | **38 provinsi**; agregat SQL |
| `GET /cells/hotspots?date=2026-11-29&limit=2` | 200 | peta sel grid |
| `GET /predictions/daily?date=2026-11-29&horizon_days=0&limit=2` | 200 | same-day, `total=190` |
| `GET /predictions/daily?date=2026-11-29&horizon_days=2&limit=2` | 200 | D-D+2, `total=3.524` |
| `GET /predictions/daily?date=invalid` | **400** | body error validasi parameter |
| `GET /hotspots/daily?start=2026-11-29&end=2026-11-29&limit=1001` | **400** | limit di luar 1..1000 |
| `GET /predictions/daily?date=2026-11-29&horizon_days=1&limit=2` | **400** | horizon tidak didukung model |
| `GET /predictions/daily?date=2026-11-29&horizon_days=3&limit=2` | **400** | di luar enum horizon |

Check otomatis artefak: `openapi_ok=true`, `all_positive_examples_200=true`,
`all_negative_examples_400=true`, `all_17_serving_endpoints_covered=true`,
`openapi_path_count_27=true`, `openapi_horizon_enum_0_2=true`,
`openapi_description_updated=true`, `all_checks_passed=true`.

## Pemetaan pemakaian API

- **Dashboard React** (`frontend/dashboard`): `/meta/provinces`,
  `/hotspots/summary`, `/hotspots/daily/total`, `/burn-scar/monthly`,
  `/predictions/daily`.
- **Peta React** (`frontend/peta`): `/meta/latest`, `/meta/provinces`,
  `/hotspots/summary`, `/cells/hotspots`, `/weather/summary`,
  `/air-quality/summary`, `/predictions/daily` (mode Prediksi). `/peta` tidak
  lagi memanggil `/health` saat inisialisasi.
- **Dashboard klasik**: himpunan yang sama seperti dashboard React ditambah
  `/cells/hotspots` dan `/health`.
- Endpoint data yang tersedia dan terdokumentasi/teruji tetapi belum dipanggil
  UI saat ini: `/hotspots/daily`, `/frp/daily`, `/burn-scar/cumulative`,
  `/weather/daily`, `/air-quality/daily`. `/livez` dipakai healthcheck
  container; `/readyz` readiness dependensi; `/ops/status` endpoint operator;
  `/metrics` di luar OpenAPI.

## Perubahan/pembaruan 20 Des 2026

- `docs/serving.md`: menjelaskan **17 endpoint serving** (14 data + 3
  kesehatan) dan **27 path OpenAPI**, kontrak `/livez`/`/readyz`/`/health`,
  `/meta/latest` untuk peta, serta pemetaan endpoint dashboard/peta/klasik.
- `src/serving/routers/health.py`: menambah `/readyz` ringan; `/health`
  menggabungkan query row count/latest/province dalam satu SQL dan menambahkan
  cache TTL 10 detik; `_predictions_status` tetap dipertahankan.
- `src/serving/routers/meta.py`: menambah `/meta/latest`.
- `frontend/peta/src/App.jsx`: beralih dari `/health` ke `/meta/latest`;
  build peta sukses dan `peta_react.html` naik ke `v=20261220o`.
- `src/serving/routers/predictions.py`: enum `PredictionHorizon` (`0`, `2`)
  sehingga nilai lain → **400**; OpenAPI menampilkan enum `[0, 2]`.
- `src/serving/main.py`: deskripsi OpenAPI tidak lagi menyebut prediksi
  “menyusul ML”.
- `scripts/verify_deploy.py`: menambah probe `api_readyz`; benchmark mengukur
  `livez`, `readyz`, dan `health` sebagai baris terpisah.
- `tests/unit/test_serving_api.py` dan `tests/unit/test_access_matrix.py`:
  test `/readyz` 200/503, `/meta/latest`, akses `/meta/latest` wajib login,
  `/readyz` publik, `/weather/summary`, `/air-quality/summary`, validasi
  tanggal summary 400, dan penolakan `horizon_days` 1/3/-1 400.
- `docs/final-report.md`, `docs/architecture.md`, `docs/panduan-uas.md`,
  `docs/status-handoff.md`, `docs/audit-terkini.md`, `docs/access-matrix.md`,
  `evidence/README.md`, `evidence/F-20-demo-report.md`, `docs/benchmark.md`,
  `evidence/F-19-benchmark.md`: jumlah endpoint, kontrak kesehatan, dan
  catatan benchmark disinkronkan.
- Artefak baru: `evidence/artifacts/f10-api-examples-20261220b.json` dan
  `evidence/artifacts/f19-health-readiness-20261220.json`.

## Reproduksi

```powershell
# uji API serving, auth, access matrix, portal
pytest -q tests/unit/test_serving_api.py tests/unit/test_serving_auth.py tests/unit/test_access_matrix.py tests/unit/test_portal.py

# cek live OpenAPI / dokumentasi
curl http://127.0.0.1:8010/openapi.json
curl http://127.0.0.1:8010/docs

# kontrak kesehatan & endpoint ringan
curl http://127.0.0.1:8010/livez
curl http://127.0.0.1:8010/readyz
curl -H "Remote-User: viewer" http://127.0.0.1:8010/meta/latest
curl -H "Remote-User: viewer" http://127.0.0.1:8010/weather/summary?start=2026-09-01&end=2026-09-02
curl -H "Remote-User: viewer" http://127.0.0.1:8010/predictions/daily?date=2026-11-29&horizon_days=1&limit=2  # 400
```

## Kesimpulan

Pass criteria F-10 terpenuhi: minimal 5 query/mart dan 3 endpoint read-only
(aktual **14 endpoint data read-only**, **17 endpoint serving** termasuk
`/health`, `/livez`, `/readyz`), query SQL dan API menghasilkan data sesuai,
input invalid menghasilkan error **400**, dan dokumentasi/OpenAPI/freshness
tersedia. Kontrak kesehatan kini terpisah: liveness murni `/livez`, readiness
`/readyz`, deep diagnostics `/health` (cached + query gabungan), dan endpoint
ringan `/meta/latest` untuk peta.
