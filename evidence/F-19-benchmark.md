# F-19 — Profiling dan Trade-off

Tanggal verifikasi: 2026-12-19 (Paket E — commit pengukuran `cbe21a5`).
Dokumen ringkas: `docs/benchmark.md`; infra: `docs/benchmark-infra.json`;
raw: `evidence/artifacts/f19-profile-20261219.json` / `.csv`,
`f19-benchmark-before-20261216.csv`, `docs/benchmark-results.csv`,
grafik `docs/screenshots/benchmark.png`.

## 1. Metode

- Hardware: AMD Ryzen 7 7435HS, 16 thread, 15,82 GB RAM, Windows 11,
  Docker Server 29.2.1; Python 3.13.1.
- Serving API: `http://127.0.0.1:8010` (Postgres), **warm-up 2 request**,
  **30 sampel** per endpoint; input dibekukan sama untuk semua run:
  `date=2026-09-30`, `start=2026-09-01`, `end=2026-09-30`.
- Batch throughput: `python -m batch.gold.publish --check` (read-only parity
  check 329.078 baris Gold) diulang **5 kali**; throughput = `rows / durasi`.
- Stream freshness:
  1. Event latency nyata dari **5.158 event FIRMS** di
     `stream/data/spool/firms/**/*.jsonl.sent` (`latency_min = ingested_at - acq_ts_utc`;
     64 file; sumber MODIS_NRT 326, VIIRS_NOAA20_NRT 2.427, VIIRS_NOAA21_NRT 2.405).
  2. Poll recency Prometheus `time() - firms_last_poll_timestamp_seconds{job="firms-producer"}`
     selama 6 jam (step 60 dtk; 1.059 sampel).
- Resource/disk: snapshot `docker stats --no-stream` untuk 20 container
  Karhutla + `shutil.disk_usage` root workspace; lag/status Prometheus.
- *Sebelum*: CSV 16 Des 2026 `f19-benchmark-before-20261216.csv` (config lama
  tanpa resource limit/healthcheck/audit API/Paket C).
- *Sesudah*: pengukuran baru 19 Des 2026 (`docs/benchmark-results.csv` +
  `f19-profile-20261219.json`).

## 2. Serving — sebelum vs sesudah (input sama, 30 sampel)

| Endpoint | Sebelum p50 (ms) | Sebelum p95 (ms) | Sesudah p50 (ms) | Sesudah p95 (ms) | Δ p95 |
|---|---:|---:|---:|---:|---:|
| health | 88,19 | 110,16 | 190,65 | 329,19 | +219,03 ms |
| hotspots_summary | 19,87 | 23,51 | 18,09 | 22,51 | -1,00 ms |
| predictions_daily | 49,95 | 84,00 | 51,56 | 166,28 | +82,28 ms |
| cells_hotspots | 63,79 | 75,74 | 242,95 | 529,94 | +454,20 ms |
| batch_check (benchmark lama 1 sampel) | 6.211,91 | 6.211,92 | 11.840,59 | 11.840,61 | +5.628,68 ms |

Profil baru mengulang serving sekali lagi dan menunjukkan variasi antar-run
(health p95 ~320–531 ms; cells p95 ~384–530 ms; batch 5 sampel p50 **10.600 ms**,
p95 **12.238 ms**), sehingga angka dilaporkan sebagai observasi laptop, bukan SLA.
Raw serving run profil ada di `f19-profile-20261219.json` / `.csv`.

## 3. Batch throughput

| Operasi | Runs | p50 | p95 | Throughput |
|---|---:|---:|---:|---:|
| `batch.gold.publish --check` (329.078 baris) | 5 | 10,60 dtk | 12,24 dtk | **±31.045–40.032 baris/detik** (p50 bervariasi antar-run) |

## 4. Stream freshness & throughput

| Metrik | Nilai |
|---|---:|
| Event latency spool p50 | **12.672 dtk** (±3,52 jam) |
| Event latency spool p95 | **101.124 dtk** (±28,09 jam) |
| Event latency spool p99 | 104.850 dtk |
| Poll recency p50 (6 jam, Prometheus) | **340,93 dtk** |
| Poll recency p95 | **654,43 dtk** |
| Poll recency min/max | 2,62 / 742,93 dtk |
| Consumer lag / prefect min status | 0 / 1 |

Event latency adalah umur data saat masuk spool (termasuk deteksi lookback FIRMS
yang lebih lama); poll recency ~≤11 menit konsisten dengan interval poll 10 menit.
Tidak ada backlog consumer (`consumer_lag=0`).

## 5. Resource & disk

- 20 container aktif; RAM host 15,82 GB; disk root 1.024 GB total,
  **569 GB terpakai (55,6%)**, 455 GB bebas.
- Snapshot memori container: MLflow 550,3 MiB/1 GiB (53,7%), Redpanda
  244,7 MiB/1,5 GiB, Prefect Server 203 MiB/1 GiB, Prefect Services
  158 MiB/512 MiB, Postgres 153,3 MiB/1 GiB, Grafana 138,6 MiB/512 MiB,
  API 85,3 MiB/1 GiB; tidak ada container mendekati limit RAM. Detail CPU/IO
  seluruh container ada di `f19-profile-20261219.json`.

## 6. Configuration diff (sebelum → sesudah)

| Area | Sebelum (16 Des) | Sesudah (19 Des, `cbe21a5`) |
|---|---|---|
| Resource limit | Belum ada | `mem_limit`/`cpus` semua service (Paket C) |
| Healthcheck | Sebagian observability belum | Semua long-running/service/exemption terdokumentasi |
| Auth/audit API | Router data belum `require_user`, audit `run_id` kosong | `require_user` seluruh router data; audit `run_id` |
| Observability | Metrik/log dasar | Alert A/B/C tervalidasi + Alloy host log/redaksi |
| MLflow artifact | Client tulis ke path host | `--serve-artifacts --artifacts-destination /mlflow/artifacts` (Paket D) |

## 7. Analisis bottleneck & kesimpulan

1. **Serving** hotspots stabil (~22,5 ms p95), tetapi health, predictions, dan
   cells lebih lambat dibanding benchmark 16 Des dan bervariasi antar-run.
   Kandidat bottleneck: beban laptop/Docker Desktop saat stack 20 container
   berjalan, overhead middleware request-log/audit, query Postgres per request,
   serta batas resource container (1 CPU/API) — bukan bukti regresi fungsional.
   Perlu pengukuran terkontrol di VM terisolasi/connection pool untuk SLA.
2. **Batch check** ~10,6 dtk p50 (5 sampel) vs 6,2 dtk (1 sampel lama),
   konsisten dengan ukuran data dan stack yang lebih lengkap; throughput
   ~31–40 ribu baris/detik p50.
3. **Stream**: poll recency p95 ~654 dtk (< 11 menit) sesuai jadwal polling
   10 menit; consumer lag 0; event latency p95 tinggi berasal dari lookback
   deteksi FIRMS, bukan kegagalan consumer.
4. **Resource**: tidak ada container mendekati limit RAM; bottleneck utama ada
   di kapasitas host/disk laptop (55,6% disk terpakai) dan I/O Docker Desktop.
5. **Kesimpulan**: metode konsisten (warm-up, input sama, sample size, hardware),
   ada hasil sebelum/sesudah, CSV raw, grafik, configuration diff, analisis
   bottleneck dan kesimpulan; angka bukan SLA.

## 8. Reproduksi

```powershell
python scripts/benchmark.py --runs 30 --warmup 2 --date 2026-09-30 --start 2026-09-01 --end 2026-09-30
python scripts/benchmark_profile.py --date 2026-09-30 --start 2026-09-01 --end 2026-09-30 --runs 30 --warmup 2 --batch-runs 5 --stream-hours 6
```

## Pembaruan 20 Des 2026 - pemisahan liveness/readiness dan optimasi `/health`

Tabel historis 19 Des di atas mengukur `/health` lama sebagai satu endpoint
berat (multi `count(*)` terpisah, tanpa cache). Sejak 20 Des kontrak endpoint
kesehatan dipisah:

- `/livez`: liveness murni tanpa DB/Gold (healthcheck container memakai ini).
- `/readyz`: readiness dependensi; cek tabel Gold dapat diakses tanpa `count(*)`.
- `/health`: deep diagnostics/freshness; query row count digabung dan respons
  di-cache TTL 10 detik. Jangan memakai `/health` sebagai liveness probe.
- `/meta/latest`: tanggal terbaru ringan untuk inisialisasi `/peta` React.

Pengukuran live 20 Des 2026 (httpx lokal, warm-up 2, 20 sampel untuk endpoint
kesehatan dan 15 sampel endpoint data; detail + cold-start di
`evidence/artifacts/f19-health-readiness-20261220.json`):

| Endpoint | p50 (ms) | p95 (ms) | Catatan |
|---|---:|---:|---|
| `livez` | 7,53 | 9,38 | liveness murni |
| `readyz` | 16,18 | 20,31 | readiness dependensi |
| `health` (cached) | 8,48 | 11,92 | cache TTL 10 dtk |
| `health` (cold setelah restart API) | ~3.615 | — | inisialisasi koneksi DuckDB-Postgres + query pertama; bukan liveness |
| `meta/latest` | 19,82 | 38,75 | ringan untuk peta |
| `hotspots_summary` | 34,37 | 44,09 | stabil |
| `predictions_daily` | 66,74 | 74,81 | query + agregat tier |
| `cells_hotspots` | 233,40 | 383,20 | agregasi `group by cell_id`; kandidat optimasi lanjutan |
| `weather_summary` | 25,93 | 33,82 | agregat SQL |
| `air_quality_summary` | 19,17 | 25,87 | agregat SQL |

`scripts/benchmark.py` dan `scripts/benchmark_profile.py` kini mengukur
`livez`, `readyz`, dan `health` sebagai baris terpisah. Angka tetap merupakan
observasi laptop lokal, bukan SLA.
