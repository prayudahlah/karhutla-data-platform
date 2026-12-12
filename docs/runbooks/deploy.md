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
| Metabase | http://127.0.0.1:3000/api/health |

## Stop

Gunakan `down` dengan file Compose yang sama. Jangan menghapus volume tanpa backup.
