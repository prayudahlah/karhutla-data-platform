# Benchmark

## Metode

- API lokal `http://127.0.0.1:8010` (Postgres lokal, data Gold hasil build 2026-12-12)
- Data: 189.344 `cell_daily`, prediksi D-D+2 3.104 baris untuk 2026-12-11
- Warm-up 1 request, 5 sampel per endpoint
- Waktu diukur dengan `time.perf_counter()` di `scripts/benchmark.py`
- Tanggal: 2026-12-12

## Ambang SLA

| Endpoint | Ambang p95 | Hasil p95 | Status |
|---|---:|---:|---|
| `/health` | ≤ 500 ms | 89,44 ms | lulus |
| `/hotspots/summary` | ≤ 500 ms | 18,83 ms | lulus |
| `/predictions/daily` | ≤ 500 ms | 50,17 ms | lulus |
| `/cells/hotspots` | ≤ 500 ms | 59,01 ms | lulus |
| `batch.gold.publish --check` | ≤ 10.000 ms | 3.532,29 ms | lulus |

## Hasil

| Endpoint | Runs | p50 (ms) | p95 (ms) | Error |
|---|---:|---:|---:|---:|
| `/health` | 5 | 86,13 | 89,44 | 0 |
| `/hotspots/summary` | 5 | 18,69 | 18,83 | 0 |
| `/predictions/daily` | 5 | 24,91 | 50,17 | 0 |
| `/cells/hotspots` | 5 | 49,52 | 59,01 | 0 |
| `batch.gold.publish --check` | 1 | 3.532,28 | 3.532,29 | 0 |

CSV: `docs/benchmark-results.csv`
Grafik: `docs/screenshots/benchmark.png`

## Catatan

- Lima sampel cukup untuk regresi cepat, bukan simulasi beban produksi.
- Benchmark lama (snapshot 2026-09, fallback Parquet) mencatat `/health` p95
  5.595,92 ms; angka itu tidak sebanding karena jalur data dan limit berbeda.
- Ambang SLA di atas adalah target operasional minimum, bukan jaminan kapasitas.
