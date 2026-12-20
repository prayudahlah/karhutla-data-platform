# Topologi Deployment dan Isolasi Service

Dokumen ini adalah bukti F-01 untuk definisi service, network, volume,
dependency, port, healthcheck, dan pemisahan proses job dari storage.

## Prinsip isolasi

- Semua container aplikasi berada di bridge network Compose `karhutla`.
- Hanya Caddy yang menjadi edge HTTP/HTTPS. Pada profil `local.override.yml`
  seluruh port host—termasuk Caddy (`127.0.0.1:18088`/`18443`), API
  (`127.0.0.1:8010`), Postgres (`127.0.0.1:15432`), dan MLflow
  (`127.0.0.1:15000`)—di-bind ke loopback.
- Proses job/worker **terpisah dari storage**:
  - consumer (`karhutla-firms-consumer`) menulis Bronze ke Garage;
  - host Prefect worker Windows (`scripts/run_worker.ps1`, Task Scheduler)
    menjalankan flow batch/ML dan berkomunikasi ke Garage/Postgres/Prefect;
  - container `prefect-worker` hanya aktif di profil `container-worker`
    (VPS/Linux) karena katalog Iceberg SQLite lokal menyimpan path drive Windows.
- `redpanda-init` adalah job one-shot yang berakhir `Exited (0)`; ia bukan
  long-running service.
- Garage menyimpan objek `bronze/`, `silver/`, `gold/`; Postgres menyimpan
  salinan mart serving; Prefect SQLite/volume menyimpan state orkestrasi;
  MLflow volume menyimpan backend store dan artefak model.

## Diagram topologi lokal (single host, profile `full` + `sso`)

```mermaid
flowchart TB
  subgraph HOST["Host Windows / Docker Desktop (loopback 127.0.0.1)"]
    subgraph EDGE["Edge / SSO"]
      CADDY["Caddy :18088/:18443 (loopback)"]
      AUTH["Authelia :9091 (internal)"]
    end

    subgraph CORE["Core services"]
      API["FastAPI read-only :8010 (loopback)"]
      PG[("Postgres :15432 (volume postgres-data)")]
      PS["Prefect Server :4200 (volume prefect-data)"]
      PSVC["Prefect Services (proses scheduler)"]
      MLF["MLflow :15000 (volume mlflow-data)"]
    end

    subgraph STREAM["Stream"]
      RP["Redpanda :19092/:9644 (volume redpanda-data)"]
      RPI["redpanda-init (one-shot)"]
      CONS["FIRMS Consumer :9102"]
      PROD["FIRMS Producer :9101"]
      CONSOLE["Redpanda Console :18080"]
    end

    subgraph BATCH["Batch / storage"]
      GAR[("Garage :3900-3903 (volume garage-data/meta)")]
      GWEB["Garage WebUI :3909"]
      HOSTW["Host Prefect Worker (Task Scheduler Windows)"]
      DB["dbt + DuckDB (host worker)"]
    end

    subgraph OBS["Observability"]
      PROM["Prometheus :9090"]
      AM["Alertmanager :9093"]
      GRAF["Grafana (via Caddy)"]
      LOKI["Loki :3100 (volume loki-data)"]
      ALLOY["Alloy :12345"]
      PROXY["docker-socket-proxy (read-only)"]
      NE["node-exporter :9100"]
    end
  end

  CADDY -->|forward_auth| AUTH
  CADDY --> API
  CADDY --> GRAF
  CADDY --> PS
  API -->|baca| PG
  PS --> PSVC
  PROD --> RP
  RPI --> RP
  RP --> CONS
  CONS --> GAR
  HOSTW --> GAR
  HOSTW --> PG
  HOSTW --> MLF
  HOSTW --> DB
  DB --> GAR
  PROM -. scrape .-> API
  PROM -. scrape .-> PROD
  PROM -. scrape .-> CONS
  PROM -. scrape .-> NE
  PROM --> AM
  PROM --> GRAF
  ALLOY --> LOKI
  LOKI --> GRAF
  PROXY --> ALLOY
  RP --> CONSOLE
  GAR --> GWEB
```

Catatan diagram: panah menunjukkan alur utama, bukan seluruh scrape/metric.
Diagram tidak menampilkan source eksternal FIRMS/Open-Meteo/MCD64A1; alur
sumber ada di `docs/architecture.md`.

## Peran node pada deployment VPS (tanpa `local.override.yml`)

| Node | Service | Storage/state |
|---|---|---|
| `stream` | Redpanda, Producer, Console | volume `redpanda-data`, spool host `stream/data` |
| `batch` | Garage, Garage WebUI, Consumer, Prefect Worker container, MLflow | volume Garage/MLflow, host `data/`/`stream/data` |
| `core` | Postgres, Prefect Server/Services, API, Caddy, Authelia, Grafana, Prometheus, Alertmanager, Loki, Alloy, node-exporter, docker-socket-proxy | volume Postgres/Prefect/Grafana/Prometheus/Alertmanager/Loki/Alloy, host `data/` |

Pada lokal Windows, `prefect-worker` container dinonaktifkan oleh
`compose/local.override.yml` (`profiles: ["container-worker"]`) dan worker
berjalan di host lewat Task Scheduler. Pada VPS/Linux, worker dapat dijalankan
sebagai container dari service yang sama.

## Inventory ringkas port/volume/healthcheck

Tabel lengkap dan nilai resource limit yang diterapkan ada di
`docs/runbooks/deploy.md`. Ringkasan aturan:

| Service | Port host (lokal) | Bind | Volume persisten | Healthcheck |
|---|---|---|---|---|
| API | 8010 -> 8000 | loopback | `../data` ro, `../data/audit` | `/livez` |
| Postgres | 15432 -> 5432 | loopback | `postgres-data` | `pg_isready` |
| Prefect Server | 4200 -> 4200 | loopback | `prefect-data` | `/api/health` |
| Prefect Services | - | internal | `prefect-data` | koneksi API Prefect |
| Redpanda | 19092, 9644 | loopback | `redpanda-data` | `rpk cluster health` |
| Redpanda Console | 18080 -> 8080 | loopback | - | root HTTP 200 |
| Producer | 9101 | loopback | `../stream/data` | heartbeat file |
| Consumer | 9102 | loopback | `../data/batch` | heartbeat file |
| Garage | 3900-3903 | loopback | `garage-data`, `garage-meta` | `/garage status` |
| Garage WebUI | 3909 | loopback | - | curl `/` (image tidak punya shell) |
| MLflow | 15000 -> 5000 | loopback | `mlflow-data` | `/health` |
| Caddy | 18088, 18443 | loopback lokal; 80/443 di VPS | `caddy-data/config` | `caddy version` |
| Authelia | - (9091 internal) | internal | `authelia-data` | `/app/healthcheck.sh` |
| Grafana | via Caddy | internal | `grafana-data` | `/api/health` |
| Prometheus | 9090 | loopback | `prometheus-data` | `/-/ready` |
| Alertmanager | 9093 | loopback | `alertmanager-data` | `/-/ready` |
| Loki | 3100 | loopback | `loki-data` | *N/A di container* (image tanpa shell/wget); diverifikasi `/ready` |
| Alloy | 12345 | loopback | `alloy-data` | koneksi TCP `127.0.0.1:12345` via bash |
| node-exporter | 9100 | loopback | `../data/metrics` ro | `GET /metrics` |
| docker-socket-proxy | - | internal | socket Docker `:ro` | `GET /_ping` |
| redpanda-init | - | internal | - | one-shot `Exited (0)` |

## Dependency penting

- `api` menunggu `postgres` sehat (lokal/produksi core).
- `caddy` menunggu `authelia`, `api`, dan `grafana` sehat.
- `redpanda-init` menunggu `redpanda` sehat; `producer` menunggu `redpanda`
  sehat dan `redpanda-init` selesai sukses; `consumer` menunggu `garage` sehat.
- `garage-webui` dan `prefect-worker` menunggu `garage` sehat.
- `prefect-services` menunggu `prefect-server` sehat; `mlflow` berdiri sendiri
  dengan healthcheck `/health`.
- `alloy` menunggu `loki` dan `docker-socket-proxy`; dependency lain diikat
  lewat healthcheck/restart policy dan Prometheus target.

Bukti verifikasi clean-clone deploy dan restart persistence:
`evidence/F-01-deployment.md` dan `evidence/artifacts/f01-*.json`.

## Mode distributed 3 laptop (Tailscale)

Untuk praktik terdistribusi di tiga laptop dalam satu tailnet:

| Laptop | MagicDNS | Profile `compose/distributed.yml` | Peran |
|---|---|---|---|
| Aul | `stream` | `stream` | Redpanda, Redpanda Console, producer FIRMS |
| Ram bat | `batch` | `batch` | Garage, Postgres, consumer, Prefect Server/Services, MLflow, metadata exporter |
| Yuda | `interface` | `interface` | API/UI, Caddy + Authelia SSO, Prometheus, Alertmanager, Grafana, Loki, Alloy, metadata sync |

Template env: `.env.stream`, `.env.batch`, `.env.interface`. Command lengkap,
urutan start, verifikasi, dan batasan ada di
[`docs/runbooks/distributed-tailscale.md`](runbooks/distributed-tailscale.md).
