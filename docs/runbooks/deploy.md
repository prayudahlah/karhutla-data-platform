# Deploy Runbook

## Prasyarat

- Docker Desktop menyala
- `.env` terisi (Garage, FIRMS, SSO, Telegram opsional).
  Compose sekarang **mewajibkan** `POSTGRES_PASSWORD`, `AUTHELIA_SESSION_SECRET`
  (minimal 32 karakter), dan `AUTHELIA_VIEWER_PASSWORD_HASH_B64` /
  `AUTHELIA_ADMIN_PASSWORD_HASH_B64` bila `users.yml` belum ada.
- `infra/authelia/configuration.yml` **dan** `users.yml` sudah dirender
  (`task sso-config`)
- `infra/alertmanager/alertmanager.yml` sudah dirender

## Urutan deploy

1. Render konfigurasi:

```powershell
python scripts/render_authelia.py
python scripts/render_alertmanager.py
```

2. Nyalakan stack penuh:

```powershell
docker compose --env-file .env `
  -f compose/base.yml -f compose/vps-stream.yml -f compose/dev.yml `
  -f compose/vps-batch.yml -f compose/vps-core.yml `
  -f compose/vps-portal.yml -f compose/observability.yml `
  -f compose/local.override.yml --profile full --profile sso up -d
```

3. Cek status:

```powershell
docker compose --env-file .env `
  -f compose/base.yml -f compose/vps-stream.yml -f compose/dev.yml `
  -f compose/vps-batch.yml -f compose/vps-core.yml `
  -f compose/vps-portal.yml -f compose/observability.yml `
  -f compose/local.override.yml --profile full --profile sso ps
```

4. Pasang jadwal Windows (lokal):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_schedules.ps1
powershell -ExecutionPolicy Bypass -File scripts\install_worker_startup.ps1
```

Task yang dibuat: Gold Daily 03.00, Gold Maintenance Minggu 05.00, Backup
04.30, dan worker Prefect tiap 15 menit + autostart. Task memakai opsi
start-on-battery.

## Health check

| Layanan | URL |
|---|---|
| API | http://127.0.0.1:8010/health |
| Prediksi | http://127.0.0.1:8010/predictions/daily |
| Prometheus | http://127.0.0.1:9090/-/ready |
| Alertmanager | http://127.0.0.1:9093/-/ready |
| Loki | http://127.0.0.1:3100/-/ready |
| Alloy | http://127.0.0.1:12345/-/ready |
| Prefect | http://127.0.0.1:4200/api/health (lokal: `:14200`) |
| MLflow | http://127.0.0.1:5000/health |

## Stop

Gunakan `down` dengan file Compose yang sama. Jangan menghapus volume tanpa backup.


## Inventory port/volume (lokal, local.override)

| Service | Port host | Volume persisten | Healthcheck |
|---|---:|---|---|
| API | 8010 -> 8000 | `../data` (ro), `../data/audit` | `/livez` |
| Postgres | 15432 -> 5432 | `postgres-data` | `pg_isready` |
| Prefect Server | 4200 | `prefect-data` | `/api/health` |
| Redpanda | 19092, 9644 | `redpanda-data` | `rpk cluster health` |
| Redpanda Console | 18080 | - | belum |
| Producer | 9101 (metrics) | `../stream/data` | heartbeat file |
| Consumer | 9102 (metrics) | `../data/batch` | heartbeat file |
| Garage | 3900-3903 (loopback) | `garage-data`, `garage-meta` | `/garage status` |
| Garage WebUI | 3909 | - | image healthcheck |
| MLflow | 15000 -> 5000 | `mlflow-data` | `/health` |
| Prefect Worker | - | `../` mount | belum |
| Prefect Services | - | `prefect-data` | belum |
| Caddy | 18088, 18443 | `caddy-data`, `caddy-config` | `caddy version` |
| Authelia | - | `authelia-data` | `/app/healthcheck.sh` |
| Grafana | - (via Caddy) | `grafana-data` | `/api/health` |
| Prometheus | 9090 | `prometheus-data` | `/-/ready` |
| Alertmanager | 9093 | `alertmanager-data` | `/-/ready` |
| Node Exporter | 9100 | `../data/metrics` (textfile, ro) | `/metrics` |
| Loki | 3100 | `loki-data` | `/ready` |
| Alloy | 12345 | `alloy-data` | `/-/ready` |
| docker-socket-proxy | - | - | belum |

## Resource budget per layanan (target)

| Node | Service | RAM limit target | CPU target | Disk/pertumbuhan |
|---|---|---:|---:|---|
| stream | Redpanda | 1.0-1.5 GB | 1 core | volume `redpanda-data`; retensi topik 7/14 hari |
| stream | Producer | 256-512 MB | 0.5 core | spool JSONL; rotasi retensi state/spool |
| batch | Garage | 1-2 GB | 1 core | `garage-data` + `garage-meta`; ~100 MB/bulan data analitik |
| batch | Consumer | 256-512 MB | 0.5 core | state watermark + heartbeat kecil |
| batch | Prefect Worker | 2-4 GB | 1-2 cores | mount repo; cache sementara |
| batch | MLflow | 512 MB-1 GB | 0.5-1 core | `mlflow-data`; SQLite + artifact model |
| core | Postgres | 512 MB-1 GB | 1 core | `postgres-data`; mart salinan snapshot |
| core | API | 512 MB-1 GB | 1 core | `../data` ro + audit log |
| core | Prefect Server | 512 MB-1 GB | 1 core | `prefect-data` SQLite |
| core | Caddy/Authelia | 128-256 MB each | 0.25-0.5 core | volume data SSO/cert |
| core | Prometheus | 512 MB-1 GB | 0.5 core | `prometheus-data`; retensi TSDB default |
| core | Loki | 512 MB-1 GB | 0.5 core | `loki-data`; retensi 7 hari |
| core | Grafana/Alertmanager | 256-512 MB each | 0.25-0.5 core | volume data kecil |
| core | node_exporter | 64-128 MB | 0.1 core | metrik textfile kecil |

Catatan: angka di atas adalah target budget; nilai `mem_limit`/`cpus` penuh
masih perlu ditambahkan di Compose pada tahap hardening berikutnya.
