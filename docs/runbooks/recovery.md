# Recovery Runbook

Diperbarui: 2026-12-19 (Paket D — F-17). Bukti drill terbaru:
`evidence/F-17-recovery.md` dan `evidence/artifacts/f17-*`.

## 1. State inventory (yang harus dipertahankan)

| State | Lokasi | Backup/restore | Recovery bila hilang |
|---|---|---|---|
| Object data Bronze/Silver/Gold | Garage bucket `lakehouse` (`s3://lakehouse`) | `scripts/backup.py` (`garage/`, manifest + sha256 per objek); restore `scripts/backup_garage.py restore` | Restore objek dari backup; atau rebuild Silver/Gold dari Bronze dengan normalizer + dbt |
| Mart serving | Postgres `gold_cell_daily`, `gold_province_daily`, `gold_burn_scar_monthly`, `gold_risk_prediction_daily` | `scripts/backup.py` (`postgres.dump`); `scripts/restore.py` ke DB uji `karhutla_restore` lalu `sync_marts`/restore | Restore dump Postgres atau bangun ulang dari Iceberg (`serving.sync_marts`) |
| Iceberg canonical + catalog/DB | `data/gold/_iceberg` (catalog SQLite + warehouse Parquet) | `scripts/backup.py` (`iceberg/`); `scripts/restore.py` ke `_iceberg_restore` + parity check | Restore folder Iceberg; atau publish ulang dari Parquet Gold (`batch.gold.publish`) |
| Model registry + artifacts MLflow | volume `karhutla-mlflow-data` (`/mlflow/mlflow.db` + `/mlflow/artifacts`) | `scripts/backup.py` (`mlflow/`); verifikasi/restore `scripts/restore_mlflow.py` ke target terisolasi | Restore folder MLflow; daftar ulang model dari artifact lokal `data/gold/models` bila perlu |
| Artefak model/ML lokal | `data/gold/models/`, `mlruns/` | ikut data host/backup opsional; artifact MLflow sudah di volume | `mlruns` dapat disinkronkan ulang via `scripts/sync_mlflow_experiments.py` |
| Prefect state (deployments/SQLite) | volume `karhutla-prefect-data` | Tidak termasuk `backup.py` (state orkestrasi dapat dibangun ulang) | Daftarkan ulang deployment via `prefect.yaml` / task; host worker tetap Task Scheduler |
| Redpanda topic config, offsets, broker data | volume `karhutla-redpanda-data` | Tidak termasuk `backup.py` (transient, retensi topik 7/14 hari) | Topik dibuat ulang oleh `redpanda-init`; consumer at-least-once + replay spool `stream/src/replay_spool.py`; Gold/Silver dibangun dari Garage |
| Watermark/heartbeat/spool producer | `data/batch/state/`, `stream/data/` | State host kecil; salin bersama data host bila perlu | Watermark dibangun ulang dari event; spool pending di-replay |
| Konfigurasi & secret | `.env`, `infra/authelia/users.yml`, `infra/garage/garage.toml`, rendered config (gitignored) | **Tidak di-commit/di backup otomatis**; simpan di secret store/password manager | Provision ulang dari secret store sebelum `docker compose up` (lihat `docs/runbooks/deploy.md`) |

Prinsip: `backups/` dan seluruh secret tidak pernah di-commit. Backup berisi
kredensial Garage? Manifest hanya metadata path/byte/checksum; file dump/objek
tetap di folder `backups/` yang gitignored.

## 2. Backup

```powershell
python scripts/backup.py --out backups
```

Output `backups/<timestamp>/` berisi `postgres.dump`, `iceberg/`, `garage/`
(termasuk `manifest.json` per objek dengan sha256), `mlflow/` (SQLite +
artifacts), dan `manifest.json` (git commit, waktu, jumlah objek/byte, retensi).

Retensi default: 7 harian + 4 mingguan. Jadwal Windows: task **Karhutla Backup**
harian 04.30 (`scripts/install_schedules.ps1`). Verifikasi manual:

```powershell
schtasks /Query /TN "Karhutla Backup"
python scripts/backup.py --out backups
```

## 3. Restore dan verifikasi

### Postgres + Iceberg

```powershell
python scripts/restore.py --latest --out backups/restore-report.json
```

Restore Postgres ke database uji `karhutla_restore` dan Iceberg ke
`data/gold/_iceberg_restore`, lalu parity check 4 tabel. Pastikan `ok=true`,
`check_exit=0`, row count sesuai snapshot aktif (saat ini 317.160 / 3.420 / 68 /
8.430). Bersihkan setelah drill:

```powershell
docker exec karhutla-postgres psql -U karhutla -d postgres -c 'drop database if exists "karhutla_restore"'
Remove-Item -Recurse -Force data\gold\_iceberg_restore
```

### Garage

```powershell
python scripts/backup_garage.py restore `
  --backup backups/<stamp>/garage `
  --bucket lakehouse-f17-restore `
  --prefix restore-test/
```

Verifikasi jumlah objek/byte sama dengan manifest backup dan checksum sampel
sha256 terhadap `backups/<stamp>/garage/manifest.json`; setelah selesai hapus
bucket uji (`lakehouse-f17-restore`) agar tidak tertinggal. Jangan restore ke
bucket `lakehouse` produksi tanpa rencana rollback.

### MLflow

```powershell
python scripts/restore_mlflow.py `
  --backup-dir backups/<stamp>/mlflow `
  --target backups/mlflow-restore `
  --out backups/mlflow-restore-report.json
```

Script menyalin backup ke target terisolasi, membandingkan checksum semua file,
menjalankan `PRAGMA integrity_check` SQLite, menghitung tabel
`experiments/runs/metrics/params/tags/registered_models/model_versions`, dan
memastikan artifact setiap model version tersedia. Hapus folder target setelah
drill.

## 4. Uji restart / failure timeline

- Failure terkontrol: hentikan `karhutla-api` (`docker stop karhutla-api`),
  catat timestamp stop, verifikasi `/livez` gagal/connection refused, jalankan
  kembali (`docker start karhutla-api`), tunggu `/livez` 200, lalu cek `/health`
  dan row count data.
- Stateful restart: restart `postgres`, `garage`, `redpanda`, `api`,
  `prefect-server`, `prefect-services`, `mlflow` (Paket C: lihat
  `evidence/artifacts/f01-restart-persistence-20261219.json`) dan bandingkan
  snapshot data sebelum/sesudah.
- Jangan menjalankan `docker compose down -v` pada stack berisi data tanpa
  backup terverifikasi.

## 5. Hasil drill terbaru (2026-12-19)

Backup **`backups/20261219T022547Z`** (commit `6aff910`):

| Komponen | Ukuran / checksum |
|---|---|
| Postgres dump | 8.687.156 byte; sha256 `d1381103857b29b8...` (lihat `f17-backup-manifest-20261219.json`) |
| Iceberg | 2.034 file, 120.870.197 byte; hash tree `iceberg_tree_sha256` di artefak manifest |
| Garage | 2.704 objek, 823.120.949 byte; sha256 per objek di manifest Garage |
| MLflow | 40 file, 9.838.766 byte (SQLite 1 + artifacts 39), `mlflow.db` sha256 tercatat |

Hasil restore & verifikasi:

- **Postgres + Iceberg:** `ok=true`, RTO **33,64 detik**, row count
  `gold_cell_daily=317.160`, `gold_province_daily=3.420`,
  `gold_burn_scar_monthly=68`, `gold_risk_prediction_daily=8.430`; parity
  Iceberg `check_exit=0` untuk 4 tabel. Laporan:
  `evidence/artifacts/f17-restore-verification-20261219.json`.
- **Garage:** restore 2.704 objek / 823.120.949 byte ke bucket uji
  `lakehouse-f17-restore`; jumlah objek/byte sama dengan manifest; 28 sampel
  checksum sha256 (termasuk objek terbesar lintas prefix) cocok dengan backup;
  bucket uji sudah dihapus. Artefak:
  `evidence/artifacts/f17-garage-restore-verification-20261219.json`.
- **MLflow:** restore ke target terisolasi; 40 file / 9.838.766 byte checksum
  sama sebelum-sesudah; SQLite `integrity_check=ok`; 2 experiments, 5 runs,
  377 metrics, 39 params, 56 tags, 2 registered models, 2 model versions, semua
  artifact model version ditemukan. Artefak:
  `evidence/artifacts/f17-mlflow-restore-verification-20261219.json`.
- **Failure timeline API:** stop terkontrol 02:32:44Z, `/livez` gagal teramati
  02:32:48Z, start 02:32:49Z, `/livez` 200 pada 02:32:55Z (recovery 12,73 dtk),
  `/health` `ok` dengan row count utuh. Artefak:
  `evidence/artifacts/f17-recovery-timeline-20261219.json`.

**Catatan perbaikan MLflow (Paket D):** Compose MLflow sebelumnya memakai
`--default-artifact-root /mlflow/artifacts` sehingga artifact dari client HTTP
tertulis ke path lokal host (`E:\mlflow\artifacts`), bukan volume container.
Sekarang memakai `--serve-artifacts --artifacts-destination /mlflow/artifacts`;
artifact diproksikan server ke volume `karhutla-mlflow-data` dan ikut ter-backup
(pada backup di atas 40 file vs sebelumnya hanya 1 file DB).

## 6. RPO/RTO target

- **RPO target ≤ 24 jam** dengan backup harian 04.30 (task **Karhutla Backup**);
  `backup.age_seconds` di laporan restore adalah proxy umur backup.
- **RTO target ≤ 15 menit** untuk restore lokal; drill terbaru 33,64 detik
  (Postgres + Iceberg); total drill termasuk Garage + MLflow dijalankan pada
  2026-12-19.
- Residual: backup berada di disk lokal yang sama dengan data (belum off-site);
  VM produksi terpisah belum diuji; state Prefect/Redpanda tidak di-backup
  penuh dan dipulihkan lewat rebuild/replay; secret harus diprovisikan dari
  secret store.
