# Security

Diperbarui: 2026-12-19 (Paket C). Dokumen terkait:
`docs/access-matrix.md`, `docs/risk-register.md`, `docs/threat-checklist.md`,
`docs/topology.md`, dan `evidence/F-16-security.md`.

## Role

| Role | Akses |
|---|---|
| viewer | Login SSO; dashboard/portal, endpoint data read-only (`/hotspots`, `/frp`, `/burn-scar`, `/weather`, `/air-quality`, `/cells`, `/meta`, `/predictions`) |
| operator | Scope read-only operasional: `/ops/status` dan job operasional read-only; bukan pengelolaan admin. API serving tidak menyediakan endpoint mutasi data untuk operator |
| admin | `/admin`, pengelolaan layanan/operasional, Prefect/Grafana lewat jalur SSO |

Default API `AUTH_REQUIRED=true`; endpoint data JSON memakai `require_user`,
`/admin` memakai `require_admin`, `/ops/status` memakai `require_operator`.
Matriks lengkap path × role ada di `docs/access-matrix.md`.

## Checklist

- [x] Secret di luar Git: `.env` dan file hasil render (`.gitignore`), termasuk `infra/authelia/users.yml` dan `infra/alertmanager/alertmanager.yml`
- [x] Authelia: `users.yml.tpl` + hash dari `.env`; hash asli tidak lagi di-commit
- [x] Compose mewajibkan `POSTGRES_PASSWORD` dan `AUTHELIA_SESSION_SECRET` (`${VAR:?}`), tanpa fallback
- [x] Scan secret working tree di CI (`gitleaks` v8.18.4, job `secrets`); audit lokal memakai fallback scan tracked files + `git ls-files` (0 temuan secret; lihat `evidence/artifacts/f16-config-audit-20261219.json`)
- [x] TLS: Caddy memakai sertifikat internal (`local_certs`) untuk domain `*.127.0.0.1.nip.io`; Authelia/Caddy menjadi edge SSO. Root CA lokal `/data/caddy/pki/authorities/local/root.crt` perlu dipercaya di Windows pada mesin demo agar browser tidak menampilkan warning sertifikat
- [x] Network isolation: Authelia/Caddy di depan API; API default bind loopback; seluruh port internal (Postgres, Prefect, Garage, Redpanda, MLflow, observability) bind `127.0.0.1` pada Compose lokal; Caddy lokal juga loopback
- [x] CORS memakai allowlist `CORS_ORIGINS`; default kosong (same-origin tidak butuh CORS)
- [x] Audit log JSONL: `data/audit/access.jsonl` untuk `/admin`, `/ops`, `/predictions`, memuat `ts`, `user`, `groups`, `method`, `path`, `status`, `client`, `run_id` untuk akses 401/403/200; request log terstruktur mencatat seluruh request
- [x] Uji 401/403/200: `tests/unit/test_serving_auth.py` dan `tests/unit/test_access_matrix.py` (termasuk semua endpoint data wajib login, viewer ditolak admin, operator/admin `/ops/status`, audit log)
- [x] Klasifikasi data: Gold/Silver/Bronze objek publik agregat; kredensial hanya di `.env`; audit log metadata akses
- [x] Log terpusat: Loki retensi 7 hari; Alloy meredaksi token Telegram, header Authorization, password, secret umum, dan DSN
- [x] Alloy memakai `docker-socket-proxy` read-only (`CONTAINERS`, `NETWORKS`, `EVENTS`, `INFO`, `VERSION`, `PING`; `POST=0`), socket `:ro`, bukan socket Docker langsung; port proxy tidak dipublikasikan
- [x] Resource budget per layanan diterapkan di Compose (`mem_limit`/`cpus`) dan diuji seluruh healthcheck hijau; inventory ada di `docs/runbooks/deploy.md`
- [x] Topologi + pemisahan job/storage + clean-clone deploy/restart persistence dibuktikan (`docs/topology.md`, `evidence/F-01-deployment.md`)
- [x] Risk register & threat checklist tersedia (`docs/risk-register.md`, `docs/threat-checklist.md`)

## Pembatasan jaringan demo lokal

- `compose/local.override.yml` memetakan port host dengan bind `127.0.0.1`
  (API `8010`, Postgres `15432`, Caddy `18088`/`18443`, MLflow `15000`,
  Console `18080`) dan memakai `AUTH_REQUIRED: ${AUTH_REQUIRED:-true}` sehingga
  **auth lokal tetap aktif secara default**. Untuk bypass lokal yang disadari
  (mis. demo loopback), set `AUTH_REQUIRED=false` di `.env` (gitignored);
  jangan dipakai di VPS/produksi.
- Akses SSO lokal: `https://app.127.0.0.1.nip.io:18443` (login Authelia).
  `scripts/render_authelia.py` menurunkan URL redirect Authelia dari `AUTH_URL`
  sehingga port lokal `:18443` ikut terbawa.
- Untuk demo LAN, buka secara sadar hanya port Caddy dan dokumentasikan di risk
  register; jangan membuka port internal (DB/broker/storage/observability).
- Pada Compose VPS tanpa override lokal, hanya Caddy `80/443` yang menjadi edge
  publik; service internal bind loopback atau jaringan internal.
- Belum ada NetworkPolicy/segmentasi L3 antar-container; isolasi mengandalkan
  bridge network Compose, binding loopback, dan SSO. Risiko tercatat di
  `docs/risk-register.md`.

## Rotasi dan riwayat Git

Langkah setelah insiden kredensial (atau saat serah terima):

1. Rotasi token bot Telegram di BotFather, lalu perbarui `.env` dan jalankan `python scripts/render_alertmanager.py`.
2. Buat hash baru untuk akun demo:
   `python -c "import base64; from argon2 import PasswordHasher; print(base64.b64encode(PasswordHasher().hash('sandi-baru').encode()).decode())"`,
   isi `AUTHELIA_VIEWER_PASSWORD_HASH_B64` / `AUTHELIA_ADMIN_PASSWORD_HASH_B64`, lalu `python scripts/render_authelia.py`.
3. Riwayat Git lama masih memuat hash demo yang pernah di-track (3 commit
   history `infra/authelia/users.yml`). Hash sudah dirotasi; pembersihan riwayat
   dengan `git filter-repo --path infra/authelia/users.yml --invert-paths` lalu
   force-push hanya dilakukan setelah persetujuan pemilik repo. Risiko dicatat
   sebagai R-02.
4. Jalankan `gitleaks detect --no-git --source .` sebelum push (CI juga
   menjalankan ini); di host tanpa gitleaks gunakan audit fallback tracked files
   dan pastikan tidak ada file secret ter-track.

## Batasan yang diakui

- API lokal di `127.0.0.1:8010` mematikan cek header SSO lewat override lokal;
  default Compose/VPS `AUTH_REQUIRED=true` dan router data memakai `require_user`.
- Role `operator` masih read-only (`/ops/status`); belum ada job operator yang
  mengubah data lewat API. Semua perubahan data berjalan lewat flow/CLI admin
  dengan audit.
- Redpanda lokal belum memakai TLS/auth pada jaringan internal; hanya bind
  loopback untuk host.
- Beberapa image pihak ketiga memakai tag `latest`; pin versi/SBOM masuk backlog
  risk register R-10/R-12.
- VM produksi terpisah belum diuji; clean-clone deploy dan restart persistence
  terbukti di Docker Desktop lokal.
- Telegram Alertmanager aktif; token/chat id hanya di `.env` dan file hasil
  render yang gitignored.
- Loki image tidak punya shell/HTTP client untuk healthcheck container;
  readiness diverifikasi lewat probe `/ready` eksternal (`scripts/verify_deploy.py`).
- Loki menyimpan log 7 hari; pastikan volume `karhutla-loki-data` tidak berisi
  data sensitif yang tidak boleh diproses ulang.
