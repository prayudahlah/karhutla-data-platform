# Distributed 3 Laptop via Tailscale (Aul, Ram bat, Yuda)

Mode ini memisahkan stack menjadi tiga node dengan **Tailscale MagicDNS**:

| Laptop | MagicDNS | Profile Compose | Peran |
|---|---|---|---|
| Aul | `stream` | `stream` | Redpanda, Redpanda Console, producer FIRMS |
| Ram bat | `batch` | `batch` | Garage, Postgres, consumer, Prefect Server/Services, MLflow, metadata exporter, node-exporter |
| Yuda | `interface` | `interface` | API/UI, Caddy + Authelia SSO, Prometheus, Alertmanager, Grafana, Loki, Alloy, metadata sync, node-exporter |

File Compose tunggal: **`compose/distributed.yml`** (standalone, tidak memakai
`compose/local.override.yml`).

File env `.env.stream`, `.env.interface`, `.env.batch` sudah diisi di mesin
Ram bat (masing-masing untuk Aul, Yuda, dan Ram bat) dan dikirim lewat kanal
aman; file tersebut **tidak di-commit ke Git** (gitignored). Letakkan file di
root repo, lalu langsung jalankan Compose dengan `--env-file .env.<node>` ?
tidak perlu disalin ke `.env`.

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
5. File `.env.*` memakai `NODE_BIND_ADDR=0.0.0.0` agar praktik cepat. Untuk
   membatasi port hanya ke Tailnet, ganti nilainya dengan `tailscale ip -4`
   (dan sesuaikan host worker Ram bat bila memakai IP spesifik).

## 1. Laptop Aul — `stream` (profile `stream`)

```powershell
git pull origin dev
# letakkan file .env.stream dari Ram bat di root repo
```

File `.env.stream` sudah berisi host MagicDNS `stream`/`batch`/`interface`
beserta kredensial yang diperlukan. Jalankan langsung:

```powershell
New-Item -ItemType Directory -Force stream\data | Out-Null
docker compose --env-file .env.stream -f compose/distributed.yml --profile stream config --quiet
docker compose --env-file .env.stream -f compose/distributed.yml --profile stream up -d --build
docker compose --env-file .env.stream -f compose/distributed.yml --profile stream ps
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

Laptop ini sudah memiliki data/volume. File `.env.batch` adalah salinan lengkap
`.env` lokal + variabel distributed (berisi secret; hanya untuk Ram bat, jangan
dibagikan ke laptop lain). Jalankan langsung dengan `--env-file .env.batch`.

Hentikan stack lokal lama terlebih dahulu **tanpa `-v`** agar container/port
tidak bentrok dan volume/data tetap aman, lalu jalankan:

```powershell
git pull origin dev

docker compose --env-file .env.batch -f compose/distributed.yml --profile batch config --quiet
docker compose --env-file .env.batch -f compose/distributed.yml --profile batch up -d --build
docker compose --env-file .env.batch -f compose/distributed.yml --profile batch ps
```

Untuk SSO melalui Caddy, tambahkan URL publik Prefect pada `.env.batch`
(tanpa slash di akhir):

```env
PREFECT_PUBLIC_URL=https://prefect.100.72.241.20.nip.io:18443
```

Jika Prefect sudah berjalan, cukup buat ulang server ketika tidak ada job
aktif. Worker tetap menggunakan API internal yang sama.

```powershell
docker compose --env-file .env.batch -f compose/distributed.yml --profile batch up -d --force-recreate prefect-server
```

Batasi port host 4200 dan 15000 pada firewall/ACL tailnet node batch hanya
untuk node interface dan klien internal yang benar-benar diperlukan. Binding
ke IP Tailscale saja tidak membatasi pengguna lain dalam tailnet. Jangan memblokir
host worker lokal. Caddy tidak mengamankan akses langsung ke kedua port tersebut.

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
docker compose --env-file .env.batch -f compose/distributed.yml --profile batch logs -f consumer
curl http://localhost:9102/metrics
curl http://localhost:9080/healthz
```

## 3. Laptop Yuda ? `interface` (profile `interface`, SSO Caddy + Authelia)

```powershell
git pull origin dev
# letakkan file .env.interface terbaru dari Ram bat di root repo
```

File `.env.interface` sudah berisi host MagicDNS, kredensial Postgres, dan
secret Authelia. Nilai SSO penting di dalamnya:

```env
BASE_DOMAIN=100.72.241.20.nip.io
SCHEME=https
AUTH_URL=https://auth.100.72.241.20.nip.io:18443
APP_URL=https://app.100.72.241.20.nip.io:18443
AUTH_REQUIRED=true
CADDY_HTTP_PORT=18088
CADDY_HTTPS_PORT=18443
```

`100.72.241.20` adalah IP Tailscale laptop Yuda (`interface`). Domain
`*.100.72.241.20.nip.io` dipakai karena MagicDNS hanya menyediakan hostname
`interface`, bukan subdomain `app.interface`/`auth.interface`. Jika IP Tailscale
Yuda berubah, ganti `BASE_DOMAIN` dan port HTTPS bila diperlukan di
`.env.interface`, lalu render ulang. URL portal, Authelia, Grafana,
MLflow, dan Prefect untuk browser diturunkan dari domain dan port tersebut
oleh Compose. Sesuaikan juga `PREFECT_PUBLIC_URL` di `.env.batch`.
Untuk mode ini gunakan `SCHEME=https`.

Jika MagicDNS `batch` tidak ter-resolve dari container Caddy, gunakan IP
Tailscale node batch sebagai `BATCH_HOST` di `.env.interface`.
`PREFECT_HOST_PORT` dan `MLFLOW_HOST_PORT` harus sesuai port di node batch.

Pertahankan `AUTHELIA_STORAGE_ENCRYPTION_KEY` antar-deployment. Pada database
yang sudah ada, isi dengan key storage **lama** yang cocok (sebelumnya berasal
dari `AUTHELIA_SESSION_SECRET`). Jika variabel ini kosong, renderer memakai
session secret seperti sebelumnya. Jangan membuat key baru untuk database
lama tanpa migrasi key resmi Authelia.

Grafana hanya menerima auth proxy dari IP Caddy di network privat
`sso-edge`. Jika subnet 10.253.254.0/24 bentrok, atur
`SSO_EDGE_SUBNET`, `SSO_EDGE_IP_RANGE`, dan `SSO_EDGE_CADDY_IP` secara konsisten.
Rentang dinamis harus berada dalam subnet, tetapi tidak mencakup IP statis Caddy.
Jika network sudah dibuat dengan IPAM lama, hapus container Caddy dan Grafana
terlebih dahulu, lalu hapus hanya network `karhutla_sso-edge` dan buat ulang
kedua service. Jangan hapus volume atau network `karhutla`.

Jalankan langsung:

```powershell
docker compose --env-file .env.interface -f compose/distributed.yml --profile interface config --quiet
docker compose --env-file .env.interface -f compose/distributed.yml --profile interface up -d --build
docker compose --env-file .env.interface -f compose/distributed.yml --profile interface ps
```

Saat start, service one-shot **`authelia-config`** merender
`infra/authelia/configuration.yml` dan `users.yml` dari `.env.interface`, lalu
berakhir `Exited (0)`. Setelah itu `karhutla-authelia`, `karhutla-caddy`, dan
`karhutla-api` harus healthy. Jika mengubah `BASE_DOMAIN`/password di
`.env.interface`:

```powershell
docker compose --env-file .env.interface -f compose/distributed.yml --profile interface run --rm authelia-config
docker compose --env-file .env.interface -f compose/distributed.yml --profile interface up -d --build --force-recreate authelia caddy grafana api loki
```

Yuda **tidak perlu menyalin `data/`**. Service `metadata-sync` (alpine) otomatis
menarik empat file metadata dari `http://batch:9080` ke volume
`karhutla-interface-metadata` yang di-mount read-only ke API. Data endpoint
dibaca API dari Postgres Ram bat via Tailscale.

### Akses UI via SSO Authelia

Buka di browser:

| Layanan | URL SSO |
|---|---|
| Portal / dashboard / peta | `https://app.100.72.241.20.nip.io:18443` |
| Login Authelia | `https://auth.100.72.241.20.nip.io:18443` |
| Grafana | `https://grafana.100.72.241.20.nip.io:18443` |
| Prefect UI (remote Ram bat, admin) | `https://prefect.100.72.241.20.nip.io:18443` |
| MLflow (remote Ram bat, admin) | `https://mlflow.100.72.241.20.nip.io:18443` |
| Centralized Logs | Dashboard Karhutla Logs di Grafana |

### Percayai root CA Caddy di browser

Authelia mensyaratkan URL SSO `https://`. Caddy memakai `local_certs`, jadi
root CA Caddy harus dipercaya di komputer yang membuka browser.

Di Yuda ambil root CA dari container Caddy:

```powershell
docker cp karhutla-caddy:/data/caddy/pki/authorities/local/root.crt caddy-root.crt
```

- Windows (Ram bat/Aul): `certutil -user -addstore -f Root caddy-root.crt`,
  lalu restart browser.
- Linux (Yuda): `sudo cp caddy-root.crt /usr/local/share/ca-certificates/karhutla-caddy.crt && sudo update-ca-certificates`.
- Alternatif cepat untuk praktik: di browser pilih **Advanced -> Proceed** ke
  sertifikat lokal Caddy.

Gunakan akun `viewer` atau `admin` yang password-nya diatur di users.yml hasil
render dari env (`AUTHELIA_VIEWER_PASSWORD_HASH_B64` /
`AUTHELIA_ADMIN_PASSWORD_HASH_B64`). Jangan menulis password di dokumen/chat.

Jika DNS `*.100.72.241.20.nip.io` tidak bisa di-resolve di jaringan lokal,
tambahkan entri hosts di klien yang membuka browser:
`100.72.241.20 auth.100.72.241.20.nip.io app.100.72.241.20.nip.io grafana.100.72.241.20.nip.io prefect.100.72.241.20.nip.io mlflow.100.72.241.20.nip.io`.

Verifikasi internal dan SSO:

```powershell
docker exec karhutla-api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/livez').status)"
docker exec karhutla-caddy wget -qO- http://batch:4200/api/health
docker exec karhutla-caddy wget -qO- http://batch:15000/health
curl http://interface:9090/api/v1/targets
```

Port host API 8000, Grafana 3000, dan Loki 3100 tidak lagi dipublikasikan.
Gunakan URL HTTPS melalui Caddy, termasuk untuk membuka portal. Jika Loki
belum berjalan, nyalakan profile interface lengkap untuk memperoleh log.
Prometheus dan Alertmanager tetap tersedia langsung untuk operator pada
port 9090 dan 9093 sesuai aturan tailnet.

Uji login sekali dengan akun admin, buka Grafana dan periksa role organisasi
Admin, buka Prefect dan MLflow. Ulangi dengan viewer (role Viewer di Grafana,
Prefect dan MLflow ditolak). Jika memakai operator, role Grafana adalah Editor.
Role organisasi Admin berbeda dengan hak global Grafana server admin.
Uji lagi dari jendela privat tanpa sesi dan pastikan semua UI yang dilindungi
meminta login. Pastikan akses langsung ke tiga port interface gagal.

## Urutan nyala & cek end-to-end

1. **Aul** (`--profile stream`)
2. **Ram bat** (`--profile batch`) + host worker
3. **Yuda** (`--profile interface`; Caddy/Authelia ikut naik)

Dari laptop mana pun di tailnet:

```powershell
Test-NetConnection stream -Port 19092
Test-NetConnection batch -Port 15432
Test-NetConnection batch -Port 4200
Test-NetConnection batch -Port 9102
Test-NetConnection interface -Port 18443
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
docker compose --env-file .env.stream -f compose/distributed.yml --profile stream down          # Aul
docker compose --env-file .env.batch -f compose/distributed.yml --profile batch down           # Ram bat
docker compose --env-file .env.interface -f compose/distributed.yml --profile interface down   # Yuda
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
