# Threat Checklist — F-16

Daftar periksa keamanan yang dipetakan ke kontrol dan bukti. Diperbarui
2026-12-19.

| # | Ancaman / kontrol | Kontrol yang diterapkan | Bukti | Status |
|---|---|---|---|---|
| 1 | Secret terbuka di repository | `.env`, file render Authelia/Alertmanager, data, log gitignored; `.env.example` placeholder; Compose `${VAR:?}` untuk secret wajib; CI gitleaks (working tree) | `docs/security.md`; `evidence/artifacts/f16-config-audit-20261219.json`; `.github/workflows/ci.yml` job `secrets` | ✅ |
| 2 | Secret bocor lewat log/artifact | Alloy redaksi token/header/password/DSN; `request_log.py` redaksi error DSN; evidence tidak memuat secret | `infra/alloy/config.alloy`; `src/serving/request_log.py`; audit config artifact | ✅ |
| 3 | Akses anonim ke data/API | Default `AUTH_REQUIRED=true`; router data memakai `require_user`; `/admin` `require_admin`; `/ops/status` `require_operator`; Caddy forward_auth Authelia | `tests/unit/test_access_matrix.py`; `tests/unit/test_serving_auth.py`; `docs/access-matrix.md` | ✅ |
| 4 | Viewer/operator melakukan aksi admin | `/admin` hanya grup admin; `/ops/status` operator/admin; viewer ditolak 403; test matriks role | `tests/unit/test_access_matrix.py`; `tests/unit/test_serving_auth.py` | ✅ |
| 5 | User biasa mengakses API data langsung | Semua router data JSON punya dependency `require_user`; default `AUTH_REQUIRED=true` termasuk lokal; bypass `false` hanya opsional via `.env` loopback | `src/serving/routers/*.py`; `compose/local.override.yml`; test access matrix | OK |
| 6 | Akses sensitif tidak tercatat | Audit log JSONL untuk `/admin`, `/ops`, `/predictions` (termasuk 401/403/200), metadata ts/user/groups/method/path/status/client/run_id; request log terstruktur untuk semua request | `src/serving/audit.py`; test audit matrix; `evidence/artifacts/f16-audit-log-sample-20261219.jsonl` | ✅ |
| 7 | Port internal terbuka ke host/LAN | Semua port internal dan Caddy lokal bind `127.0.0.1`; VPS hanya Caddy 80/443 publik; socket proxy tanpa port host | `compose/local.override.yml`; `compose/vps-*.yml`; `tests/unit/test_compose_hardening.py`; config audit | ✅ |
| 8 | Akses langsung ke Docker daemon | Alloy memakai `docker-socket-proxy` read-only (`CONTAINERS`, `NETWORKS`, `EVENTS`, `INFO`, `VERSION`, `PING`; `POST=0`), socket `:ro`, tidak diekspos | `compose/observability.yml`; `tests/unit/test_compose_hardening.py` | ✅ |
| 9 | Eskalasi jaringan antar-container | Satu bridge Compose `karhutla`; belum ada NetworkPolicy/L3 segmentation; dicatat sebagai risiko R-06/R-09 | `docs/topology.md`; `docs/risk-register.md` | ⚠️ Diterima dengan catatan |
| 10 | Demo lokal membuka akses tanpa SSO | Default lokal `AUTH_REQUIRED: ${AUTH_REQUIRED:-true}` + loopback-only; bypass `false` hanya jika disadari via `.env`; dilarang di VPS | `docs/access-matrix.md` bagian pembatasan jaringan demo; `docs/security.md`; `scripts/render_authelia.py` | OK |
| 11 | Kredensial demo lama di riwayat Git | Root cause didokumentasikan; hash dirotasi; file users.yml tidak ter-track; prosedur `git filter-repo` menunggu persetujuan pemilik | `docs/security.md`; config audit `git_history`; `docs/risk-register.md` R-02 | ⚠️ Diterima dengan catatan |
| 12 | Supply chain / dependency | CI menjalankan lint + unit test + gitleaks; image pihak ketiga sebagian `latest` dicatat di risk register R-10/R-12 | `.github/workflows/ci.yml`; `docs/risk-register.md` | ⚠️ Terbuka |
| 13 | Backup/restore tidak teruji | Backup harian, restore drill, checksum, retensi; bukti F-17 tersedia; restart persistence F-01 diuji | `docs/runbooks/`, `evidence/`; `docs/audit-terkini.md` | ✅ |
| 14 | Monitoring kegagalan job/alert | Prefect job metrics, Prometheus alert A/B/C, healthcheck seluruh service, Loki log terpusat | `evidence/F-14-observability.md`, `evidence/F-15-alerts.md`, `evidence/F-01-deployment.md` | ✅ |
| 15 | Kehilangan data saat redeploy/restart | Volume named persisten; prosedur `down` tanpa `-v`; baseline before/after deploy & restart dicek | `evidence/artifacts/f01-restart-persistence-20261219.json` | ✅ |

## Catatan eksekusi

- `gitleaks` tidak terpasang di host lokal saat audit; scan working tree
  dilakukan dengan fallback regex tracked files (0 temuan secret) dan status
  file ter-track diperiksa via `git ls-files`. CI tetap menjalankan
  `gitleaks detect --no-git --source . --redact --exit-code 1`.
- Laporan ini tidak memuat nilai secret; temuan/konfigurasi sensitif hanya
  diringkas sebagai status dan nama path.
