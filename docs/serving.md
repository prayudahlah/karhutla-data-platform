# Serving dan Dashboard Gold

Status: **API read-only, mart Postgres, dan dashboard HTML jalan**. API membaca
Postgres yang disalin dari Iceberg; dashboard tersedia di `/dashboard` dan
memanggil API serving. Tabel prediksi same-day dan D-D+2, endpoint, dan panel sudah aktif.

## Alur

```text
dbt build --select tag:gold
        │
        └── Parquet staging
                 │
                 └── gold-publish --strict ── Iceberg canonical + current.json
                          │
                          ├── sync_marts ── Postgres (gold_*) ── FastAPI ── HTML portal
                          └── ML membaca cell_daily dari Iceberg
```

`sync_marts` membaca snapshot Iceberg aktif (`current.json`), bukan Parquet.
FastAPI membaca Postgres bila `DATABASE_DSN` diisi; tanpa DSN, ia memakai
Parquet untuk tes lokal.

## Perintah

| Perintah | Fungsi |
|---|---|
| `task gold-refresh` | build Gold + publish Iceberg strict |
| `task serving-dev` | jalankan API di `http://127.0.0.1:8000` |
| `task serving-sync` | salin 4 mart dari Iceberg ke Postgres (butuh `DATABASE_DSN`) |
| `task up-core` | nyalakan Prefect, Postgres, API |

Contoh lokal:

```bash
task gold-refresh
task serving-dev
# buka http://127.0.0.1:8000/docs
```

Tanpa `DATABASE_DSN`, API memakai Parquet Gold lokal. Untuk jalur Postgres,
jalankan `serving-sync` dan set `DATABASE_DSN` (lihat bawah).

Dengan Compose:

```bash
task up-core
docker compose -f compose/base.yml -f compose/vps-core.yml exec api \
  python -m serving.sync_marts
```

`DATABASE_DSN` untuk host:

```text
dbname=karhutla user=karhutla password=karhutla host=127.0.0.1 port=5432
```

`DATABASE_SCHEMA` default `public`. `sync_marts` membuat schema bila belum ada;
API membaca `gold_*` dari schema itu. Ini dipakai tes integrasi Postgres dengan
schema sementara.

`sync_marts` memakai `CREATE OR REPLACE TABLE` (bukan migrasi Alembic) karena
tabel adalah cermin snapshot Iceberg. Alasan dan konsekuensinya ada di
[ADR-009](adr/ADR-009-serving-schema.md).

## Endpoint

Ada **17 endpoint serving**: **14 endpoint data read-only** + **3 endpoint kesehatan**
(`/health`, `/livez`, `/readyz`). OpenAPI live (`/openapi.json`) juga memuat
10 route portal/HTML/operator (`/`, `/dashboard`, `/peta`, `/catalog`, `/lineage`,
`/admin`, `/ops/status`, dan varian klasik), sehingga total **27 path**.
`/metrics` (Prometheus) tersedia di luar OpenAPI.

| # | Endpoint | Isi |
|---|---|---|
| 1 | `GET /health` | deep diagnostics: jumlah baris, `freshness_at`, snapshot Iceberg + `stale`, status prediksi; respons di-cache 10 detik (**bukan liveness probe**) |
| 2 | `GET /livez` | liveness proses untuk healthcheck container (tidak menyentuh Gold/DB) |
| 3 | `GET /readyz` | readiness dependensi: tabel Gold dapat dibaca tanpa `count(*)`; 200 siap / 503 belum siap |
| 4 | `GET /meta/provinces` | daftar 38 provinsi |
| 5 | `GET /meta/latest` | `latest_date` + `latest_ingest` ringan untuk inisialisasi peta (tanpa `count(*)`) |
| 6 | `GET /hotspots/daily` | hotspot per tier per provinsi per hari |
| 7 | `GET /hotspots/daily/total` | total harian seluruh provinsi untuk grafik dashboard |
| 8 | `GET /hotspots/summary` | total tier + FRP per provinsi untuk rentang tanggal |
| 9 | `GET /frp/daily` | FRP harian |
| 10 | `GET /burn-scar/monthly` | luas terbakar bulanan per provinsi |
| 11 | `GET /burn-scar/cumulative` | scar kumulatif harian |
| 12 | `GET /weather/daily` | cuaca harian + `weather_complete` |
| 13 | `GET /weather/summary` | agregat cuaca per provinsi di SQL untuk rentang tanggal (tanpa `limit`/`offset`) |
| 14 | `GET /air-quality/daily` | PM2.5 harian |
| 15 | `GET /air-quality/summary` | agregat PM2.5 per provinsi di SQL untuk rentang tanggal (tanpa `limit`/`offset`) |
| 16 | `GET /cells/hotspots` | peta sel 0,25° untuk satu tanggal atau rentang tanggal |
| 17 | `GET /predictions/daily` | prediksi per sel; `horizon_days=0` (same-day D) atau `2` (risiko D-D+2) |

Endpoint daftar menerima `province`, `start`, `end`, `limit`, dan `offset` bila
relevan. `/weather/summary` dan `/air-quality/summary` tidak memakai
`limit`/`offset` karena sudah diagregasi per provinsi di SQL:

- cuaca: `temp_max_mean`, `temp_max_max`, `rh_min_mean`, `precip_mean`,
  `precip_sum`, `wind_speed_max`, `vpd_max`, `days`, `weather_complete_days`;
- kualitas udara: `pm25_mean`, `pm25_max`, `days`.

Tanggal salah, `limit` di luar 1..1000, atau `horizon_days` selain `0`/`2`
mengembalikan **400** (bukan 422). OpenAPI otomatis di `/openapi.json` dan
`/docs`.

### Kontrak kesehatan layanan

- `/livez` = **liveness** murni; hanya memastikan proses HTTP hidup, tanpa DB/Gold.
  Healthcheck container `karhutla-api` memakai endpoint ini.
- `/readyz` = **readiness** dependensi; memeriksa tabel Gold dapat diakses dengan
  query ringan tanpa `count(*)`, mengembalikan 200 atau 503. Tidak butuh login.
- `/health` = **deep diagnostics/freshness**; dipakai operator, `verify_deploy`,
  dan dashboard klasik. Query row count digabung dan respons di-cache TTL 10 detik.
  Jangan memakai `/health` sebagai liveness probe.
- `/meta/latest` = endpoint ringan untuk tanggal terbaru; `/peta` React memakai
  endpoint ini saat inisialisasi, bukan `/health`.

## Panel dashboard yang sudah bisa dibuat

| Panel | Sumber | Kolom |
|---|---|---|
| Peta hotspot | `cell_daily` | `cell_lat`, `cell_lon`, `hotspot_count`, tier |
| Tren hotspot | `province_daily` | `hotspot_count`, `hotspot_kuat/sedang/lemah/kandidat` |
| FRP | `province_daily` | `frp_sum`, `frp_mean`, `frp_max` |
| Luas terbakar bulanan | `burn_scar_monthly` | `scar_pixels`, `scar_area_km2` |
| Scar kumulatif | `province_daily` | `scar_pixels_cum`, `scar_area_km2_cum` |
| Cuaca | `province_daily` | `temp_max`, `rh_min`, `precip_sum`, `wind_speed_max`, `vpd_max` |
| Kualitas udara | `province_daily` | `pm25_mean`, `pm25_max` |
| Freshness | `province_daily` | `max(freshness_at)` |
| Prediksi | `risk_prediction_daily` | Total 8.430 baris per 2026-12-19: 4.716 snapshot 30 Sep 2026 + 3.714 snapshot 2026-11-29 (190 same-day + 3.524 D-D+2); endpoint dan panel aktif |

### Dashboard HTML

Dashboard adalah halaman FastAPI di `/dashboard`. Versi default
memakai React (`src/serving/templates/dashboard_react.html`, sumber di
`frontend/dashboard`, build ke `src/serving/static/dashboard-react/`). Versi
Jinja lama tetap tersedia di `/dashboard/klasik` (`dashboard.html` +
`dashboard.js`) sebagai pembanding dan cadangan.

1. Dashboard React memanggil API: `/meta/provinces`, `/hotspots/summary`,
   `/hotspots/daily/total`, `/burn-scar/monthly`, dan `/predictions/daily`.
   Dashboard klasik juga memanggil `/cells/hotspots` dan `/health`; peta React
   memakai `/meta/latest`, `/meta/provinces`, `/hotspots/summary`,
   `/cells/hotspots`, `/weather/summary`, `/air-quality/summary`, dan
   `/predictions/daily` pada mode Prediksi.
2. KPI berbeda per tab:
   - **Sebaran & dampak**: total hotspot, hotspot kuat, FRP total, luas
     terbakar, sel aktif.
   - **Tren & prediksi**: puncak harian, rata-rata harian, hari terdata,
     puncak Σ FRP, kesiapan model.
3. Dashboard tidak lagi memuat peta; eksplorasi peta dipusatkan di `/peta`
   (mode **Analitik | Prediksi**).
4. Tab dashboard: **Ringkasan visual** (KPI, tren, FRP, komposisi tier, tabel
   top provinsi, luas terbakar) dan **Prediksi ML** (ringkasan same-day D dan
   risiko D-D+2, distribusi tier, tabel prediksi).
5. Grafik: tren hotspot harian, tren FRP harian, komposisi tier, ranking
   provinsi, dan tabel provinsi; detail peta/kualitas udara/cuaca ada di
   `/peta`.
6. Kanvas dashboard memakai lebar sampai 1560 px dengan padding samping,
   lebih lebar dari portal tetapi tetap menyisakan ruang di monitor desktop.
7. Filter bar: provinsi dan rentang tanggal. Filter pulau belum tersedia
   sampai kolom `island` di-merge dan `serving-sync` dijalankan.
8. Freshness detail disediakan `/health` (`latest_date`, `iceberg.stale`,
   `predictions.stale`, `predictions.age_hours`) untuk operator/dashboard
   klasik/verify; peta React mengambil tanggal dari `/meta/latest`; healthcheck
   container memakai `/livez`, dan readiness dependensi memakai `/readyz`.
9. Panel prediksi: menampilkan same-day (D) atau risiko 3 hari (D-D+2) dari
   `/predictions/daily` dan tabel `risk_prediction_daily`; API hanya menerima
   `horizon_days=0` atau `2` (nilai lain 400).

Data scar MCD64A1 tersedia untuk Agustus–September 2026; dashboard mengambil
bulan yang tersedia di dalam rentang filter.

### Peta penuh (`/peta`)

Halaman terpisah untuk eksplorasi peta tanpa mengubah dashboard satu layar.
Versi default memakai React (`src/serving/templates/peta_react.html`) dengan
sumber di `frontend/peta`; build-nya ditulis ke
`src/serving/static/peta-react/` lewat `npm run build`. Versi Jinja lama tetap
tersedia di `/peta/klasik` (`peta.html`, `peta.js`) sebagai cadangan. Leaflet
1.9.4 ikut dibundel oleh Vite untuk halaman React, dan masih tersedia sebagai
vendor di `src/serving/static/vendor/leaflet/` untuk versi klasik.

Endpoint yang dipakai `/peta` React: `/meta/latest`, `/meta/provinces`,
`/hotspots/summary`, `/cells/hotspots`, `/weather/summary`,
`/air-quality/summary`, dan `/predictions/daily` (mode Prediksi).
`/weather/summary` dan `/air-quality/summary` diagregasi per provinsi di SQL
agar rentang panjang tidak terpotong batas 1.000 baris endpoint harian;
`/meta/latest` mengambil tanggal terbaru secara ringan tanpa row count.

1. Peta memenuhi layar di bawah navbar; panel filter mengambang di kiri dan
   bisa ditutup.
2. Koroplet 38 provinsi dari `/hotspots/summary` (opacity mengikuti
   `hotspot_count`), batas dari
   `src/serving/static/data/indonesia-provinces.geojson`.
3. Sel hotspot dari `/cells/hotspots?date=...&limit=1000`; warna mengikuti
   tier dominan, radius mengikuti akar `hotspot_count`. Ini sel grid 0,25°,
   bukan titik api.
4. Basemap Esri (gelap, terang, satelit) tanpa kunci API; CARTO tidak dipakai
   karena menolak tile tanpa kunci. Satelit jadi tampilan awal, dengan garis
   tepi terang pada sel agar tetap terbaca di atas citra.
5. Klik provinsi atau sel memfilter; klik area kosong mereset. State tanggal,
   provinsi, dan layer disimpan di query string.
6. Data sel tidak tersedia untuk semua tanggal (September 2026 dan 13–14
   November 2026 yang terisi); halaman menampilkan pesan bila tanggal kosong.

### Portal React

Halaman `/`, `/catalog`, `/catalog/{name}`, `/lineage`, dan `/admin` memakai
React bila build `src/serving/static/portal-react/portal-react.js` tersedia.
Payload halaman dikirim server lewat
`<script id="portal-data" type="application/json">`, sehingga tidak ada endpoint
katalog baru. Sumber React ada di `frontend/portal`; fallback Jinja bisa dibuka
dengan menambahkan `?klasik=1` pada URL.

## Verifikasi

```bash
pytest -m "not integration"
# butuh Postgres; memakai schema sementara
DATABASE_DSN="dbname=... host=..." pytest tests/integration/test_serving_postgres.py -m integration
```

## Batasan

- `cell_daily.label_risk` adalah label historis D..D+2 untuk latihan model,
  bukan prediksi. Jangan dipakai sebagai "risiko sekarang" di dashboard.
- Cuaca hanya 38 titik (satu kota per provinsi), jadi berlaku tingkat provinsi.
- Sebagian hari punya `weather_complete = false` bila jam teramati < 20.
- API membaca Postgres bila `DATABASE_DSN` diisi; Parquet hanya fallback lokal
  dan tes.
- `/predictions/daily` hanya menerima `horizon_days=0` (same-day D) dan `2` (risiko D-D+2); nilai lain ditolak **400**.

## Portal statis

Halaman HTML tanpa database, membaca `catalog.json` dan `lineage.json` dari
`GOLD_CATALOG_ROOT` (bawaan `data/gold/_catalog`).

| Rute | Isi |
|---|---|
| `/` | ringkasan tabel dan lineage |
| `/catalog` | daftar tabel Gold + dataset raw (Bronze), owner, retensi, sumber |
| `/catalog/<nama>` | detail tabel Gold atau dataset raw dan skemanya |
| `/lineage` | node per layer dan daftar edge |

Kalau katalog belum ada, halaman tetap 200 dan menampilkan perintah yang harus
dijalankan, bukan error.

```bash
task gold-catalog      # hasilkan catalog.json dan lineage.json
task serving-dev       # buka http://127.0.0.1:8000
```

## Compose ringan

`compose/vps-core.yml` memberi profil `full` pada Prefect, Postgres, dan

| Perintah | Yang naik |
|---|---|
| `task up-ui` | API dan portal saja |
| `task up-core` | core lengkap, termasuk Postgres |
| `task up-sso` | API, Caddy, Authelia, dan Grafana |

## Uji SSO lokal

Authelia 4.39 menolak skema http, jadi uji lokal memakai HTTPS dengan CA
internal Caddy (`local_certs`). Domain uji memakai `nip.io` agar tidak perlu
mengubah `/etc/hosts`.

1. Isi `.env`: `BASE_DOMAIN=127.0.0.1.nip.io`, `SCHEME=https`,
   `AUTH_URL=https://auth.127.0.0.1.nip.io` (atau dengan `:18443` bila memakai
   `compose/local.override.yml`: `AUTH_URL=https://auth.127.0.0.1.nip.io:18443`),
   `AUTHELIA_SESSION_SECRET=<acak minimal 32 karakter>`,
   `AUTHELIA_VIEWER_PASSWORD_HASH` dan `AUTHELIA_ADMIN_PASSWORD_HASH`.
2. Jalankan `python scripts/render_authelia.py` (atau `task up-sso` yang juga
   me-render `infra/authelia/configuration.yml` dan `users.yml`). Script
   menurunkan `authelia_url` dan `default_redirection_url` dari `AUTH_URL`,
   termasuk port lokal non-standar `:18443`.
3. Buka `https://app.127.0.0.1.nip.io:18443` (dengan local override; tanpa
   override gunakan port standar). Agar Chrome tanpa warning, percayai root CA
   lokal Caddy sekali di Windows:
   `docker cp karhutla-caddy:/data/caddy/pki/authorities/local/root.crt caddy-root.crt`
   lalu `certutil -user -addstore -f Root caddy-root.crt`, kemudian restart
   Chrome. Alternatif cepat untuk demo: Advanced → Proceed atau `curl -k`.

`infra/authelia/users.yml` tidak lagi disimpan di Git. Buat hash kata sandi
dengan `python -c "from argon2 import PasswordHasher; print(PasswordHasher().hash('sandi'))"`,
lalu base64-kan dan isi ke `AUTHELIA_VIEWER_PASSWORD_HASH_B64` /
`AUTHELIA_ADMIN_PASSWORD_HASH_B64`. Satu langkah:

```powershell
python -c "import base64; from argon2 import PasswordHasher; print(base64.b64encode(PasswordHasher().hash('sandi').encode()).decode())"
```

Yang diharapkan:

| Uji | Hasil |
|---|---|
| Buka portal tanpa login | redirect/link ke `https://auth.127.0.0.1.nip.io:18443` (dengan local override) |
| Login viewer, buka portal | 200 |
| Viewer buka `/admin` | 403 |
| Grafana setelah login portal | langsung masuk, tanpa login kedua |

`/admin` memakai dependency admin di API; viewer mendapat 403 dan akses dicatat ke `data/audit/access.jsonl`.

## Demo layanan kosong


| Host | viewer | admin | Catatan |
|---|---|---|---|
| `app.*` | 200 | 200 | portal |
| `grafana.*` | 200 | 200 | masuk otomatis lewat `auth.proxy` |
| `prefect.*` | 403 | 200 | hanya admin, karena bisa menjalankan job |

Batasan memorinya 1500 MB, dan pada mesin ini terpakai sekitar 900 MB saat
inisialisasi.

`task down-demo` menghentikan layanan demo tanpa menghapus volume.

## Contoh request-response nyata (20 Des 2026)

Contoh lengkap (dipotong maks 3 baris) untuk seluruh **17 endpoint serving**
(termasuk `/weather/summary`, `/air-quality/summary`, `/readyz`, dan
`/meta/latest`) + empat contoh validasi parameter **400** (tanggal invalid,
`limit=1001`, `horizon_days=1`, `horizon_days=3`) ada di
`evidence/artifacts/f10-api-examples-20261220b.json`. Contoh sebelumnya
(`f10-api-examples-20261220.json`) dipertahankan sebagai snapshot historis
sebelum penambahan `/readyz` dan `/meta/latest`.

```powershell
curl http://127.0.0.1:8010/health
curl "http://127.0.0.1:8010/hotspots/summary?start=2026-09-01&end=2026-09-02"
curl "http://127.0.0.1:8010/predictions/daily?date=2026-11-29&horizon_days=2&limit=3"
curl "http://127.0.0.1:8010/predictions/daily?date=invalid"   # 400
```
