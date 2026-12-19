# F-17 — Recovery, Backup, dan Restore

Tanggal verifikasi: 2026-12-19 (Paket D)
Runbook: `docs/runbooks/recovery.md`.
Bukti artefak: `evidence/artifacts/f17-*`.

## 1. Definisi state dan rencana recovery

State inventory lengkap ada di `docs/runbooks/recovery.md`:

| State | Mekanisme backup / recovery |
|---|---|
| Garage object data (`bronze/`, `silver/`, `gold/`) | `scripts/backup.py` → `garage/` + manifest sha256 per objek; restore `scripts/backup_garage.py restore` ke bucket terisolasi |
| Postgres mart (`gold_*`) | `scripts/backup.py` → `postgres.dump`; `scripts/restore.py` ke DB uji `karhutla_restore` |
| Iceberg canonical + catalog/DB | `scripts/backup.py` → `iceberg/`; `scripts/restore.py` ke `_iceberg_restore` + parity check |
| MLflow backend + artifacts | `scripts/backup.py` → `mlflow/`; `scripts/restore_mlflow.py` ke target terisolasi + validasi SQLite/checksum |
| Prefect state (deployments/SQLite) | Tidak di-backup penuh; deployment didaftarkan ulang via `prefect.yaml`; worker host tetap Task Scheduler |
| Redpanda topic/offset | Tidak di-backup penuh; topik dibuat ulang `redpanda-init`; consumer at-least-once + replay spool; data analitik dari Garage |
| Watermark/heartbeat/spool | State host kecil; watermark dibangun ulang dari event, spool pending di-replay |
| Konfigurasi/secret | `.env`, `users.yml`, `garage.toml`, rendered config tidak di-commit; diprovisikan dari secret store/checkout aman |

RPO target ≤ 24 jam (backup harian 04.30 via task **Karhutla Backup**); RTO
target ≤ 15 menit untuk restore lokal.

## 2. Backup segar & checksum before-after

Perintah:

```powershell
python scripts/backup.py --out backups
```

Backup terbaru: **`backups/20261219T022547Z`** (created
`2026-12-19T02:25:47Z`, git commit `6aff910`). Ringkasan tersimpan di
`evidence/artifacts/f17-backup-manifest-20261219.json` (manifest mentah tetap di
`backups/` yang gitignored):

| Komponen | Isi | Ukuran / checksum |
|---|---|---|
| Postgres | `postgres.dump` | 8.687.156 byte; sha256 `d1381103857b29b80b60...` (nilai penuh di artefak) |
| Iceberg | `iceberg/` | 2.034 file, 120.870.197 byte; `iceberg_tree_sha256` di artefak |
| Garage | `garage/` (seluruh bucket `lakehouse`) | **2.704 objek, 823.120.949 byte**; sha256 per objek di `garage/manifest.json` |
| MLflow | `mlflow/` | **40 file, 9.838.766 byte** (`mlflow.db` + 39 artifact); `mlflow.db` sha256 di artefak |
| Retensi | 7 harian + 4 mingguan | `removed=[]` |

**Perbaikan MLflow ditemukan saat backup:** Compose sebelumnya memakai
`--default-artifact-root /mlflow/artifacts` sehingga artifact client HTTP
tertulis ke path host `E:\mlflow\artifacts`, bukan volume container; backup lama
hanya memuat 1 file (`mlflow.db`). Compose diperbaiki menjadi
`--serve-artifacts --artifacts-destination /mlflow/artifacts`; artifact lama
disalin ke volume container, experiment/run memakai `mlflow-artifacts:/1/...`,
dan backup sekarang memuat 40 file (DB + artifacts).

## 3. Verifikasi restore

### 3a. Postgres + Iceberg

Perintah:

```powershell
python scripts/restore.py --latest --out evidence/artifacts/f17-restore-verification-20261219.json
```

Hasil (`f17-restore-verification-20261219.json`):

- `ok: true`; `rto_seconds: 33.64`; `backup.age_seconds: 163.9` (proxy RPO);
- Postgres DB uji `karhutla_restore`: `gold_cell_daily=317.160`,
  `gold_province_daily=3.420`, `gold_burn_scar_monthly=68`,
  `gold_risk_prediction_daily=8.430` (sama dengan data live);
- Iceberg restore ke `data/gold/_iceberg_restore`: `check_exit=0`, parity 4/4
  `ok=true`, `published_at=2026-12-18T21:35:39.181473+00:00`;
- Cleanup: database `karhutla_restore` di-drop, folder `_iceberg_restore`
  dihapus (`iceberg_restore_removed=True`).

### 3b. Garage

Perintah:

```powershell
python scripts/backup_garage.py restore `
  --backup backups/20261219T022547Z/garage `
  --bucket lakehouse-f17-restore --prefix restore-test/
```

Hasil (`f17-garage-restore-verification-20261219.json`):

- Restore **2.704 objek / 823.120.949 byte** ke bucket uji terisolasi
  `lakehouse-f17-restore` (`rto_seconds` ±85 detik);
- Perbandingan terhadap manifest: `objects_match=true`,
  `bytes_total_match=true`, `missing_count=0`, `extra_count=0`,
  `bytes_mismatch_count=0`;
- Verifikasi checksum sampel sha256 terhadap manifest backup: **28/28 sampel
  cocok** (termasuk objek terbesar lintas prefix); ETag single-part match
  2.474/2.704 (sisanya perbedaan ETag multipart upload, bukan byte — diverifikasi
  lewat sampel sha256);
- Cleanup: seluruh **2.704 objek** bucket uji dihapus, bucket
  `lakehouse-f17-restore` dihapus (`bucket_deleted=true`).

### 3c. MLflow

Script baru `scripts/restore_mlflow.py` (beserta unit test
`tests/unit/test_restore_mlflow.py`) merestore backup ke target terisolasi dan
memvalidasi checksum + SQLite + artifact model version.

Perintah:

```powershell
python scripts/restore_mlflow.py `
  --backup-dir backups/20261219T022547Z/mlflow `
  --target logs/f17_mlflow_restore `
  --out evidence/artifacts/f17-mlflow-restore-verification-20261219.json
```

Hasil (`f17-mlflow-restore-verification-20261219.json`):

- `ok: true`, `checksum_match: true`: sebelum & sesudah restore **40 file /
  9.838.766 byte** dengan sha256 per file identik;
- SQLite `integrity_check: ok`; `experiments=2`, `runs=5`, `metrics=377`,
  `params=39`, `tags=56`, `registered_models=2`, `model_versions=2`;
- Dua model version terdaftar (`karhutla-hotspot-cell-fire-lr` v1 dan
  `karhutla-hotspot-cell-fire-lgbm` v1, status READY) — semua artifact model
  ditemukan di hasil restore (`model_versions_artifact_missing=[]`);
- Target terisolasi `logs/f17_mlflow_restore` dihapus setelah verifikasi.

## 4. Failure & recovery timeline

Skenario terkontrol: hentikan sementara `karhutla-api`, verifikasi kegagalan
`/livez`, start ulang, verifikasi `/livez` + `/health` + row count data.
Bukti `evidence/artifacts/f17-recovery-timeline-20261219.json`:

| Waktu (UTC) | Kejadian |
|---|---|
| 02:32:41.586Z | `controlled_stop_begin` (`docker stop karhutla-api`) |
| 02:32:44.134Z | `stopped` (exit 0) |
| 02:32:48.340Z | `failure_observed` — `/livez` gagal (`WinError 10061` connection refused) |
| 02:32:49.207Z | `start_issued` (`docker start karhutla-api`) |
| 02:32:55.392Z | `livez_200` — API hidup kembali |
| setelah 02:32:55Z | `/health` status `ok`; `row_counts` cell_daily 317.160 / province 3.420 / burn_scar 68; prediksi 8.430; container `Up (healthy)` |

- `recovered=true`; durasi recovery **12,73 detik**; `data_integrity_ok=true`.
- Bukti restart stateful (7 container penting `postgres/garage/redpanda/api/prefect-server/prefect-services/mlflow`
  dan data identik sebelum/sesudah) tersedia di Paket C:
  `evidence/artifacts/f01-restart-persistence-20261219.json`.

## 5. Kesimpulan

Pass criteria F-17 terpenuhi: state inventory + recovery plan terdokumentasi,
backup manifest segar memuat checksum/byte before-after, restore Postgres +
Iceberg + Garage + MLflow terverifikasi, dan failure→recovery timeline tercatat
dengan data utuh. Residual risiko (backup lokal single-host, VM produksi belum,
Prefect/Redpanda state via rebuild/replay, secret dari secret store) dicatat di
`docs/runbooks/recovery.md` dan `docs/risk-register.md`/audit.
