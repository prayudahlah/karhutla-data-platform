# Benchmark

## Metode

- API lokal `http://127.0.0.1:8010` (Postgres, Gold snapshot 2026-11-29)
- Warm-up 2 request, **30 sampel** per endpoint (batch_check 1 sampel)
- Diukur dengan `time.perf_counter()` di `scripts/benchmark.py`
- Tanggal: 2026-12-16

## Hasil

| Endpoint | Runs | p50 (ms) | p95 (ms) | Min (ms) | Max (ms) | Error |
|---|---:|---:|---:|---:|---:|---:|
| health | 30 | 88.19 | 110.16 | 73.04 | 126.33 | 0 |
| hotspots_summary | 30 | 19.87 | 23.51 | 17.22 | 24.95 | 0 |
| predictions_daily | 30 | 49.95 | 84.0 | 42.79 | 90.37 | 0 |
| cells_hotspots | 30 | 63.79 | 75.74 | 56.4 | 83.31 | 0 |
| batch_check | 1 | 6211.91 | 6211.92 | 0.0 | 0.0 | 0 |

CSV: `docs/benchmark-results.csv`
Grafik: `docs/screenshots/benchmark.png`

Catatan: 30 sampel untuk endpoint API; `batch_check` adalah satu eksekusi penuh `publish --check`. Benchmark ini belum mengukur freshness stream p50/p95 dan pemakaian resource node secara terpisah.
