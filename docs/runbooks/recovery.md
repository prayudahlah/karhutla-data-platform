# Recovery Runbook

## Backup

```powershell
python scripts/backup.py
```

Output di `backups/<timestamp>/`:

- `postgres.dump`
- `iceberg/`
- `manifest.json`

## Backup Garage

```powershell
python scripts/backup_garage.py backup --prefix silver/firms
```

Contoh restore ke bucket uji:

```powershell
python scripts/backup_garage.py restore `
  --backup backups/<stamp>/garage `
  --bucket lakehouse-restore `
  --prefix restore-test/
```

Manifest Garage menyimpan bucket, prefix, jumlah objek, ukuran, dan daftar
objek. Jangan menyimpan access key/secret di manifest.

## Restore

Restore Postgres ke database uji dan Iceberg ke folder uji:

```powershell
python scripts/restore.py `
  --postgres backups/<timestamp>/postgres.dump `
  --iceberg backups/<timestamp>/iceberg
```

Verifikasi yang diharapkan:

| Tabel | Baris |
|---|---:|
| `gold_cell_daily` | 317.160 |
| `gold_province_daily` | 3.420 |
| `gold_burn_scar_monthly` | 68 |
| `gold_risk_prediction_daily` | 4.716 |

Iceberg `--check` harus `ok` untuk empat tabel.

## Uji restart

1. Hentikan API: `docker restart karhutla-api`
2. Cek `/health` dan `/predictions/daily`.
3. Hentikan producer/consumer lalu nyalakan lagi.
4. Cek Prometheus target dan freshness.

## RTO dan RPO

- RTO lokal: sekitar 30 menit untuk restore Postgres + Iceberg.
- RPO: mengikuti jadwal backup; saat ini backup dijalankan manual.
