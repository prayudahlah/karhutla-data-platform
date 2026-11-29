# Alert Runbook

## Alert A: job gagal

**Alert:** `KarhutlaApiErrorRateHigh` atau job Prefect gagal.

1. Buka Prefect: `http://localhost:4200`.
2. Cek run terakhir dan log task.
3. Kalau penyebabnya data, cek `data/gold/_iceberg/current.json` dan `publish_state.json`.
4. Jalankan ulang flow setelah penyebab diperbaiki.

## Alert B: stream lag atau freshness tinggi

**Alert:** `KarhutlaConsumerLagOrFreshnessHigh`.

1. Cek `task lag` atau Redpanda Console `http://127.0.0.1:18080`.
2. Cek log consumer: `docker logs --tail 100 karhutla-firms-consumer`.
3. Cek producer: `docker logs --tail 100 karhutla-firms-producer`.
4. Kalau producer berhenti, cek `FIRMS_MAP_KEY` dan koneksi ke NASA FIRMS.
5. Setelah pulih, pastikan `firms_consumer_lag` turun dan freshness kembali normal.

## Alert C: service atau resource bermasalah

**Alert:** `KarhutlaProducerDown` atau `up == 0`.

1. `docker compose ps` untuk melihat container yang mati.
2. Nyalakan ulang service yang bermasalah.
3. Cek Prometheus target: `http://localhost:9090/targets`.
4. Cek Grafana dashboard **Karhutla Overview**.
5. Kalau alert masih aktif, cek Alertmanager `http://localhost:9093`.

## Telegram

Isi `.env`:

```text
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
```

Lalu:

```powershell
python scripts/render_alertmanager.py
docker restart karhutla-alertmanager
```
