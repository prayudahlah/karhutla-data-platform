# Alert Runbook

## Alert A: job gagal

**Alert:** `KarhutlaPrefectJobFailed` (metrik `prefect_job_status{job=...} == 0`).

1. Buka Prefect: `http://localhost:4200`.
2. Cek run terakhir dan log task.
3. Cek log JSON terstruktur (`service`, `run_id`, `severity`) untuk job terkait.
4. Kalau penyebabnya data, cek `data/gold/_iceberg/current.json` dan `publish_state.json`.
5. Jalankan ulang flow setelah penyebab diperbaiki dan pastikan metrik kembali 1.

## Alert B: stream lag atau freshness tinggi

**Alert:** `KarhutlaConsumerLagOrFreshnessHigh`.

1. Cek `task lag` atau Redpanda Console `http://127.0.0.1:18080`.
2. Cek log consumer: `docker logs --tail 100 karhutla-firms-consumer`.
3. Cek producer: `docker logs --tail 100 karhutla-firms-producer`.
4. Kalau producer berhenti, cek `FIRMS_MAP_KEY` dan koneksi ke NASA FIRMS.
5. Setelah pulih, pastikan `firms_consumer_lag` turun dan freshness kembali normal.

## Alert C: service atau resource bermasalah

**Alert:** `KarhutlaNodeResourceHigh` (RAM/disk > 85% selama 15 menit) atau `KarhutlaProducerDown` (`up == 0`).

1. Cek pemakaian resource: `http://localhost:9090/query` dengan query `node_memory_MemAvailable_bytes` atau disk usage.
2. `docker compose ps` untuk melihat container yang mati.
3. Nyalakan ulang service yang bermasalah.
4. Cek Prometheus target: `http://localhost:9090/targets`.
5. Cek Grafana dashboard **Karhutla Overview**.
6. Kalau alert masih aktif, cek Alertmanager `http://localhost:9093`.

## Telegram

Isi `.env` root repo:

```text
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
```

Render dan restart:

```powershell
task render-alertmanager
docker restart karhutla-alertmanager
docker exec karhutla-alertmanager amtool check-config /etc/alertmanager/alertmanager.yml
curl.exe -s http://127.0.0.1:9093/-/healthy
```

Uji kirim tanpa mencetak token:

```powershell
@'
from dotenv import load_dotenv
import os, requests

load_dotenv(".env")
token = os.environ["TELEGRAM_BOT_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]
r = requests.post(
    f"https://api.telegram.org/bot{token}/sendMessage",
    data={"chat_id": chat_id, "text": "Tes Telegram Alertmanager"},
    timeout=20,
).json()
print("sendMessage:", r.get("ok"))
'@ | .\.venv\Scripts\python.exe -
```

Kalau container Alertmanager gagal resolve `api.telegram.org` dengan
`server misbehaving`, pastikan service `alertmanager` memakai DNS publik
(`dns: [8.8.8.8, 1.1.1.1]` di `compose/observability.yml`) lalu recreate
service. Cek metrik notifikasi:

```powershell
curl.exe -s http://127.0.0.1:9093/metrics | Select-String 'notifications_(total|failed_total).*telegram'
```
