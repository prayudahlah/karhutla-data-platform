# Alert Runbook

Rule Prometheus ada di `infra/prometheus/rules/karhutla.yml`, dikirim lewat
Alertmanager ke Telegram (`send_resolved: true`).

## Ringkasan tiga alert wajib

| Kode | Alert | Kondisi | Window | Severity | Owner | Channel |
|---|---|---|---|---|---|---|
| A | `KarhutlaPrefectJobFailed` | `prefect_job_status == 0` | 1m | critical | data-platform | telegram |
| B | `KarhutlaConsumerLagOrFreshnessHigh` | `firms_consumer_lag > 1000` atau `time() - firms_last_poll_timestamp_seconds > 1800` | 10m | warning | data-platform | telegram |
| C | `KarhutlaNodeResourceHigh` | RAM terpakai > 93% atau disk terpakai > 93% | 15m | critical | infra | telegram |

Alert pendukung: `KarhutlaProducerDown` (target producer tidak bisa di-scrape
2 menit) dan `KarhutlaApiErrorRateHigh` (rasio 5xx API > 5% selama 5 menit).

## Alert A: job Prefect gagal

**Alert:** `KarhutlaPrefectJobFailed` (`prefect_job_status == 0`, window 1m).
Label `exported_job` pada metrik menunjukkan nama job (`ml-inference-daily`,
`gold-daily`, dst.).

1. Cek nilai metrik:
   `curl "http://127.0.0.1:9090/api/v1/query?query=prefect_job_status"` —
   lihat label `exported_job`.
2. Buka Prefect `http://127.0.0.1:4200`, cari flow run yang gagal dan buka
   log-nya (download log CSV / Prefect UI).
3. Cari log JSON terstruktur (`severity=ERROR`, `service`, `run_id`) di
   `logs/prefect-worker.log` atau Loki:
   `{project="karhutla",container="karhutla-prefect-worker-host"}`.
4. Cek event lineage gagal di `lineage/events.jsonl` dengan `run_id` yang sama.
5. Cek penyebab: misalnya artefak model tidak ditemukan, data Gold belum ada,
   atau konfigurasi environment. Jangan mengubah data produksi untuk menutupi
   error.
6. Perbaiki penyebab, jalankan ulang flow sampai `Completed`; pastikan
   `prefect_job_status{exported_job="..."} 1` dan alert resolved.

## Alert B: lag consumer atau polling FIRMS gagal

**Alert:** `KarhutlaConsumerLagOrFreshnessHigh`
(`firms_consumer_lag > 1000` atau umur polling sukses terakhir
`firms_last_poll_timestamp_seconds` > 1800 detik, window 10m).

Catatan: `firms_freshness_seconds` adalah umur data satelit (NRT FIRMS dapat
terlambat 1–4 jam) dan hanya untuk informasi dashboard, bukan pemicu alert.
Pemicu alert adalah kegagalan polling API FIRMS (spreadsheet: polling gagal
> 30 menit).

1. Cek lag: `task lag` atau Redpanda Console `http://127.0.0.1:18080`.
2. Cek umur polling per sumber:
   `curl "http://127.0.0.1:9090/api/v1/query?query=time()-firms_last_poll_timestamp_seconds"`
3. Cek log consumer: `docker logs --tail 100 karhutla-firms-consumer`.
4. Cek log producer: `docker logs --tail 100 karhutla-firms-producer` (log JSON
   terstruktur; cari `severity=WARNING/ERROR`).
5. Jika producer mati/API gagal, cek `FIRMS_MAP_KEY`, DNS, dan koneksi ke NASA
   FIRMS; jangan menganggap latensi data satelit sebagai kegagalan.
6. Setelah pulih, pastikan `firms_consumer_lag` turun dan
   `time() - firms_last_poll_timestamp_seconds` kembali < 1800; alert resolved.

## Alert C: service atau resource bermasalah

**Alert:** `KarhutlaNodeResourceHigh` (RAM atau disk > 93% selama 15 menit) atau
`KarhutlaProducerDown` (`up{job="firms-producer"} == 0` selama 2 menit).

Threshold 93% dipilih agar kondisi baseline laptop pengembangan (disk `C:` dan
RAM yang memang sering 85–90%) tidak membuat alert menyala permanen; nilai tetap
dapat diubah di rule + `tests/unit/test_observability_config.py` + runbook ini.

1. Cek pemakaian resource:
   - `curl "http://127.0.0.1:9090/api/v1/query?query=1-avg(node_memory_MemAvailable_bytes/node_memory_MemTotal_bytes)"`
   - `curl "http://127.0.0.1:9090/api/v1/query?query=max((node_filesystem_size_bytes{fstype!~\"tmpfs|overlay|squashfs\"}-node_filesystem_avail_bytes{fstype!~\"tmpfs|overlay|squashfs\"})/node_filesystem_size_bytes{fstype!~\"tmpfs|overlay|squashfs\"})"`
2. `docker compose ps` untuk melihat container yang mati atau proses uji beban.
3. Hentikan proses/container uji atau bebaskan resource sampai di bawah
   threshold; cek target Prometheus `http://127.0.0.1:9090/targets`.
4. Cek Grafana **Karhutla Overview** (panel resource/alert) dan Alertmanager
   `http://127.0.0.1:9093`.
5. Pastikan alert kembali resolved dan notifikasi resolved diterima.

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

`send_resolved: true` pada template membuat pesan resolved dikirim setelah
group interval Alertmanager (default 5 menit); metrik
`alertmanager_notifications_total{integration="telegram"}` akan bertambah lagi
setelah resolved terkirim.

## Bukti uji

Artefak timeline: `evidence/artifacts/alert-A-timeline-20261219.json`,
`alert-B-timeline-20261219.json`, `alert-C-timeline-20261219.json`; bukti
tracing error: `evidence/artifacts/f14-trace-20261219.json` dan
`evidence/artifacts/f14-structured-log-sample.jsonl`.
