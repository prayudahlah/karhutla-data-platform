# Arsitektur

Status final 19 Des 2026: **Bronze, Silver, Gold, serving read-only, pipeline ML temporal,
observability, alert, security, dan recovery berjalan dan terverifikasi**
(F-06 sebagian/blocker eksternal: scar MCD64A1 Oktober?November belum tersedia). Dashboard analitik memakai dashboard React yang membaca API serving.
Model same-day dan D-D+2 sudah dilatih dan dipakai `/predictions/daily`.

## Tiga VM

| VM | Peran | Isi |
|---|---|---|
| `stream` | Near-stream ingestion | Redpanda, producer FIRMS |
| `batch` | Batch, lakehouse | Garage, consumer, Prefect worker, DuckDB + dbt |
| `core` | Serving, portal, observability | Postgres, Prefect server, FastAPI, portal, Prometheus, Alertmanager, Grafana, Loki, Alloy, Caddy, Authelia |

Penyimpanan objek memakai **Garage** (S3-compatible), bucket `lakehouse`, bukan
MinIO. Format analitik **Parquet zstd**, transformasi **dbt + DuckDB**, dan Gold
dipublish ke **Iceberg v2** (ADR-002).

## Diagram

Diagram topologi deployment lengkap (node, service, port, volume, healthcheck,
edge SSO, dan pemisahan job/storage) ada di [`docs/topology.md`](topology.md).
Ringkasan alur data:

```mermaid
flowchart LR
  subgraph S["Sumber"]
    F["FIRMS"]
    O["Open-Meteo"]
    M["MCD64A1"]
  end

  subgraph ST["stream / host worker"]
    P["Producer"]
    R["Redpanda"]
    PF["Prefect worker (host / container)"]
  end

  subgraph B["batch / storage"]
    C["Consumer"]
    G["Garage lakehouse"]
    D["dbt + DuckDB"]
    GD["Gold Parquet"]
    ICE["Iceberg v2 (canonical)"]
  end

  subgraph CO["core"]
    PG["Postgres (mart Gold)"]
    PS["Prefect server + services"]
    API["FastAPI read-only"]
    EDGE["Caddy + Authelia (SSO)"]
    OBS["Prometheus + Alertmanager + Grafana + Loki + Alloy"]
  end

  F --> P --> R --> C --> G
  O --> PF --> G
  M --> PF --> G
  G --> D --> GD
  GD -->|publish| ICE
  ICE -->|sync_marts| PG
  PF --> MLF["MLflow"]
  PG --> API
  EDGE --> API
  API --> OBS
  C --> OBS
  PF --> OBS
```

## Aliran data

1. Producer menarik FIRMS, menulis event ke Redpanda; consumer menulis Bronze
   JSONL ke Garage.
2. Prefect worker menarik Open-Meteo (harian) dan MCD64A1 (bulanan) ke Bronze.
3. Normalizer Python menulis Silver `_normalized`; dbt/DuckDB melakukan dedup,
   uji kualitas, dan menulis Silver final Parquet.
4. dbt membangun Gold Parquet dari Silver (`tag:gold`). Parquet = staging.
5. `task gold-publish` menulis **Iceberg v2 canonical** + parity +
   `current.json` (snapshot aktif).
6. `sync_marts` membaca snapshot Iceberg aktif → Postgres → FastAPI → dashboard React.
7. ML membaca `cell_daily` (model D-D+2) dan Parquet `hotspot_cell_day` (baseline same-day; residual transisi) lalu menulis `risk_prediction_daily`; inference batch Prefect 04:00 WIB.

## Layer data

| Layer | Isi | Status |
|---|---|---|
| Bronze | JSON/JSONL/HDF + manifest + checksum, prefix `bronze/` | jalan |
| Silver | 6 tabel Parquet, dedup, DQ, karantina, prefix `silver/` | jalan |
| Gold | 3 mart dbt + 1 tabel prediksi, prefix `gold/` | jalan |
| Serving | 4 mart Postgres + FastAPI 17 endpoint serving (14 data + `/health` + `/livez` + `/readyz`) + OpenAPI | jalan (API + dashboard React/portal) |

### Gold

| Tabel | Grain |
|---|---|
| `cell_daily` | `cell_id` × `date` (grid 0,25°) |
| `province_daily` | `province` × `date` |
| `burn_scar_monthly` | `burn_month` × `province` |
| `risk_prediction_daily` | `date` x `target_date` x `cell_id` |

Jumlah baris, rekonsiliasi hotspot/scar, dan label ada di
`evidence/numbers.json`; ringkasan tabel ada di `README.md`. Skrip
`scripts/check_docs_numbers.py` memastikan keduanya tidak menyimpang; semua
rekonsiliasi diuji otomatis di `dbt/tests/`.

Katalog dan lineage dihasilkan dari kontrak Gold: `catalog.json` memuat 4 tabel
(4 `implemented`) dengan owner,
klasifikasi, retensi, dan schema; `lineage.json` memuat 13 node, 13 edge, dan event run (`events`, `event_count`)
Bronze → Silver → Gold.

Perintah: `task gold-build` (bangun + katalog), `task gold-test` (uji),
`task gold-catalog` (katalog saja), `task gold-check` (lint + unit test + build).

### Serving

FastAPI read-only membaca Parquet Gold lewat DuckDB, jadi API bisa jalan tanpa
Postgres. `serving.sync_marts` menyalin 4 mart ke Postgres
(`gold_cell_daily`, `gold_province_daily`, `gold_burn_scar_monthly`, dan
`gold_risk_prediction_daily`) untuk dashboard React.

| Perintah | Fungsi |
|---|---|
| `task serving-dev` | API lokal di `http://127.0.0.1:8000` |
| `task serving-sync` | salin mart ke Postgres |
| `task up-core` | Prefect + Postgres + API |

Penamaan langkah: `batch.gold.publish` berarti Parquet → Iceberg (dengan
parity), sedangkan `serving.sync_marts` berarti Iceberg → Postgres. Keduanya
langkah berbeda dan tidak saling menggantikan. Skema `gold_*` memakai
create/replace (ADR-009).

Endpoint read-only: health, daftar provinsi, hotspot harian/ringkasan, FRP, scar
bulanan/kumulatif, cuaca, kualitas udara, peta sel 0,25°, prediksi, dan
liveness.
`/predictions/daily` mengembalikan 200 dengan `rows` kosong bila tabel prediksi
belum terisi; 503 hanya saat pembacaan data gagal. Detail dan panel dashboard
ada di `docs/serving.md`.

## Observability dan keamanan

- API menyediakan `/metrics` (counter request + histogram latency).
- Prometheus scrape API, producer, dan consumer; Grafana memakai datasource Prometheus.
- Loki menyimpan log container; Alloy membaca Docker API lewat `docker-socket-proxy` (read-only) dan mengirim ke Loki. Datasource Grafana `loki` dan dashboard **Karhutla Logs** menyediakan pencarian log.
- Retensi Loki 7 hari; token/Authorization/password diredaksi di pipeline Alloy.
- Tiga alert Prometheus: producer mati, lag/freshness tinggi, error rate API.
- Alertmanager aktif; Telegram aktif memakai `scripts/render_alertmanager.py`.
- Authelia/Caddy menjadi gerbang SSO; API juga memeriksa `Remote-User`/`Remote-Groups` saat `AUTH_REQUIRED=true`.
- Akses `/admin`, `/ops`, dan `/predictions` dicatat ke `data/audit/access.jsonl`; seluruh router data JSON mewajibkan `require_user` saat `AUTH_REQUIRED=true`.

## Keputusan yang masih terbuka

- Table format Gold: Iceberg canonical; Parquet staging; Postgres cache
  (ADR-002), snapshot 30 hari, katalog SQLite.
- Serving: FastAPI membaca Postgres dari Iceberg; dashboard HTML sudah ada;
- Dashboard: dashboard React sudah ada.
- ML: training, Feast, MLflow, inference same-day, dan model D-D+2 (`cell-risk-3d`) sudah berjalan; panel memakai horizon 2.
- Batas resource per service: `mem_limit`/`cpus` sudah dipasang di Compose dan healthcheck seluruh long-running service diverifikasi (lihat `docs/runbooks/deploy.md`, `evidence/F-01-deployment.md`).
