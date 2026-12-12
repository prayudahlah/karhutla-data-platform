# Log Runbook

## Stack

| Komponen | Fungsi | Port lokal |
|---|---|---|
| Loki | menyimpan dan query log | `127.0.0.1:3100` |
| Alloy | membaca log Docker, redaksi, push ke Loki | `127.0.0.1:12345` |
| Grafana | datasource `loki`, dashboard **Karhutla Logs** | lewat SSO/Caddy |

File konfigurasi:

- `infra/loki/loki-config.yml`
- `infra/alloy/config.alloy`
- `infra/grafana/provisioning/datasources/loki.yml`
- `infra/grafana/dashboards/karhutla-logs.json`

## Nyalakan dan cek

```powershell
docker compose --env-file .env `
  -f compose/base.yml -f compose/vps-core.yml -f compose/vps-portal.yml `
  -f compose/observability.yml --profile sso up -d loki alloy

curl.exe -s http://127.0.0.1:3100/ready
curl.exe -s http://127.0.0.1:12345/-/ready
```

Log service:

```powershell
docker logs --tail 100 karhutla-loki
docker logs --tail 100 karhutla-alloy
```

## Query

Label yang dipakai: `container`, `service`, `project`, `stream`.

```powershell
# daftar container yang sudah masuk
curl.exe -s http://127.0.0.1:3100/loki/api/v1/label/container/values

# log API terbaru
curl.exe -sG http://127.0.0.1:3100/loki/api/v1/query_range `
  --data-urlencode 'query={container="karhutla-api"}' `
  --data-urlencode 'limit=20'
```

Contoh LogQL di Grafana Explore:

```logql
{project="karhutla"}
{container="karhutla-api"} |= "ERROR"
{project="karhutla"} |~ "(?i)error|exception|traceback|failed"
sum by (container) (count_over_time({project="karhutla"}[5m]))
```

## Retensi dan disk

- Retensi: `168h` (7 hari), diatur di `infra/loki/loki-config.yml`.
- Data: volume `karhutla-loki-data`.
- Cek pemakaian:

```powershell
docker system df -v | Select-String 'karhutla-loki-data'
```

Kalau disk penuh, turunkan `retention_period`, lalu restart Loki. Jangan hapus
volume tanpa kebutuhan; data log akan hilang.

## Redaksi

Alloy meredaksi:

- token bot Telegram (`bot<id>:...`),
- header `Authorization: Bearer ...`,
- nilai `token`, `api_key`, `password`, `secret`.

Uji dengan nilai palsu:

```powershell
docker run -d --name alloy-redaction-test `
  --label com.docker.compose.project=karhutla `
  --label com.docker.compose.service=redaction-test `
  alpine:3.21 sh -c "echo 'bot123456:FAKE_TOKEN_FOR_TEST password=hunter2'; sleep 120"
```

Cari `{container="alloy-redaction-test"}`; hasilnya harus berisi
`bot123456:<redacted>` dan `password=<redacted>`. Hapus container uji setelahnya.

## Troubleshooting

### Alloy tidak menemukan container

- Pastikan `/var/run/docker.sock` di-mount read-only.
- Cek `docker logs karhutla-alloy` untuk `permission denied` atau
  `could not inspect container info`.
- Pastikan container target punya label Compose
  `com.docker.compose.project=karhutla`; discovery Alloy memfilter project ini.

### Loki menolak log lama

Gejala: `entry too old` atau `entry too far behind`.

- Konfigurasi saat ini memakai `reject_old_samples: false` agar log historis
  container tidak menggagalkan batch.
- Retensi tetap 7 hari; compactor akan menghapus data lama.
- Kalau ingin menolak data lama, set `reject_old_samples: true` dan sesuaikan
  `reject_old_samples_max_age`, lalu restart Loki.

### Log tidak muncul di Grafana

1. Cek `curl :3100/ready`.
2. Cek label container di Loki.
3. Cek Alloy UI `http://127.0.0.1:12345` untuk status component.
4. Cek datasource `loki` di Grafana provisioning; restart Grafana setelah
   mengubah file datasource.

### DNS container bermasalah

Kalau container tidak bisa resolve hostname eksternal, cek `/etc/resolv.conf`
dan tambahkan `dns` publik pada service terkait. Untuk stack ini, Alertmanager
sudah memakai `8.8.8.8` dan `1.1.1.1`; Alloy/Loki hanya butuh DNS internal
`loki` dan Docker socket.
