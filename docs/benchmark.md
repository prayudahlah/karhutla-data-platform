# Benchmark

## Metode

- API lokal `http://127.0.0.1:8010`
- Warm-up 1 request, 5 sampel per endpoint
- `pytest -q` tidak termasuk benchmark
- Waktu diukur dengan `time.perf_counter()` di `scripts/benchmark.py`
- Hardware: laptop pengembangan, Docker Desktop, data Gold September 2026

## Hasil

| Endpoint | Runs | p50 (ms) | p95 (ms) | Error |
|---|---:|---:|---:|---:|
| `/health` | 5 | 4.490,37 | 5.595,92 | 0 |
| `/hotspots/summary` | 5 | 1.380,09 | 1.549,01 | 0 |
| `/predictions/daily` | 5 | 498,68 | 535,64 | 0 |
| `/cells/hotspots` | 5 | 911,33 | 931,53 | 0 |
| `batch.gold.publish --check` | 1 | 11.661,69 | 11.661,71 | 0 |

CSV: `docs/benchmark-results.csv`
Grafik: `docs/screenshots/benchmark.png`

## Catatan

- API demo memakai fallback Parquet (`DATABASE_DSN` kosong) karena extension Postgres DuckDB tidak bisa diunduh saat benchmark. Jalur produksi tetap Postgres.
- `/health` membaca tiga tabel Parquet, sehingga lebih lambat dari endpoint prediksi.
- Benchmark ini cukup untuk membandingkan titik awal, bukan SLA produksi.
