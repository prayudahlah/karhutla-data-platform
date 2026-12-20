# F-14 ? Metrics dan Structured Logs

Status: **selesai** (19 Des 2026).

## Metrik yang tersedia

| Kategori | Metrik / sumber | Verifikasi |
|---|---|---|
| Resource node (CPU/memory/disk) | node-exporter (`node_memory_*`, `node_filesystem_*`, CPU collector) | target `node-exporter:9100` up; panel Grafana |
| Status/durasi/rows job Prefect | `prefect_job_status`, `prefect_job_duration_seconds`, `prefect_job_rows`, `prefect_job_error_rows` | textfile node-exporter penulis LF (bukan CRLF); tampil di Prometheus & Grafana |
| Model version inference | `prefect_model_info` | tampil di Prometheus; nilai model same-day + D-D+2 |
| Backlog/freshness stream | `firms_consumer_lag`, `firms_freshness_seconds`, `firms_last_poll_timestamp_seconds` | producer & consumer ter-scrape; panel Grafana |
| Error API | `api_requests_total{status=~"5.."}` + panel rasio 5xx | request error terkontrol tercatat 500 di log; panel memakai `or vector(0)` |
| Error inference | `prefect_job_status=0` + `prefect_job_error_rows` | flow gagal sengaja menulis status 0/error_rows 1; recovery menulis 1/0 |

## Structured logs

Semua log aplikasi memakai JSON dengan field `timestamp`, `severity`, `service`, `run_id`:
- API: `serving-api` (`src/serving/request_log.py`, `X-Run-ID`), error DSN diredaksi (`<redacted>`).
- Producer: `firms-producer` (`stream/src/firms_stream.py` + `stream/src/jsonlog.py`).
- Consumer: `firms-consumer` (`stream/src/consumer.py` + `jsonlog`).
- Flow Prefect: `prefect-ml-inference` / `prefect-gold-daily` (`common.structured_log`).
- Host worker: `scripts/run_worker.ps1` menulis log UTF-8 live ke `logs/prefect-worker.log`; Alloy men-tail file ini lewat volume `../logs:/var/log/karhutla-host:ro`.

Contoh baris log tersimpan di `evidence/artifacts/f14-structured-log-sample.jsonl`.

## Tracing error end-to-end

1. **Error inference (punya run/input):** flow `alert-a-fail-20261219` (`ml-inference-daily`) gagal karena `model_dirs=["data/gold/models/does-not-exist"]` dengan `run_id=trace-f14-alert-a-20261219`.
   - Log JSON ERROR di Prefect flow log: `evidence/artifacts/f14-flow-error-log.csv`.
   - Event lineage failed dengan `run_id` sama di `lineage/events.jsonl`.
   - Metrik: `prefect_job_status{exported_job="ml-inference-daily"} 0`, `prefect_job_error_rows 1`.
   - Recovery flow `alert-a-recover-20261219` Completed; status kembali 1, error_rows 0.
2. **Error API (punya X-Run-ID di Loki):** request `GET /predictions/daily` dengan header `X-Run-ID: trace-api-f14-20261219` saat Postgres dihentikan terkontrol menghasilkan HTTP 500; log JSON ERROR `service=serving-api`, `run_id=trace-api-f14-20261219` muncul di Loki (query `{project="karhutla",container="karhutla-api"} |= "trace-api-f14-20261219"`) dengan password DSN teredaksi `<redacted>`. Postgres dinyalakan kembali dan API pulih (`/health` ok).

## Loki/Alloy/Grafana

- Loki + Alloy hidup; retensi 7 hari; redaksi token/Authorization/password/secret.
- Alloy men-tail container Docker + file log worker host; `stage.drop older_than=2h` membuang backlog lama agar tidak memicu `entry too far behind`.
- Warning reconnect Docker socket proxy dari container lama masih bisa muncul sporadically dan tidak memblokir pengiriman log terbaru (log API/host worker terbaru terverifikasi masuk Loki).
- Dashboard Grafana `Karhutla Overview` (`infra/grafana/dashboards/karhutla-overview.json`) ditambah panel: status job Prefect, durasi job, rows & error rows, model version, API error rate 5xx, alert firing, umur polling producer FIRMS, plus panel lama (API latency/rate, producer events, lag, freshness, service up). Dashboard `Karhutla Logs` tetap tersedia.

## Bukti

- `evidence/artifacts/f14-trace-20261219.json`
- `evidence/artifacts/f14-structured-log-sample.jsonl`
- `evidence/artifacts/f14-flow-error-log.csv`
- `evidence/artifacts/alert-A-timeline-20261219.json`
- `evidence/artifacts/gold-garage-sync-20261218.json` (tidak terkait langsung)
