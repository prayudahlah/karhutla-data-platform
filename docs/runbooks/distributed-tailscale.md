# Distributed 3 Laptop via Tailscale (Aul, Ram bat, Yuda)

Mode ini memisahkan stack menjadi tiga node dengan **Tailscale MagicDNS**:

| Laptop | MagicDNS | Profile Compose | Peran |
|---|---|---|---|
| Aul | `stream` | `stream` | Redpanda, Redpanda Console, producer FIRMS |
| Ram bat | `batch` | `batch` | Garage, Postgres, consumer, Prefect Server/Services, MLflow, metadata exporter, node-exporter |
| Yuda | `interface` | `interface` | API/UI, Prometheus, Alertmanager, Grafana, Loki, Alloy, metadata sync, node-exporter |

File Compose tunggal: **`compose/distributed.yml`** (standalone, tidak memakai
`compose/local.override.yml`).

File template env `.env.stream`, `.env.interface`, `.env.batch` disiapkan di mesin Ram bat dan dikirim lewat kanal aman; file tersebut **tidak di-commit ke Git** (gitignored). Salin ke `.env` setelah diterima:

- `.env.stream` → untuk Aul
- `.env.interface` → untuk Yuda
- `.env.batch` → tambahan untuk `.env` Ram bat (jangan menimpa `.env` lama)

> File `.env.*` **tidak di-commit ke Git** (gitignored). Jangan menaruh secret
> asli di file yang akan dibagikan lewat kanal publik. Salin/timpa ke `.env`
> setelah diterima, lalu isi secret di `.env` yang gitignored.

## Prasyarat semua laptop

1. Clone/pull branch `dev` repo ini.
2. Tailscale menyala, login tailnet yang sama, **MagicDNS aktif**.
3. Docker Desktop / Docker Engine + Compose v2 menyala.
4. Cek dari tiap laptop:
   ```powershell
   tailscale status
   ping stream
   ping batch
   ping interface
   ```
5. Template env memakai `NODE_BIND_ADDR=0.0.0.0` agar praktik cepat. Untuk
   membatasi port hanya ke Tailnet, ganti nilainya dengan `tailscale ip -4`
   (dan sesuaikan host worker Ram bat bila memakai IP spesifik).

## 1. Laptop Aul — `stream` (profile `stream`)

```powershell
git pull origin dev
Copy-Item .env.stream .env
notepad .env
```

Isi minimal di `.env` Aul:

```env
NODE_BIND_ADDR=0.0.0.0
STREAM_HOST=stream
BATCH_HOST=batch
INTERFACE_HOST=interface
FIRMS_MAP_KEY=<kunci FIRMS Aul>
# Telegram opsional
```

Jalankan:

```powershell
New-Item -ItemType Directory -Force stream\data | Out-Null
docker compose --env-file .env -f compose/distributed.yml --profile stream config --quiet
docker compose --env-file .env -f compose/distributed.yml --profile stream up -d --build
docker compose --env-file .env -f compose/distributed.yml --profile stream ps
```

Verifikasi dari laptop lain:

```powershell
Test-NetConnection stream -Port 19092
curl http://stream:9101/metrics
```

Yang penting: broker Redpanda mengiklankan listener external
`EXTERNAL://stream:19092`; consumer di Ram bat akan connect ke sana. Producer
lokal tetap memakai internal `redpanda:9092`.

## 2. Laptop Ram bat — `batch` (profile `batch`, node utama data)

Laptop ini sudah memiliki data/volume. **Jangan timpa `.env` lama**; tambahkan
variabel distributed dari `.env.batch` ke `.env` yang sudah ada. Nilai penting:

```env
NODE_BIND_ADDR=0.0.0.0
BATCH_HOST=batch
STREAM_HOST=stream
INTERFACE_HOST=interface
POSTGRES_HOST_PORT=15432
POSTGRES_USER=karhutla
POSTGRES_DB=karhutla
POSTGRES_PASSWORD=<sama dengan .env lama>
PREFECT_HOST_PORT=4200
MLFLOW_HOST_PORT=5000
CONSUMER_METRICS_PORT=9102
METADATA_EXPORT_PORT=9080
REDPANDA_EXTERNAL_PORT=19092
```

Hentikan stack lokal lama terlebih dahulu **tanpa `-v`** agar container/port
tidak bentrok dan volume/data tetap aman, lalu jalankan:

```powershell
git pull origin dev

docker compose --env-file .env -f compose/distributed.yml --profile batch config --quiet
docker compose --env-file .env -f compose/distributed.yml --profile batch up -d --build
docker compose --env-file .env -f compose/distributed.yml --profile batch ps
```

Jalankan worker Prefect host Windows seperti biasa (katalog Iceberg lokal masih
memakai path drive Windows):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_worker.ps1
```

Catatan:
- `prefect-worker` container dipisah ke profile `batch-worker`; di Windows
  gunakan host worker. Di Linux dapat memakai
  `--profile batch --profile batch-worker up -d`.
- Consumer di Ram bat membaca Redpanda dari `stream:19092` (`REDPANDA_BROKERS`
  di-override oleh compose distributed).
- Metadata exporter (`:9080`) hanya melayani `catalog.json`, `lineage.json`,
  `iceberg/current.json`, `iceberg/publish_state.json` untuk Yuda; tidak
  mengekspos data mentah atau secret.

Verifikasi:

```powershell
Test-NetConnection stream -Port 19092
docker compose --env-file .env -f compose/distributed.yml --profile batch logs -f consumer
curl http://localhost:9102/metrics
curl http://localhost:9080/healthz
```

## 3. Laptop Yuda — `interface` (profile `interface`)

```powershell
git pull origin dev
Copy-Item .env.interface .env
notepad .env
```

Isi minimal di `.env` Yuda:

```env
NODE_BIND_ADDR=0.0.0.0
INTERFACE_HOST=interface
BATCH_HOST=batch
STREAM_HOST=stream
POSTGRES_HOST_PORT=15432
POSTGRES_USER=karhutla
POSTGRES_DB=karhutla
POSTGRES_PASSWORD=<sama dengan .env Ram bat>
AUTH_REQUIRED=false
```

`AUTH_REQUIRED=false` dan Grafana anonim read-only dipakai untuk praktik cepat
di Tailnet tertutup. Untuk produksi, aktifkan kembali SSO/Caddy/Authelia dan
batasi akses sesuai `docs/security.md` / `docs/access-matrix.md`.

Jalankan:

```powershell
docker compose --env-file .env -f compose/distributed.yml --profile interface config --quiet
docker compose --env-file .env -f compose/distributed.yml --profile interface up -d --build
docker compose --env-file .env -f compose/distributed.yml --profile interface ps
```

Yuda **tidak perlu menyalin `data/`**. Service `metadata-sync` (alpine) otomatis
menarik empat file metadata dari `http://batch:9080` ke volume
`karhutla-interface-metadata` yang di-mount read-only ke API. Data endpoint
dibaca API dari Postgres Ram bat via Tailscale.

Verifikasi:

```powershell
curl http://interface:8000/livez
curl http://interface:8000/readyz
curl http://interface:9090/api/v1/targets
```

Alamat praktik cepat:

| Layanan | URL |
|---|---|
| Portal / dashboard / peta | `http://interface:8000` |
| Prometheus | `http://interface:9090` |
| Alertmanager | `http://interface:9093` |
| Grafana | `http://interface:3000` |
| Prefect UI (remote Ram bat) | `http://batch:4200` |
| MLflow (remote Ram bat) | `http://batch:5000` |
| Garage WebUI (remote Ram bat) | `http://batch:3909` |

## Urutan nyala & cek end-to-end

1. **Aul** (`--profile stream`)
2. **Ram bat** (`--profile batch`) + host worker
3. **Yuda** (`--profile interface`)

Dari laptop mana pun di tailnet:

```powershell
Test-NetConnection stream -Port 19092
Test-NetConnection batch -Port 15432
Test-NetConnection batch -Port 4200
Test-NetConnection batch -Port 9102
Test-NetConnection interface -Port 8000
```

Cek alur:

- Producer metrics `http://stream:9101/metrics` hidup.
- Consumer Ram bat connect ke `stream:19092`, lag/metrics muncul di
  `http://batch:9102/metrics`.
- `metadata-sync` Yuda mengambil file metadata; `/readyz` 200 dan halaman
  `/catalog`, `/lineage`, `/health` menampilkan katalog/Iceberg.
- Dashboard/peta Yuda menampilkan data dari Postgres Ram bat.
- Prometheus Yuda `api/v1/targets` melihat target `api`, `stream:9101`,
  `batch:9102`, dan node-exporter semua node `up`.

## Stop / update

Hentikan per laptop:

```powershell
docker compose --env-file .env -f compose/distributed.yml --profile <profil> down
```

- **Jangan `down -v` di Ram bat** — volume berisi data Garage, Postgres,
  Prefect, MLflow.
- `docker compose down` tanpa `-v` mempertahankan volume; data host `data/`
  pada Ram bat juga tetap.
- Setelah `git pull` di Ram bat: `up -d --build` untuk rebuild image lokal
  (consumer/API/worker). Di Aul/Yuda: `up -d --build` untuk service yang
  dibangun lokal.

## Batasan praktik distributed

- Alloy/Loki di Yuda hanya mengumpulkan log container Yuda dan host worker
  log Yuda. Log container Aul/Ram bat dapat dilihat via `docker logs` atau
  ditambah agent Alloy terpisah bila ingin terpusat.
- Jika container di suatu laptop tidak dapat me-resolve MagicDNS
  `stream`/`batch`/`interface`, tambahkan pemetaan `extra_hosts` di override lokal
  dengan IP Tailscale (`tailscale ip -4` masing-masing node).
- Binding `0.0.0.0` memudahkan praktik; untuk keamanan lebih ketat gunakan
  `NODE_BIND_ADDR=$(tailscale ip -4)` dan pastikan hanya tailnet yang dapat
  mengakses port tersebut.
