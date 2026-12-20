# F-10 — Serving SQL dan Interface API

Tanggal verifikasi ulang: **2026-12-20** (sinkronisasi API pasca penambahan
ringkasan cuaca/kualitas udara dan validasi horizon).
Artefak contoh request-response terkini:
`evidence/artifacts/f10-api-examples-20261220.json` (`all_checks_passed=true`).
Artefak historis 19 Des tetap dipertahankan:
`evidence/artifacts/f10-api-examples-20261219.json`.

## Ringkasan verifikasi

- 4 mart Postgres (`gold_cell_daily`, `gold_province_daily`,
  `gold_burn_scar_monthly`, `gold_risk_prediction_daily`) disinkronkan dari
  snapshot Iceberg aktif (`sync_marts`), dibaca API read-only.
- SQL eksplisit tersedia di `sql/gold/serving_marts.sql`; dokumentasi
  endpoint/parameter/status code/freshness di `docs/serving.md`; OpenAPI
  tersedia di `/openapi.json` dan `/docs`.
- **15 endpoint serving** di OpenAPI:
  - **13 endpoint data read-only**: `/meta/provinces`, `/hotspots/daily`,
    `/hotspots/daily/total`, `/hotspots/summary`, `/frp/daily`,
    `/burn-scar/monthly`, `/burn-scar/cumulative`, `/weather/daily`,
    `/weather/summary`, `/air-quality/daily`, `/air-quality/summary`,
    `/cells/hotspots`, `/predictions/daily`;
  - **2 endpoint kesehatan**: `/health` dan `/livez`.
- OpenAPI live juga memuat **10 route portal/HTML/operator** (`/`, `/dashboard`,
  `/dashboard/klasik`, `/peta`, `/peta/klasik`, `/catalog`, `/catalog/{name}`,
  `/lineage`, `/admin`, `/ops/status`), sehingga total **25 path**.
  `/metrics` (Prometheus) tersedia di luar OpenAPI.
- **Ringkasan endpoint agregat baru** (dipakai `/peta` React):
  - `GET /weather/summary`: agregat per provinsi di SQL; parameter
    `province`, `start`, `end`; tanpa `limit`/`offset`; field
    `temp_max_mean`, `temp_max_max`, `rh_min_mean`, `precip_mean`,
    `precip_sum`, `wind_speed_max`, `vpd_max`, `days`,
    `weather_complete_days`.
  - `GET /air-quality/summary`: agregat per provinsi di SQL; parameter
    `province`, `start`, `end`; tanpa `limit`/`offset`; field `pm25_mean`,
    `pm25_max`, `days`.
- **Validasi horizon prediksi**: `src/serving/routers/predictions.py`
  memakai enum `PredictionHorizon` (`0` = same-day D, `2` = risiko D-D+2);
  `horizon_days` 1/3/-1 ditolak **400** (`Parameter tidak valid`), dan OpenAPI
  mendokumentasikan enum `[0, 2]`.

### Contoh live 20 Des 2026

Semua request diambil dari API lokal `:8010` dengan identitas SSO viewer;
response dipotong maksimal 3 baris di artefak. **16 contoh sukses 200**
mencakup seluruh 15 endpoint serving, ditambah **4 contoh validasi 400**:

| Request | Status | Catatan |
|---|---:|---|
| `GET /health` | 200 | row counts 317.160 / 3.420 / 68, prediksi 8.430, `iceberg.stale=false`, `predictions.stale=false` |
| `GET /livez` | 200 | liveness proses |
| `GET /meta/provinces` | 200 | 38 provinsi |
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
`all_negative_examples_400=true`, `all_15_serving_endpoints_covered=true`,
`openapi_path_count_25=true`, `openapi_horizon_enum_0_2=true`,
`openapi_description_updated=true`, `all_checks_passed=true`.

## Pemetaan pemakaian API

- **Dashboard React** (`frontend/dashboard`): `/meta/provinces`,
  `/hotspots/summary`, `/hotspots/daily/total`, `/burn-scar/monthly`,
  `/predictions/daily`.
- **Peta React** (`frontend/peta`): `/health`, `/meta/provinces`,
  `/hotspots/summary`, `/cells/hotspots`, `/weather/summary`,
  `/air-quality/summary`, `/predictions/daily` (mode Prediksi).
- **Dashboard/peta klasik**: himpunan yang sama ditambah `/cells/hotspots` dan
  `/health` pada dashboard klasik.
- Endpoint data yang tersedia dan terdokumentasi/teruji tetapi belum dipanggil
  UI saat ini: `/hotspots/daily`, `/frp/daily`, `/burn-scar/cumulative`,
  `/weather/daily`, `/air-quality/daily`. `/livez` dipakai healthcheck
  container; `/ops/status` endpoint operator; `/metrics` di luar OpenAPI.

## Perubahan/pembaruan 20 Des 2026

- `docs/serving.md`: menambah `/weather/summary` dan `/air-quality/summary`
  beserta field agregatnya; menjelaskan 15 endpoint serving dan 25 path
  OpenAPI; memperbaiki pemetaan endpoint dashboard React vs `/peta` vs klasik;
  menegaskan `horizon_days` hanya 0/2; memperbarui cakupan scar MCD64A1
  Agustus–September 2026 dan deskripsi portal katalog Gold + raw.
- `src/serving/routers/predictions.py`: enum `PredictionHorizon` (`0`, `2`)
  menggantikan rentang bebas 0..2; nilai 1/3/-1 → **400**; OpenAPI menampilkan
  enum `[0, 2]`.
- `src/serving/main.py`: deskripsi OpenAPI tidak lagi menyebut prediksi
  “menyusul ML”; menjelaskan prediksi same-day D dan D-D+2 serta `/health`,
  `/livez`.
- `tests/unit/test_serving_api.py`: test `/weather/summary`,
  `/air-quality/summary`, validasi tanggal summary 400, dan penolakan
  `horizon_days` 1/3/-1 400.
- `docs/final-report.md`, `docs/architecture.md`, `docs/panduan-uas.md`,
  `docs/status-handoff.md`, `docs/audit-terkini.md`, `evidence/README.md`,
  `evidence/F-20-demo-report.md`: jumlah endpoint dan bukti contoh
  disinkronkan ke 15 endpoint serving (13 data + `/health` + `/livez`).
- Artefak baru: `evidence/artifacts/f10-api-examples-20261220.json`.

## Reproduksi

```powershell
# uji API serving, auth, dan access matrix
pytest -q tests/unit/test_serving_api.py tests/unit/test_serving_auth.py tests/unit/test_access_matrix.py

# cek live OpenAPI / dokumentasi
curl http://127.0.0.1:8010/openapi.json
curl http://127.0.0.1:8010/docs

# contoh validasi horizon & endpoint agregat
curl -H "Remote-User: viewer" "http://127.0.0.1:8010/weather/summary?start=2026-09-01&end=2026-09-02"
curl -H "Remote-User: viewer" "http://127.0.0.1:8010/air-quality/summary?start=2026-09-01&end=2026-09-02"
curl -H "Remote-User: viewer" "http://127.0.0.1:8010/predictions/daily?date=2026-11-29&horizon_days=1&limit=2"  # 400
```

## Kesimpulan

Pass criteria F-10 terpenuhi: minimal 5 query/mart dan 3 endpoint read-only
(aktual **13 endpoint data read-only**, **15 endpoint serving** termasuk
`/health` + `/livez`), query SQL dan API menghasilkan data sesuai, input
invalid menghasilkan error **400**, dan dokumentasi/OpenAPI/freshness tersedia.
Endpoint agregat cuaca/kualitas udara yang dipakai `/peta` kini terdokumentasi,
teruji, dan tercakup artefak live; horizon prediksi dibatasi ketat ke 0/2.
