# F-01 — Deployment dan Isolasi Service

Tanggal verifikasi: 2026-12-19 (Paket C)
Lingkungan: Windows, Docker Desktop, branch `dev`.

## Ringkasan hardening

| Area | Perubahan / bukti |
|---|---|
| Healthcheck | Ditambahkan untuk Prometheus, Alertmanager, node-exporter, docker-socket-proxy, Alloy (TCP via bash `/dev/tcp`), Redpanda Console, Prefect Services (koneksi API Prefect), Prefect Worker container, dan Garage WebUI (curl, image tanpa shell). Healthcheck lama dipertahankan. `scripts/verify_deploy.py` memeriksa 20 container long-running + 8 probe HTTP; semua healthcheck hijau. |
| Pengecualian terdokumentasi | **Loki**: image `grafana/loki:3.7.11` tidak punya shell/wget/curl; readiness diverifikasi lewat probe HTTP `http://127.0.0.1:3100/ready` (kadang `503 Ingester not ready` ±1 menit setelah start, lalu `200 ready`). **`redpanda-init`**: job one-shot, expected `Exited (0)`. **Prefect worker lokal**: host Windows via Task Scheduler (bukan container) karena katalog Iceberg SQLite menyimpan path drive Windows; profil `container-worker` tetap tersedia. |
| Resource limit | `mem_limit`/`cpus` diterapkan ke seluruh service long-running pada definisi Compose (20 service aktif di profil lokal + `prefect-worker` pada profil `container-worker`; job one-shot `redpanda-init` dikecualikan): API/Postgres/Prefect Server/MLflow `1g`; Redpanda/Garage `1536m`; Prefect Worker container `2g`; Consumer/Producer/Prefect Services/Alloy/Grafana/Redpanda Console `512m`; Authelia/Caddy/Garage WebUI `256m`; Alertmanager `512m`; node-exporter `128m`; docker-socket-proxy `128m`; Loki/Prometheus `1g`; detail CPU di `docs/runbooks/deploy.md`. Diverifikasi via `docker inspect` (`HostConfig.Memory`/`NanoCpus`) dan `docs/runbooks/deploy.md`. |
| Port & jaringan | Semua port host lokal di-bind `127.0.0.1`: API 8010, Postgres 15432, Caddy 18088/18443, MLflow 15000, Console 18080, Prometheus 9090, Alertmanager 9093, Loki 3100, Alloy 12345, node-exporter 9100, Garage 3900–3903, Garage WebUI 3909, Prefect 4200, Redpanda 19092/9644. docker-socket-proxy tanpa port host; socket Docker `:ro`, `POST=0`. Topologi lengkap di `docs/topology.md`. |
| Topology & inventory | `docs/topology.md` (diagram Mermaid + peran node lokal/VPS + tabel inventory); `docs/architecture.md` diperbarui; inventory lengkap port/volume/healthcheck/limit di `docs/runbooks/deploy.md`. |
| Regression test | `tests/unit/test_compose_hardening.py`: 4 test lulus — healthcheck+resource limit seluruh service, port internal loopback, override lokal loopback, default keamanan/gitignore. |
| Deploy helper | `scripts/verify_deploy.py --output <path>` memeriksa container, healthcheck, dan endpoint API/Prometheus/Alertmanager/Loki/Alloy/Prefect/MLflow. |

## Bukti clean-clone redeploy

Ringkasan terstruktur: `evidence/artifacts/f01-clean-clone-deployment-20261219.json`.

- **Sumber clone:** `https://github.com/prayudahlah/karhutla-data-platform.git`, branch `dev`, commit `f6a1b98` (berisi hardening compose `c3491bb` + perbaikan render script `f6a1b98`).
- **Clone bersih:** `.env` tidak ada di clone (`env_exists_in_clone=False`), lalu `.env`, `infra/authelia/users.yml`, `infra/garage/garage.toml` diprovisikan dari secret store lokal (gitignored; tidak dicetak/di-commit); `scripts/render_authelia.py` dan `scripts/render_alertmanager.py` dijalankan dari clone dan berhasil membuat config. Data host `data/` (813 MB) dan `stream/data/` (2.5 MB) disalin sebagai restore data; 14 named volume Docker tetap digunakan oleh project `karhutla`.
- **Temuan nyata attempt 1 (gagal):** `infra/garage/garage.toml` gitignored belum ada di clone; Docker Desktop membuat direktori di path bind mount sehingga Garage gagal start (`Loading configuration from /etc/garage.toml... Is a directory`). Log: `evidence/artifacts/f01-clean-clone-attempt1-garage-config-missing.txt`. Perbaikan: provisikan `garage.toml` dari secret store/generate sesuai `docs/runbooks/garage-bronze.md` sebelum `up`; runbook `docs/runbooks/deploy.md` diperbarui dengan prasyarat ini.
- **Attempt 1 (gagal setelah build):** stack utama dihentikan dengan `docker compose down` **tanpa `-v`** (14 named volume tetap ada), lalu dari clone bersih dijalankan perintah terdokumentasi `docker compose ... --profile full --profile sso up -d --build`; image api/consumer/producer berhasil dibangun dari source clone dan sebagian besar service start, tetapi `up` berhenti karena Garage unhealthy (`Is a directory`). Log lengkap attempt 1: `evidence/artifacts/f01-clean-clone-attempt1-garage-config-missing.txt`.
- **Attempt 2 (sukses):** setelah `infra/garage/garage.toml` diprovisikan, container Garage di-recreate lalu `up -d` (tanpa build ulang) menyelesaikan start service yang tertunda; semua container long-running start. Log deploy sukses: `evidence/artifacts/f01-clean-clone-deploy-20261219.txt`. Perintah `up -d --build` di runbook tetap merupakan perintah yang benar untuk clone bersih yang sudah menyiapkan seluruh prasyarat sebelum `up`.
- **Verifikasi setelah deploy:** `scripts/verify_deploy.py` → `ok: true`, missing/unhealthy/probe failures kosong; 8 endpoint probe HTTP 200 (Loki sempat `503 Ingester not ready` saat startup, lalu `200`); seluruh healthcheck container hijau. Artifact: `evidence/artifacts/f01-cleanclone-verify-deploy-20261219.json`.
- **Persistensi data setelah deploy:** snapshot baseline sebelum stop vs setelah deploy (field kunci diabaikan umur/timestamp runtime) sama persis (`baseline_equals_after_deploy=true`):
  - API `/health`: `row_counts` cell_daily 317.160 / province_daily 3.420 / burn_scar_monthly 68, snapshot Iceberg sama, prediksi 8.430 baris latest `2026-11-29`;
  - Garage: **2.699 objek / 823.071.166 byte** dan rincian prefix `bronze/`, `silver/`, `gold/` sama;
  - Postgres: 317.160 / 3.420 / 68 / 8.430 baris;
  - Prefect: 6 deployment sama (id+nama); MLflow experiments sama.
  - Snapshot: `f01-cleanclone-baseline-20261219.json`, `f01-cleanclone-after-deploy-20261219.json`.

## Bukti restart persistence

- Container penting di-restart: `postgres`, `garage`, `redpanda`, `api`, `prefect-server`, `prefect-services`, `mlflow` (daftar di `f01-restart-persistence-20261219.json`).
- Setelah healthcheck kembali hijau, `scripts/verify_deploy.py` → `ok: true` (`f01-restart-verify-deploy-20261219.json`).
- Snapshot setelah restart dibandingkan dengan baseline dan setelah deploy: **sama persis** (`baseline_equals_after_restart=true`, `baseline_equals_after_deploy=true`), termasuk API row counts/snapshot, Garage 2.699 objek/823.071.166 byte, Postgres 4 tabel, 6 deployment Prefect, dan MLflow experiments. Artifact: `f01-restart-persistence-20261219.json`, `f01-restart-after-20261219.json`.

## Cleanup & pemulihan stack utama

- Stack clone di-down **tanpa `-v`**, direktori clone temp dihapus (termasuk `.env` salinan); tidak ada file clone tertinggal di repo.
- Stack utama dinyalakan kembali dari `E:\karhutla-data-platform` dengan urutan terdokumentasi (render config + `docker compose ... --profile full --profile sso up -d --no-build`) setelah menghentikan clone.
- Verifikasi pasca-restore: `ok: true` (`f01-post-restore-verify-deploy-20261219.json`), data identik dengan baseline (`baseline_equals_post_restore=true`, `f01-post-restore-comparison-20261219.json`), API `/health` 200, group `bronze-firms` Stable lag 0 pada 3 partisi, task Windows `Karhutla Prefect Worker` Running, 3 task backup/gold Ready.
- Catatan jujur: clean-clone deploy diuji di Docker Desktop lokal, belum di VM produksi terpisah; setelah uji clean clone ada perubahan kecil berikutnya pada audit `run_id` API + dokumen/evidence (tidak mengubah definisi Compose/topologi). Prefect worker host tetap berada di luar Compose lokal dan menunjuk ke checkout utama.

## Validasi akhir Paket C

- `pytest tests/unit -q --disable-warnings` ? **exit 0** (583 test function / 63 berkas)
- `ruff check .` ? bersih
- `scripts/check_docs_numbers.py` ? 9/9 cocok
- `docker compose ... config --quiet` ? valid
- `scripts/verify_deploy.py` ? `ok: true` pada stack utama setelah pemulihan (lihat `f01-final-verify-deploy-20261219.json`)

## File & artefak utama

- `compose/observability.yml`, `compose/vps-stream.yml`, `compose/vps-batch.yml`, `compose/vps-core.yml`, `compose/vps-portal.yml`, `compose/local.override.yml`
- `src/serving/request_log.py`, `src/serving/audit.py`, `src/serving/routers/*.py`
- `scripts/verify_deploy.py`, `scripts/render_authelia.py`, `scripts/render_alertmanager.py`
- `docs/topology.md`, `docs/runbooks/deploy.md`, `docs/architecture.md`
- `tests/unit/test_compose_hardening.py`
- Artefak: `f01-baseline-20261219.json`, `f01-after-hardening-20261219.json`, `f01-compose-hardening-20261219.json`, `f01-cleanclone-*`, `f01-restart-*`, `f01-post-restore-*`, `f01-clean-clone-deployment-20261219.json`, `f01-clean-clone-deploy-20261219.txt`, `f01-clean-clone-attempt1-garage-config-missing.txt`.
