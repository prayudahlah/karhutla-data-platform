# Deploy Runbook

Dokumen ini adalah urutan terdokumentasi untuk deploy lokal dan clean-clone
redeploy (F-01). Topologi dan pemisahan service/storage ada di
`docs/topology.md`; matriks port/volume/healthcheck/resource limit ada di
bagian bawah dokumen ini.

## Prasyarat

- Docker Desktop / Docker Engine dengan Compose v2 menyala.
- Git tersedia; clone branch `dev`.
- `.env` lokal tersedia di root repo (gitignored, **jangan commit**). Isi
  minimal mengikuti `.env.example`; secret wajib:
  `POSTGRES_PASSWORD`, `AUTHELIA_SESSION_SECRET` (minimal 32 karakter),
  `AUTHELIA_VIEWER_PASSWORD_HASH_B64` / `AUTHELIA_ADMIN_PASSWORD_HASH_B64`
  (bila `infra/authelia/users.yml` belum dirender), kredensial Garage, dan
  kunci sumber data yang dipakai (FIRMS/Telegram opsional).
- Konfigurasi hasil render dibuat dari `.env` dan tidak di-commit:
  `infra/authelia/configuration.yml`, `infra/authelia/users.yml`,
  `infra/alertmanager/alertmanager.yml`.
- `infra/garage/garage.toml` juga gitignored (berisi `rpc_secret`/token admin).
  Pada clone bersih, salin dari secret store/checkout aman atau buat dari
  `infra/garage/garage.toml.example` mengikuti `docs/runbooks/garage-bronze.md`
  **sebelum** `docker compose up`. Jika file ini tidak ada, Docker Desktop dapat
  membuat direktori di path bind mount dan Garage gagal start
  (`Loading configuration from /etc/garage.toml... Is a directory`).
- Untuk stack berisi data di lokal: `data/` dan `stream/data/` tidak dibawa
  Git (gitignored). Siapkan dari backup/snapshot yang disetujui atau salin dari
  checkout sebelumnya; untuk clone kosong murni, lihat bagian
  **Data pada clean clone**.

## Urutan deploy dari clone bersih

1. Clone repository dan pastikan working tree bersih:

```powershell
git clone --branch dev <url-repo> <folder-tujuan>
cd <folder-tujuan>
git status --short
```

2. Siapkan `.env` dan `infra/authelia/users.yml` (salin dari secret store /
   checkout aman sebelumnya; jangan pernah commit atau cetak isinya). Jika
   `users.yml` belum ada, isi `AUTHELIA_VIEWER_PASSWORD_HASH_B64` dan
   `AUTHELIA_ADMIN_PASSWORD_HASH_B64` di `.env` lalu script akan merendernya.
   Render konfigurasi lain (script memuat `.env` root otomatis;
   `task sso-config` / `task render-alertmanager` juga bisa dipakai bila Task
   terpasang):

```powershell
python scripts/render_authelia.py
python scripts/render_alertmanager.py
```

3. Siapkan data host bila stack harus berisi data (lihat bagian berikut).
4. Nyalakan stack penuh (lokal Windows memakai `compose/local.override.yml`):

```powershell
docker compose --env-file .env -p karhutla `
  -f compose/base.yml -f compose/vps-stream.yml -f compose/dev.yml `
  -f compose/vps-batch.yml -f compose/vps-core.yml `
  -f compose/vps-portal.yml -f compose/observability.yml `
  -f compose/local.override.yml `
  --profile full --profile sso up -d --build
```

Untuk VPS/Linux tanpa override lokal, hilangkan `compose/local.override.yml`
dan sesuaikan port/bind di `.env` (`POSTGRES_BIND_ADDR`, `GARAGE_BIND_ADDR`,
dsb.).

5. Pasang jadwal Windows (khusus host lokal):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_schedules.ps1
powershell -ExecutionPolicy Bypass -File scripts\install_worker_startup.ps1
```

Task yang dibuat: Gold Daily 03.00, Gold Maintenance Minggu 05.00, Backup
04.30, dan Prefect Worker tiap 15 menit + autostart. Worker host ini adalah
proses terpisah dari storage dan dari Compose lokal; container
`prefect-worker` hanya aktif dengan `--profile container-worker` untuk
VPS/Linux.

6. Verifikasi kesiapan stack:

```powershell
docker compose --env-file .env -p karhutla `
  -f compose/base.yml -f compose/vps-stream.yml -f compose/dev.yml `
  -f compose/vps-batch.yml -f compose/vps-core.yml `
  -f compose/vps-portal.yml -f compose/observability.yml `
  -f compose/local.override.yml --profile full --profile sso ps

python scripts/verify_deploy.py --output evidence/artifacts/f01-deploy-check.json
```

`verify_deploy.py` memeriksa semua container long-running berstatus running,
healthcheck hijau (kecuali Loki yang diverifikasi lewat probe HTTP `/ready`),
serta probe endpoint API/Prometheus/Alertmanager/Loki/Alloy/Prefect/MLflow.
`redpanda-init` adalah job one-shot yang seharusnya `Exited (0)`.

## Data pada clean clone

Repo tidak membawa `.env`, `data/`, `stream/data/`, maupun volume Docker.
Ada dua mode:

- **Clone kosong untuk uji kode/servis:** buat direktori host yang dibutuhkan
  (`data/audit`, `data/metrics`, `data/batch`, `stream/data/state`,
  `stream/data/spool`, dll.) agar bind mount tidak membuat folder root.
  API `/livez` dan healthcheck container tetap siap; `/health` akan melaporkan
  data Gold belum ada sampai data/restore dijalankan.
- **Redeploy stack berisi data (uji persistensi):**
  - Named volume (`karhutla-postgres-data`, `karhutla-prefect-data`,
    `karhutla-redpanda-data`, `karhutla-garage-data`, `karhutla-garage-meta`,
    `karhutla-mlflow-data`, `karhutla-prometheus-data`,
    `karhutla-alertmanager-data`, `karhutla-loki-data`, `karhutla-alloy-data`,
    `karhutla-grafana-data`, dll.) melekat pada nama volume, bukan path clone;
      `docker compose down` **tanpa `-v`** mempertahankannya.
  - Bind mount `../data` dan `../stream/data` mengikuti path checkout; salin
    `data/` dan `stream/data/` dari checkout lama atau restore dari backup
    (`scripts/backup.py`, `scripts/restore.py`, `scripts/backup_garage.py`;
    lihat runbook backup) sebelum `up`.
  - Jangan pernah menjalankan `down -v` pada stack berisi data tanpa backup
    yang sudah diverifikasi.

## Uji restart dan persistensi

Baseline data penting sebelum/sesudah deploy dan restart:

- `/health` API: row counts, snapshot Iceberg, jumlah/umur prediksi;
- jumlah/byte objek Garage untuk prefix penting (`bronze/`, `silver/`,
  `gold/`);
- jumlah baris 4 mart Postgres (`gold_cell_daily`, `gold_province_daily`,
  `gold_burn_scar_monthly`, `gold_risk_prediction_daily`);
- daftar deployment Prefect dan artefak/eksperimen MLflow;
- file state lokal (watermark/audit) dan heartbeat.

Restart komponen penting (`postgres`, `garage`, `redpanda`, `api`,
`prefect-server`, `mlflow`) atau `docker compose restart`, tunggu healthcheck
hijau, lalu bandingkan baseline. Bukti Paket C tersimpan di
`evidence/F-01-deployment.md` dan `evidence/artifacts/f01-*`.

## Health check endpoint

| Layanan | URL / probe | Catatan |
|---|---|---|
| API | `http://127.0.0.1:8010/livez`, `/health` | `/livez` liveness container; `/health` readiness + freshness Gold |
| Prometheus | `http://127.0.0.1:9090/-/ready` | healthcheck container `wget` |
| Alertmanager | `http://127.0.0.1:9093/-/ready` | healthcheck container `wget` |
| Loki | `http://127.0.0.1:3100/ready` | image tanpa shell/wget; healthcheck container N/A, diverifikasi probe eksternal |
| Alloy | `http://127.0.0.1:12345/-/ready` | healthcheck container via TCP `/dev/tcp` bash |
| Prefect Server | `http://127.0.0.1:4200/api/health` | healthcheck container Python urllib |
| Prefect Services | koneksi `http://prefect-server:4200/api/health` | service proses tanpa endpoint sendiri; healthcheck mengecek konektivitas API |
| MLflow | `http://127.0.0.1:15000/health` | healthcheck container Python urllib |
| Redpanda Console | `http://127.0.0.1:18080/` (root SPA 200) | healthcheck container `wget` |
| node-exporter | `http://127.0.0.1:9100/metrics` | healthcheck container `wget` |
| docker-socket-proxy | `http://127.0.0.1:2375/_ping` (internal) | healthcheck container `wget`; port tidak dipublikasikan |
| Garage WebUI | `http://127.0.0.1:3909` | healthcheck `curl` (image tanpa shell) |

## Inventory port/volume (lokal, `compose/local.override.yml`)

| Service | Port host | Bind | Volume persisten | Healthcheck | Limit RAM/CPU |
|---|---:|---|---|---|---|
| API | 8010 -> 8000 | `127.0.0.1` | `../data` ro, `../data/audit` | `/livez` | `1g` / `1.0` |
| Postgres | 15432 -> 5432 | `127.0.0.1` | `postgres-data` | `pg_isready` | `1g` / `1.0` |
| Prefect Server | 4200 -> 4200 | `127.0.0.1` | `prefect-data` | `/api/health` | `1g` / `1.0` |
| Prefect Services | - | internal | `prefect-data` | koneksi API Prefect | `512m` / `0.5` |
| Prefect Worker (profile container) | - | internal | `../` mount | cek proses worker | `2g` / `1.0` |
| Redpanda | 19092, 9644 | `127.0.0.1` | `redpanda-data` | `rpk cluster health` | `1536m` / `1.0` |
| redpanda-init | - | internal | - | one-shot `Exited (0)` | - |
| Redpanda Console | 18080 -> 8080 | `127.0.0.1` | - | root HTTP 200 | `512m` / `0.5` |
| Producer | 9101 -> 9101 | `127.0.0.1` | `../stream/data` | heartbeat file | `512m` / `0.5` |
| Consumer | 9102 -> 9102 | `127.0.0.1` | `../data/batch` | heartbeat file | `512m` / `0.5` |
| Garage | 3900-3903 | `127.0.0.1` | `garage-data`, `garage-meta` | `/garage status` | `1536m` / `1.0` |
| Garage WebUI | 3909 -> 3909 | `127.0.0.1` | - | curl `/` | `256m` / `0.25` |
| MLflow | 15000 -> 5000 | `127.0.0.1` | `mlflow-data` | `/health` | `1g` / `1.0` |
| Caddy | 18088 -> 80, 18443 -> 443 | `127.0.0.1` lokal (VPS `80/443`) | `caddy-data`, `caddy-config` | `caddy version` | `256m` / `0.5` |
| Authelia | 9091 internal | internal | `authelia-data` | `/app/healthcheck.sh` | `256m` / `0.5` |
| Grafana | via Caddy | internal | `grafana-data` | `/api/health` | `512m` / `0.5` |
| Prometheus | 9090 -> 9090 | `127.0.0.1` | `prometheus-data` | `/-/ready` | `1g` / `0.5` |
| Alertmanager | 9093 -> 9093 | `127.0.0.1` | `alertmanager-data` | `/-/ready` | `512m` / `0.25` |
| node-exporter | 9100 -> 9100 | `127.0.0.1` | `../data/metrics` ro | `/metrics` | `128m` / `0.1` |
| Loki | 3100 -> 3100 | `127.0.0.1` | `loki-data` | N/A container; probe `/ready` | `1g` / `0.5` |
| Alloy | 12345 -> 12345 | `127.0.0.1` | `alloy-data` | TCP `127.0.0.1:12345` | `512m` / `0.5` |
| docker-socket-proxy | - | internal | socket Docker `:ro` | `/_ping` | `128m` / `0.25` |

Catatan: limit diterapkan di file Compose (`mem_limit`/`cpus`) pada
2026-12-19; nilai CPU `0.1` berarti 10% satu core (nanoCpus 100000000).
Alert resource (RAM/disk >93%) tetap berjalan di host; limit container tidak
mengubah ambang alert host. Semua service long-running memiliki healthcheck
kecuali Loki yang imagenya tidak menyediakan shell/HTTP client; Loki tetap
diverifikasi lewat probe `/ready` pada `scripts/verify_deploy.py`.

## Stop dan rollback

Gunakan `down` dengan file Compose yang sama. Jangan memakai `-v` bila data
persisten harus dipertahankan. Jika clean-clone deploy gagal, jalankan `down`
tanpa `-v` dari clone, lalu nyalakan kembali stack dari checkout utama dengan
perintah yang sama; volume dan data host tetap utuh.
