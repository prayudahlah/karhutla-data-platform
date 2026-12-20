# Benchmark

Diperbarui: 2026-12-19 (Paket E ? F-19). Bukti lengkap: `evidence/F-19-benchmark.md`,
`evidence/artifacts/f19-profile-20261219.json`, `f19-profile-20261219.csv`.

## Metode

- Hardware: AMD Ryzen 7 7435HS, 16 core/thread, 15,82 GB RAM, Windows 11, Docker Server 29.2.1.
- Commit pengukuran: `cbe21a5` (sebelum commit Paket E).
- Serving API: `http://127.0.0.1:8010`, warm-up **2 request**, **30 sampel** per endpoint
  (`health`, `hotspots_summary`, `predictions_daily`, `cells_hotspots`) dengan `time.perf_counter()`.
- Input dibekukan sama: `date=2026-09-30`, `start=2026-09-01`, `end=2026-09-30`.
- Batch throughput: `python -m batch.gold.publish --check` diulang **5 kali** (read-only,
  329.078 baris Gold); throughput dihitung `rows_checked / durasi`.
- Stream freshness:
  1. Event latency nyata dari 5.158 event FIRMS di `stream/data/spool/firms`
     (`latency_min = ingested_at - acq_ts_utc`, 64 file `.jsonl.sent`).
  2. Poll recency Prometheus `time() - firms_last_poll_timestamp_seconds{job="firms-producer"}`
     selama 6 jam (1.059 sampel step 60 detik).
- Resource: snapshot `docker stats --no-stream` untuk 20 container Karhutla + `shutil.disk_usage`
  root workspace; lag/status dari Prometheus.
- Hasil *sebelum*: `evidence/artifacts/f19-benchmark-before-20261216.csv` (16 Des 2026,
  config lama tanpa resource limit/healthcheck/audit API/Paket C).

## Hasil serving ? sebelum vs sesudah (input sama, 30 sampel)

| Endpoint | Sebelum p50 (ms) | Sebelum p95 (ms) | Sesudah p50 (ms) | Sesudah p95 (ms) | Perubahan p95 |
|---|---:|---:|---:|---:|---:|
| health | 88.19 | 110.16 | 190.65 | 329.19 | +219.03 ms |
| hotspots_summary | 19.87 | 23.51 | 18.09 | 22.51 | -1.00 ms |
| predictions_daily | 49.95 | 84.00 | 51.56 | 166.28 | +82.28 ms |
| cells_hotspots | 63.79 | 75.74 | 242.95 | 529.94 | +454.20 ms |

Batch check (1 sampel di benchmark lama, 5 sampel di profil baru):

| Operasi | Sebelum | Sesudah (profil 5 sampel) |
|---|---:|---:|
| `batch.gold.publish --check` p50 | 6.211,91 ms | 10599.99 ms |
| p95 | 6.211,92 ms (1 sampel) | 12237.60 ms |
| Throughput | ? | **31,045 baris/detik** (329.078 baris) |

## Stream freshness & throughput stream

| Metrik | Nilai |
|---|---:|
| Sampel event latency spool (FIRMS asli) | 5.158 event (64 file) |
| Event latency p50 | **12.672 detik** (?3,52 jam) |
| Event latency p95 | **101.124 detik** (?28,09 jam) |
| Event latency p99 | 104.850 detik |
| Sumber event | MODIS_NRT 326; VIIRS_NOAA20_NRT 2.427; VIIRS_NOAA21_NRT 2.405 |
| Poll recency p50 (Prometheus 6 jam) | **340,93 detik** |
| Poll recency p95 | **654,43 detik** |
| Poll recency min/max | 2,62 / 742,93 detik (1.059 sampel) |
| Consumer lag / prefect min status | 0 / 1 |

Catatan: event latency adalah umur data saat masuk spool (termasuk deteksi lookback FIRMS
yang lebih lama), sedangkan poll recency mengukur jarak sejak polling API sukses terakhir;
keduanya dilaporkan terpisah agar tidak disalahartikan sebagai SLA.

## Resource & disk (snapshot)

- 20 container Karhutla aktif; total RAM host 15,82 GB; disk root 1.024 GB total,
  **569 GB terpakai (55,6%)**, 455 GB bebas.
- Pemakaian memori container terbesar pada snapshot: MLflow 550,3 MiB / 1 GiB (53,7%),
  Redpanda 244,7 MiB / 1,5 GiB, Prefect Server 203 MiB / 1 GiB, Prefect Services 158 MiB / 512 MiB,
  Postgres 153,3 MiB / 1 GiB, Grafana 138,6 MiB / 512 MiB; API 85,3 MiB / 1 GiB; tidak ada
  container mendekati limit RAM. Detail CPU/IO per container ada di JSON profil.
- Disk root tetap didominasi data Docker/volume/backup laptop; ruang bebas masih ~44%.

## Configuration diff (sebelum ? sesudah)

| Area | Sebelum (16 Des 2026) | Sesudah (19 Des 2026, `cbe21a5`) |
|---|---|---|
| Resource limit | Belum dipasang | `mem_limit`/`cpus` seluruh service (Paket C) |
| Healthcheck | Sebagian service observability belum | Seluruh long-running service/healthcheck atau exemption terdokumentasi |
| Auth & audit API | Router data belum `require_user`, audit `run_id` kosong | `require_user` seluruh router data, audit `run_id` terisi (Paket C) |
| Observability | Metrik/log dasar | Alert A/B/C tervalidasi, Alloy host log + redaksi |
| MLflow artifact | Artifact client ke path host | `--serve-artifacts --artifacts-destination /mlflow/artifacts` (Paket D) |
| Stream/backup | Bukti F-04/F-05/F-17 awal | Bukti restart/lag/late/DLQ + backup/restore F-17 19 Des |

## Analisis bottleneck & kesimpulan

1. **Serving p95 bervariasi dan cenderung lebih lambat dari benchmark 16 Des** (health
   ~110 ? ~329 ms; predictions ~84 ? ~166 ms; cells ~76 ? ~530 ms), sedangkan hotspots
   relatif stabil (~23 ? ~22,5 ms). Varians antar-run ulang juga terlihat (health p95
   ~320?531 ms), menunjukkan pengukuran dipengaruhi beban laptop/Docker Desktop dan
   overhead stack yang lebih lengkap (20 container, middleware request log/audit,
   query Postgres untuk endpoint health/cells/predictions). Ini bukan SLA; untuk
   produksi perlu isolasi host, connection pool, dan pengukuran terkontrol.
2. **Batch check** naik dari ~6,2 dtk menjadi ~10,6 dtk p50 (5 sampel; 329.078 baris,
   ~31 ribu baris/detik pada p50), konsisten dengan bertambahnya data/objek snapshot
   dan stack yang berjalan bersamaan; operasi ini read-only parity check Iceberg vs Parquet.
3. **Stream:** poll recency p95 ~654 dtk (< 11 menit) selaras dengan interval polling
   10 menit; consumer lag 0; event latency p95 tinggi karena data lookback FIRMS,
   bukan kegagalan consumer. Bottleneck utama stream adalah interval polling dan
   keterlambatan sumber, bukan throughput broker lokal.
4. **Resource:** tidak ada container yang mendekati limit RAM pada snapshot; bottleneck
   nyata ada di kapasitas host/disk laptop (55,6% terpakai) dan Docker Desktop I/O.
5. **Kesimpulan:** metode konsisten (warm-up, input sama, sample size, hardware dicatat),
   hasil sebelum/sesudah dan bottleneck dianalisis; angka bukan SLA dan perlu diukur
   ulang di VM produksi.

CSV: `docs/benchmark-results.csv` (+ raw profil `evidence/artifacts/f19-profile-20261219.csv`);
grafik: `docs/screenshots/benchmark.png`; detail hardware/container: `docs/benchmark-infra.json`.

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
