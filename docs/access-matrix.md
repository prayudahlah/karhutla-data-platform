# Access Matrix — F-16

Matriks ini menjelaskan autentikasi dan otorisasi yang benar-benar diterapkan
pada API serving, portal, layanan operasional internal, dan lapisan data.

## Peran

| Peran | Sumber grup | Cakupan |
|---|---|---|
| Anonim | tanpa `Remote-User` | Hanya endpoint kesehatan internal (`/livez`, `/readyz`, `/health`), `/metrics` internal, dan HTML shell portal pada API loopback; akses publik lewat Caddy/Authelia tetap wajib login |
| `viewer` | `Remote-Groups: viewer` (atau user SSO tanpa grup admin/operator) | Login SSO; akses data read-only; tidak boleh `/admin` maupun `/ops/status` |
| `operator` | `Remote-Groups: operator` | Login SSO; akses data read-only + `/ops/status`; bukan pengelola `/admin` |
| `admin` | `Remote-Groups: admin` | Login SSO; akses data read-only + `/ops/status` + `/admin` + pengelolaan layanan operasional |
| Internal scraper | jaringan container | `/metrics` untuk Prometheus; tidak melewati publik |

## Matriks path API

`AUTH_REQUIRED=true` adalah default Compose/VPS. Pada `AUTH_REQUIRED=false`
(di-set hanya oleh `compose/local.override.yml` untuk demo lokal), pengecekan
header SSO dilewati—lihat catatan pembatasan jaringan demo di bawah.

| Path | Anonim (`AUTH_REQUIRED=true`) | Viewer | Operator | Admin | Audit log | Catatan |
|---|---|---|---|---|---|---|
| `GET /livez` | 200 | 200 | 200 | 200 | tidak | Liveness container; tidak butuh Gold |
| `GET /readyz` | 200/503 | 200/503 | 200/503 | 200/503 | tidak | Readiness dependensi Gold tanpa `count(*)`; boleh tanpa login |
| `GET /health` | 200/503 | 200/503 | 200/503 | 200/503 | tidak | Deep diagnostics/freshness Gold (cache 10 dtk); bukan liveness probe |
| `GET /metrics` | 200 (loopback/internal) | 200 | 200 | 200 | tidak | Scrape Prometheus; bind `127.0.0.1` |
| `GET /docs`, `/openapi.json` | 200 (loopback) | 200 | 200 | 200 | tidak | Dokumentasi API; di produksi di belakang Caddy SSO |
| `GET /hotspots/*` | **401** | 200 (atau 400/503 data error) | 200/400/503 | 200/400/503 | tidak | Wajib `require_user`; read-only |
| `GET /frp/*` | **401** | 200/400/503 | 200/400/503 | 200/400/503 | tidak | Wajib `require_user` |
| `GET /burn-scar/*` | **401** | 200/400/503 | 200/400/503 | 200/400/503 | tidak | Wajib `require_user` |
| `GET /weather/*` | **401** | 200/400/503 | 200/400/503 | 200/400/503 | tidak | Wajib `require_user` |
| `GET /air-quality/*` | **401** | 200/400/503 | 200/400/503 | 200/400/503 | tidak | Wajib `require_user` |
| `GET /cells/*` | **401** | 200/400/503 | 200/400/503 | 200/400/503 | tidak | Wajib `require_user` |
| `GET /meta/*` | **401** | 200/400/503 | 200/400/503 | 200/400/503 | tidak | Wajib `require_user` |
| `GET /predictions/daily` | **401** | 200/400/503 | 200/400/503 | 200/400/503 | **ya** | Wajib `require_user`; akses sensitif dicatat |
| `GET /admin` | **401** | **403** | **403** | **200** | **ya** | Wajib `require_admin` |
| `GET /ops/status` | **401** | **403** | **200** | **200** | **ya** | Wajib `require_operator` |
| `GET /` `/dashboard` `/peta` `/catalog` `/lineage` dkk. | 200 shell/metadata | 200 | 200 | 200 | tidak | Halaman HTML/portal; data nyata diambil lewat API yang wajib login; akses eksternal lewat Caddy/Authelia |

## Matriks layanan operasional

Semua port internal di-bind ke `127.0.0.1` pada Compose lokal
(`compose/local.override.yml`) dan default Compose VPS; hanya Caddy yang menjadi
edge HTTP/HTTPS. UI internal tidak dipublikasikan langsung ke host publik dan
hanya dapat dijangkau dari host/loopback atau lewat reverse proxy SSO.

| Layanan / path | Port lokal | Akses |
|---|---:|---|
| Caddy + Authelia | `127.0.0.1:18088`, `127.0.0.1:18443` | Edge SSO untuk `app.*`, `auth.*`, `grafana.*`, `prefect.*` |
| FastAPI | `127.0.0.1:8010` | Loopback; auth default via header SSO |
| Prefect Server | `127.0.0.1:4200` | Loopback; UI/API produksi di belakang Caddy SSO |
| Grafana | internal / via Caddy | `GF_AUTH_PROXY_ENABLED=true`, anonymous false, sign-up false |
| Prometheus | `127.0.0.1:9090` | Loopback operasional |
| Alertmanager | `127.0.0.1:9093` | Loopback operasional |
| Loki | `127.0.0.1:3100` | Loopback operasional |
| Alloy | `127.0.0.1:12345` | Loopback operasional |
| Postgres | `127.0.0.1:15432` | Loopback; kredensial dari `.env` |
| Garage | `127.0.0.1:3900-3903` | Loopback; kredensial dari `.env` |
| Garage WebUI | `127.0.0.1:3909` | Loopback |
| Redpanda | `127.0.0.1:19092`, `9644` | Loopback; internal `redpanda:9092` |
| Redpanda Console | `127.0.0.1:18080` | Loopback |
| MLflow | `127.0.0.1:15000` | Loopback |
| docker-socket-proxy | internal | Tidak ada port host; socket Docker mount `:ro`, `POST=0` |

## Akses data

| Data | Lokasi | Akses | Klasifikasi |
|---|---|---|---|
| Bronze/Silver/Gold objek | Garage bucket `lakehouse` (`s3://lakehouse`) | Kredensial S3 di `.env`; port Garage loopback | Data publik agregat/lingkungan, kredensial rahasia |
| Mart serving | Postgres schema `public` | `DATABASE_DSN` dari `.env`; API read-only | Data publik agregat |
| Iceberg canonical | `data/gold/_iceberg` + mirror `s3://lakehouse/gold/iceberg` | Host worker/lokal + Garage | Data publik |
| Audit log | `data/audit/access.jsonl` | Host/container API, tidak di-commit | Log akses sensitif (user/groups/path/status/ts/run_id) |
| Secret/config | `.env`, `infra/authelia/users.yml`, `infra/alertmanager/alertmanager.yml` | Gitignored, hanya host/container runtime | Rahasia — jangan commit/cetak |

## Pembatasan jaringan demo lokal

- `compose/local.override.yml` memakai `AUTH_REQUIRED: ${AUTH_REQUIRED:-true}`:
  auth lokal aktif secara default. Untuk bypass lokal yang disadari, set
  `AUTH_REQUIRED=false` di `.env` (gitignored); **jangan dipakai di VPS/produksi**.
- Semua port host pada override lokal di-bind ke `127.0.0.1` (termasuk Caddy),
  sehingga tidak terbuka ke LAN secara default. Untuk demo LAN, buka port Caddy
  secara sadar dan dokumentasikan di risk register; jangan membuka port internal.
- Akses data lewat Caddy (`https://app.127.0.0.1.nip.io:18443`, `grafana.*`,
  `prefect.*`) wajib login Authelia dan menerima header `Remote-User`/
  `Remote-Groups` dari forward-auth; API loopback tanpa header SSO mengembalikan
  **401** saat `AUTH_REQUIRED=true`.
- Produksi/VPS memakai default Compose tanpa `local.override.yml`: Caddy
  `80/443` adalah edge publik, API/Postgres/Garage/Prefect/observability bind
  loopback atau jaringan internal.
- Belum ada NetworkPolicy/segmentasi L3 antar-container; isolasi saat ini
  mengandalkan bridge network Compose + binding port + SSO. Risiko residu
  tercatat di `docs/risk-register.md`.

## Bukti pengujian

- `tests/unit/test_access_matrix.py` — matriks 401/403/200, endpoint data wajib
  login, viewer/operator/admin, dan audit log untuk akses ditolak/diizinkan.
- `tests/unit/test_serving_auth.py` — test auth lama (admin/viewer/predictions/ops).
- `evidence/F-16-security.md` dan `evidence/artifacts/f16-*`.
