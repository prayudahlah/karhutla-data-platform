# Karhutla Data Platform

Platform data untuk memantau dan memprediksi risiko hotspot karhutla dari FIRMS, Open-Meteo, dan MCD64A1.

Status per 20 Desember 2026: Bronze, Silver, Gold, near-stream ingestion,
serving read-only, ML/MLflow, observability, alert, security, recovery, dan mode
distributed tiga node via Tailscale sudah berjalan dan terverifikasi. Snapshot
data aktif: **2026-11-29**. Dari 20 requirement, F-01–F-05 dan F-07–F-20
selesai; **F-06 sebagian** karena granule MCD64A1 Oktober–November belum
tersedia sehingga retrain ditahan.

- Laporan akhir: [`docs/final-report.md`](docs/final-report.md)
- Slide demo: [`docs/slides-karhutla.pptx`](docs/slides-karhutla.pptx)
- Demo script & video: [`docs/demo.md`](docs/demo.md), `docs/demo-karhutla-20261219.mp4`
- Pemetaan spesifikasi ke bukti: [`docs/pemetaan-spesifikasi.md`](docs/pemetaan-spesifikasi.md)
- Index bukti F-01–F-20: [`evidence/README.md`](evidence/README.md)

## Arsitektur

Ada dua mode deployment dengan komponen yang sama:

| Mode | Node | Isi utama |
|---|---|---|
| Lokal (satu host) | `stream`, `batch`, `core` | Compose pada `compose/base.yml` + profile per node; cocok untuk pengembangan dan demo |
| Distributed (Tailscale) | `stream` | Redpanda, Redpanda Console, producer FIRMS |
| Distributed (Tailscale) | `batch` | Garage, Postgres, consumer, Prefect Server/Services, MLflow, metadata exporter, host worker |
| Distributed (Tailscale) | `interface` | API/UI, Prometheus, Alertmanager, Grafana, Loki, Alloy, metadata sync |

Mode local memakai `compose/vps-*.yml` dan `compose/local.override.yml`. Mode
distributed memakai satu file `compose/distributed.yml` dengan env
`.env.stream`, `.env.batch`, dan `.env.interface` (gitignored, tidak pernah
di-commit). Detail arsitektur, topologi, dan keputusan desain ada di
[`docs/architecture.md`](docs/architecture.md),
[`docs/topology.md`](docs/topology.md), dan [`docs/adr/`](docs/adr/).

## Sumber data

- **FIRMS** hotspot, near-stream ke Redpanda.
- **Open-Meteo** historis dan forecast, batch.
- **MCD64A1** burned area, batch bulanan; granule Oktober–November 2026 belum dirilis.

Detail lisensi, atribusi, volume, dan lokasi layer ada di
[`docs/data-sources.md`](docs/data-sources.md).

## Quick start

Prasyarat: Python 3.12+, Docker + Compose v2, dan
[Task](https://taskfile.dev) (`winget install Task.Task` di Windows).

```bash
cp .env.example .env
cp stream/.env.example stream/.env
python -m venv .venv
pip install -e ".[dev,ml]"
task --list
task dev
```

`.env` dan `stream/.env` berisi kredensial lokal, jadi pastikan gitignored dan
jangan dibagikan. Untuk menjalankan mode distributed, letakkan file
`.env.<node>` di root repo lalu jalankan profile masing-masing node:

```bash
docker compose --env-file .env.stream -f compose/distributed.yml --profile stream up -d --build
docker compose --env-file .env.batch -f compose/distributed.yml --profile batch up -d --build
docker compose --env-file .env.interface -f compose/distributed.yml --profile interface up -d --build
```

Urutan nyala, verifikasi Tailscale, dan catatan host worker ada di
[`docs/runbooks/distributed-tailscale.md`](docs/runbooks/distributed-tailscale.md).
Runbook lokal ada di [`docs/runbooks/deploy.md`](docs/runbooks/deploy.md).

## Pipeline data

Alur utama: sumber → **Bronze** (Garage) → **Silver** (DuckDB/Parquet tervalidasi)
→ **Gold** (dbt + Iceberg v2) → serving. Gold dibangun dari Silver tanpa
menyentuh Bronze.

Contoh ingestion Open-Meteo:

```bash
python -m flows.openmeteo_ingestion --limit 2
python -m flows.openmeteo_ingestion
python -m flows.openmeteo_ingestion --verify-only <run_id>
```

Detail Garage Bronze ada di [`docs/runbooks/garage-bronze.md`](docs/runbooks/garage-bronze.md);
kontrak data ada di [`docs/data-contracts/README.md`](docs/data-contracts/README.md).

### Gold

```bash
task dbt-build        # bangun Silver/Gold lokal
task gold-build       # bersihkan tabel Gold dbt, build tag:gold, lalu katalog
task gold-test        # uji model Gold saja
task gold-catalog     # catalog.json + lineage.json
task gold-publish     # publish Iceberg canonical + parity + pointer
task gold-refresh     # gold-build lalu gold-publish
task gold-maintenance # expire snapshot + backup katalog + verify
```

| Tabel | Grain | Baris |
|---|---|---:|
| `cell_daily` | `cell_id` × `date` (grid 0,25°) | 317.160 |
| `province_daily` | `province` × `date` | 3.420 |
| `burn_scar_monthly` | `burn_month` × `province` | 68 |
| `risk_prediction_daily` | `cell_id` × `date` × `horizon` | 8.430 |

Uji rekonsiliasi lulus untuk 1.064.494 hotspot unik, 36.924 piksel scar
(7.923,89 km²), dan 6.493 label positif September. Angka kanonik tersimpan di
[`evidence/numbers.json`](evidence/numbers.json). Iceberg v2 adalah jalur resmi
Gold: Parquet hanya staging dbt, Postgres adalah serving cache, dan Gold
canonical berada di Iceberg. Detail di [`docs/roadmap-gold.md`](docs/roadmap-gold.md)
dan [`docs/adr/ADR-002-storage.md`](docs/adr/ADR-002-storage.md).

## Machine learning

Dataset ML berasal dari Gold `hotspot_cell_day` (satu baris per sel 0,25° per
hari). Label biner bernilai 1 bila ada hotspot `kuat`/`sedang` di sel-hari
tersebut. Hanya baris dengan jendela label lengkap (−7 sampai +7 hari scar)
yang dipakai; dengan scar Agustus–September 2026, rentang lengkapnya 1–23
September (23 tanggal).

```bash
task ml-audit
task ml-dataset
task ml-train -- --model lr --features t3
task ml-features
task feast-apply
task feast-materialize
task ml-pipeline
python -m flows.ml_inference --date 2026-11-30
```

Model yang dipakai: `lgbm-temporal-29` (same-day) dan `cell-risk-3d` (D-D+2).
Inferensi harian menulis `risk_prediction_daily` ke Iceberg dengan parity check,
lalu sync ke Postgres bila `DATABASE_DSN` diisi; deployment Prefect
`ml-inference-daily` berjalan 04:00 WIB. Detail kontrak label, pipeline
temporal, dan eksperimen ada di [`docs/ml-label-contract.md`](docs/ml-label-contract.md),
[`docs/ml-temporal-pipeline.md`](docs/ml-temporal-pipeline.md), dan
[`docs/ml-experiment-log.md`](docs/ml-experiment-log.md).

## Serving dan dashboard

API read-only membaca Postgres yang disalin dari Iceberg; tanpa `DATABASE_DSN`,
API memakai Parquet Gold untuk lokal/tes. Tersedia 17 endpoint serving (14 data
+ `/health`, `/livez`, `/readyz`) dan dashboard React di `/dashboard`.

```bash
task serving-dev   # http://127.0.0.1:8000/docs
task serving-sync  # salin 4 mart dari Iceberg ke Postgres (butuh DATABASE_DSN)
task up-core       # Prefect + Postgres + API
```

`/health` memuat snapshot Iceberg, status `stale`, dan blok `predictions`;
`/predictions/daily` mengembalikan `rows` kosong bila tabel belum terisi.
Kontrak endpoint dan contoh respons ada di [`docs/serving.md`](docs/serving.md)
serta [`docs/serving-examples.md`](docs/serving-examples.md). Detail UI ada di
[`docs/ui.md`](docs/ui.md).

## Observability, security, dan recovery

```bash
task up-obs                       # Prometheus, Alertmanager, Grafana, Loki, Alloy
task backup                       # backup Postgres + Iceberg + Garage + MLflow
task restore -- --postgres ... --iceberg ...
task benchmark                    # benchmark API + Gold check
```

- Prometheus `http://127.0.0.1:9090`, Alertmanager `http://127.0.0.1:9093`
- Grafana lokal lewat SSO `https://grafana.127.0.0.1.nip.io:18443`
- MLflow `http://127.0.0.1:15000`
- Audit log akses: `data/audit/access.jsonl`

`AUTH_REQUIRED` default `true` di kode, Compose VPS, dan
`compose/local.override.yml`. Bypass lokal hanya untuk demo yang disadari:
set `AUTH_REQUIRED=false` di `.env` lalu recreate API. Portal lokal:
`https://app.127.0.0.1.nip.io:18443` (Authelia:
`https://auth.127.0.0.1.nip.io:18443`). Untuk produksi, API hanya di belakang
Caddy dengan `AUTH_REQUIRED=true`.

Detail: [`docs/security.md`](docs/security.md),
[`docs/access-matrix.md`](docs/access-matrix.md),
[`docs/runbooks/logs.md`](docs/runbooks/logs.md), dan
[`docs/runbooks/recovery.md`](docs/runbooks/recovery.md).

## Testing dan kualitas

```bash
task lint
task test
task coverage
task docs-check
task check
```

Suite berisi 590 unit test di 66 berkas dengan coverage 76,19%; integration test
lulus 4/4 berkas. CI menjalankan Ruff, pengecekan angka dokumen, pytest + coverage,
dbt build, dan pemindaian secret. Detail ada di [`docs/TESTING.md`](docs/TESTING.md)
dan [`docs/benchmark.md`](docs/benchmark.md).

## Struktur repositori

- `src/` — kode aplikasi, API serving, producer, dan portal
- `flows/` — flow ingestion, transformasi, ML, dan inferensi
- `dbt/` — model dan tes Silver/Gold
- `compose/` — Compose lokal, VPS, dan distributed
- `infra/` — konfigurasi Prometheus, Grafana, Loki, Alloy, Authelia, Garage
- `metadata/` — kontrak dataset dan tabel
- `lineage/` — event lineage
- `scripts/` — verifikasi, backup, benchmark, dan utilitas
- `tests/` — unit dan integration test
- `docs/` — arsitektur, ADR, runbook, laporan akhir, demo, testing
- `evidence/` — index bukti F-01–F-20 dan artefak

## Dokumentasi lain

- Panduan UAS dan status requirement: [`docs/panduan-uas.md`](docs/panduan-uas.md)
- Kontribusi tim: [`docs/contributions.md`](docs/contributions.md)
- Roadmap Silver/Gold: [`docs/roadmap-silver.md`](docs/roadmap-silver.md), [`docs/roadmap-gold.md`](docs/roadmap-gold.md)
- Kebijakan stream/transformasi: [`docs/streaming-policy.md`](docs/streaming-policy.md), [`docs/transform-policy.md`](docs/transform-policy.md)
- Data dictionary: [`docs/data-dictionary.md`](docs/data-dictionary.md)
- Risk register dan threat checklist: [`docs/risk-register.md`](docs/risk-register.md), [`docs/threat-checklist.md`](docs/threat-checklist.md)

## Lisensi

Kode berlisensi MIT. Data pihak ketiga mengikuti lisensi masing-masing sumber.
Aturan kontribusi ada di [`CONTRIBUTING.md`](CONTRIBUTING.md).
