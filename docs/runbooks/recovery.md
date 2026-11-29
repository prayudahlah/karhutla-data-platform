# Recovery Runbook

## Backup

```powershell
python scripts/backup.py
```

Output di `backups/<timestamp>/`:

- `postgres.dump`
- `iceberg/`
- `manifest.json`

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
| `gold_cell_daily` | 88.890 |
| `gold_province_daily` | 1.140 |
| `gold_burn_scar_monthly` | 68 |
| `gold_risk_prediction_daily` | 1.192 |

Iceberg `--check` harus `ok` untuk empat tabel.

## Uji restart

1. Hentikan API: `docker restart karhutla-api`
2. Cek `/health` dan `/predictions/daily`.
3. Hentikan producer/consumer lalu nyalakan lagi.
4. Cek Prometheus target dan freshness.

## RTO dan RPO

- RTO lokal: sekitar 30 menit untuk restore Postgres + Iceberg.
- RPO: mengikuti jadwal backup; saat ini backup dijalankan manual.
