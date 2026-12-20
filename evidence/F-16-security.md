# F-16 — Kontrol Keamanan dan Audit

Tanggal verifikasi: 2026-12-19 (Paket C)
Dokumen terkait: `docs/access-matrix.md`, `docs/risk-register.md`,
`docs/threat-checklist.md`, `docs/security.md`.

## 1. Autentikasi, otorisasi, dan access matrix

- Access matrix lengkap path × role: `docs/access-matrix.md`.
- Peningkatan implementasi pada Paket C: seluruh router data JSON
  (`/hotspots`, `/frp`, `/burn-scar`, `/weather`, `/air-quality`, `/cells`,
  `/meta`) kini memakai dependency `require_user`, sama seperti
  `/predictions/daily`; `/admin` memakai `require_admin`; `/ops/status` memakai
  `require_operator`. Sebelumnya router data hanya dilindungi Caddy/Authelia di
  edge dan tidak menolak permintaan tanpa identitas bila API loopback diakses
  langsung dengan `AUTH_REQUIRED=true`.
- `/livez`, `/health`, `/metrics`, `/docs` tetap publik/loopback untuk
  healthcheck, scrape, dan dokumentasi; halaman HTML portal adalah shell/metadata
  dan data nyatanya diambil lewat API yang wajib login.
- Test matriks role: `tests/unit/test_access_matrix.py` + `test_serving_auth.py`
  + `test_compose_hardening.py` → **35 passed** (log
  `evidence/artifacts/f16-access-matrix-tests-20261219.txt`):
  - 8 endpoint data: anonim **401**, viewer login lolos auth (200/400/503 bukan
    401/403);
  - `/admin`: anonim 401, viewer 403, operator 403, admin 200;
  - `/ops/status`: anonim 401, viewer 403, operator 200, admin 200;
  - `/livez` publik 200; default `AUTH_REQUIRED=true` diuji.
- `/ops/status` adalah scope operator read-only; API serving tetap read-only
  (tidak ada endpoint mutasi operator) dan dicatat eksplisit di access matrix +
  risk register R-09.

## 2. Audit log

- Audit log JSONL `data/audit/access.jsonl` mencatat `/admin`, `/ops`,
  `/predictions` untuk status 401/403/200 dengan field `ts`, `user`, `groups`,
  `method`, `path`, `status`, `client`, `run_id`.
- Perbaikan Paket C: `request_log.py` sekarang menyimpan `run_id` ke
  `request.state.run_id`, dan middleware audit membacanya (fallback ke header
  respons `X-Run-ID`). Sebelumnya `run_id` di audit kosong karena urutan
  middleware. Contoh nyata 5 record (401/403/200 admin, 200 operator ops, 503
  predictions viewer tanpa data Gold) dengan `run_id` terisi:
  `evidence/artifacts/f16-audit-log-sample-20261219.jsonl`.
- Request log terstruktur (`http_request`) mencatat seluruh request API dengan
  `run_id`, method, path, status, durasi; Alloy/Loki meredaksi secret.

## 3. Configuration & secret audit

Artifact: `evidence/artifacts/f16-config-audit-20261219.json`.

| Pemeriksaan | Hasil |
|---|---|
| Secret ter-track di Git (`git ls-files`) | 556 file diperiksa; tidak ada `.env`, `users.yml`, `alertmanager.yml`, `garage.toml`, `access.jsonl`, private key. Yang ter-track hanya template/example: `.env.example`, `infra/alertmanager/alertmanager.yml.tpl`, `infra/authelia/users.yml.tpl`, `stream/.env.example`. |
| Fallback secret scan tracked files | 0 temuan untuk private key, AWS key, GitHub/Slack token, Telegram bot token, `sk-*`; 12 kandidat assignment literal direview dan semuanya placeholder Compose/regex internal React (0 secret nyata). |
| CI gitleaks | `.github/workflows/ci.yml` job `secrets` menjalankan `gitleaks detect --no-git --source . --redact --exit-code 1`. Catatan: `gitleaks` tidak terpasang di host lokal saat audit; audit lokal memakai fallback scan + `git ls-files`. |
| `.gitignore` | `.env`, `.env.*` (kecuali `.env.example`), `infra/garage/garage.toml`, `infra/authelia/configuration.yml`, `infra/authelia/users.yml`, `infra/alertmanager/alertmanager.yml`, `/data/`, `logs/` ter-ignore. |
| Compose secret wajib | `compose/vps-core.yml`: `${POSTGRES_PASSWORD:?}` dan `AUTH_REQUIRED: ${AUTH_REQUIRED:-true}`; `compose/vps-portal.yml`: `${AUTHELIA_SESSION_SECRET:?}`; `compose/vps-batch.yml` memakai env file; `compose/local.override.yml` hanya override lokal dengan `AUTH_REQUIRED: "false"` + port loopback. |
| Port exposure | Hasil merge config (21 service, profile `full`+`sso`, local override): **semua port host loopback `127.0.0.1`**; tidak ada port non-loopback. VPS default hanya Caddy `80/443` sebagai edge. |
| Docker socket | Hanya `docker-socket-proxy` yang mount `/var/run/docker.sock:ro`; `POST=0`, tanpa port host; Alloy terhubung ke proxy. |
| Riwayat Git | `infra/authelia/users.yml` pernah ada di 3 commit lama; hash demo sudah dirotasi sejak insiden, file tidak lagi ter-track. Riwayat **tidak ditulis ulang** tanpa persetujuan pemilik; prosedur `git filter-repo` + force-push terdokumentasi di `docs/security.md` dan risiko R-02. |
| File config clone bersih | Ditemukan saat uji F-01 bahwa `infra/garage/garage.toml` gitignored juga wajib diprovisikan; runbook deploy diperbarui agar clone bersih menyalin/generate file ini dari secret store sebelum `up`. |

## 4. Risk register & threat checklist

- `docs/risk-register.md`: 14 risiko (R-01..R-14) dengan dampak, kemungkinan,
  mitigasi, owner, status — mencakup `AUTH_REQUIRED=false` lokal, riwayat Git
  lama, secret, Redpanda tanpa TLS, socket proxy, single-node, port demo,
  operator read-only, tag `latest`, worker host Task Scheduler, supply chain,
  blocker F-06, dan VM produksi.
- `docs/threat-checklist.md`: 15 kontrol/ancaman dipetakan ke implementasi,
  bukti, status (✅ / ⚠️ diterima / terbuka).
- `docs/security.md`: checklist diperbarui dan tautan ke access matrix,
  risk register, threat checklist, topologi, runbook; batasan yang diakui
  didokumentasikan.

## Validasi akhir Paket C

- `pytest tests/unit -q --disable-warnings` ? **exit 0** (583 test function / 63 berkas)
- `ruff check .` ? bersih
- `scripts/check_docs_numbers.py` ? 9/9 cocok
- `docker compose ... config --quiet` ? valid
- `scripts/verify_deploy.py` ? `ok: true` pada stack utama setelah pemulihan (lihat `f01-final-verify-deploy-20261219.json`)

## 5. Ringkasan status

Pass criteria F-16 terpenuhi untuk lingkungan lokal: viewer gagal mengakses
tindakan admin (`403`), akses anonim ke API data ditolak (`401`), tidak ada
secret terbuka di tracked repo, akses sensitif tercatat di audit log dengan
`run_id`, risiko terdaftar, dan pembatasan jaringan demo terdokumentasi.

Residual yang diakui: `gitleaks` hanya tersedia di CI (host lokal memakai
fallback scan), hash demo lama masih ada di riwayat Git tanpa rewrite sampai
pemilik menyetujui, operator belum punya job mutasi data, segmentasi L3
antar-container belum ada, beberapa image memakai tag `latest`, dan VM produksi
belum diuji. Semua tercatat di `docs/risk-register.md` dan `docs/security.md`.
