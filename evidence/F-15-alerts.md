# F-15 ? Tiga Alert Diuji End-to-End

Status: **selesai** (19 Des 2026). Rule di `infra/prometheus/rules/karhutla.yml`;
runbook di `docs/runbooks/alert.md`; Alertmanager -> Telegram `send_resolved: true`.

## Konfigurasi alert wajib

| Kode | Alert | Kondisi | Window | Severity | Owner | Channel |
|---|---|---|---|---|---|---|
| A | `KarhutlaPrefectJobFailed` | `prefect_job_status == 0` | 1m | critical | data-platform | telegram |
| B | `KarhutlaConsumerLagOrFreshnessHigh` | `firms_consumer_lag > 1000` atau `time() - firms_last_poll_timestamp_seconds > 1800` | 10m | warning | data-platform | telegram |
| C | `KarhutlaNodeResourceHigh` | RAM terpakai > 93% atau disk terpakai > 93% | 15m | critical | infra | telegram |

Alert pendukung tetap ada: `KarhutlaProducerDown` dan `KarhutlaApiErrorRateHigh`.
Catatan desain: Alert B tidak memakai `firms_freshness_seconds` karena latensi NRT
FIRMS normal 1-4 jam (log producer menunjukkan median 198-241 menit); yang dipantau
adalah umur polling API sukses terakhir. Threshold C 93% dipilih karena baseline
RAM/disk laptop pengembangan 85-90% (kisaran teramati 85,3-90,4%).

## Hasil uji

| Alert | Trigger | Trigger -> firing | Delivery Telegram | Clear / resolved |
|---|---|---|---|---|
| A | Flow `ml-inference-daily` gagal sengaja `alert-a-fail-20261219` (`model_dirs` tidak ada, `run_id=trace-f14-alert-a-20261219`) -> `prefect_job_status=0` | pending `21:31:28Z`, firing setelah 1m (`21:32:28Z`) | Alertmanager active `21:32:28Z`, Telegram total 4->5, failed=0 | Recovery flow `alert-a-recover-20261219` Completed `21:36:18Z`, status kembali 1; alert resolved; Telegram total 5->6 (resolved) |
| B | File metrik uji `data/metrics/alert_b_test.prom` (poll timestamp lama), file dihapus `21:49:39Z` | pending `21:39:13Z`, firing `21:49:13Z` (10m) | Alertmanager active `21:49:25Z`, Telegram total 6->7, failed=0 | Alert resolved (`21:50:04Z`); Telegram resolved total 7->8 |
| C | Dua container uji memori sementara (300MB + 150MB) mendorong RAM > 93% | pending `21:50:58Z`, firing `22:05:58Z` (15m), teramati `22:06:11Z` | Alertmanager active `22:05:58Z`; Telegram total 8->9 pada `22:06:25Z`, failed=0 | Container dihentikan `22:06:30Z`; memori turun ke 89,5%; Prometheus/Alertmanager clear `22:06:55Z`; Telegram resolved total 9->10 (teramati `22:13:31Z`) |

## Artefak

- `evidence/artifacts/alert-A-timeline-20261219.json`
- `evidence/artifacts/alert-B-timeline-20261219.json`
- `evidence/artifacts/alert-C-timeline-20261219.json`
- `evidence/artifacts/f14-trace-20261219.json`
- `evidence/artifacts/f14-flow-error-log.csv`
- `evidence/artifacts/f14-structured-log-sample.jsonl`

## Verifikasi pendukung

- `promtool check rules`: 5 rules valid.
- Metrics Telegram: `alertmanager_notifications_failed_total{integration="telegram",reason=...} = 0`.
- File metrik uji B sudah dihapus; `data/metrics/` hanya berisi metrik job nyata.
- Flow inference/Alert A berakhir `Completed` dan `prefect_job_status{exported_job="ml-inference-daily"} = 1`.
