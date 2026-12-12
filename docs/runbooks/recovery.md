# Recovery Runbook

## Backup

```powershell
python scripts/backup.py
```

Jadwalkan di host (bukan di worker Prefect, karena butuh akses Docker):

```cron
# setiap hari 04.30
30 4 * * * cd /opt/karhutla && /usr/bin/env task backup >> logs/backup.log 2>&1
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

Restore Postgres ke database uji dan Iceberg ke folder uji. Untuk drill cepat,
pakai backup terbaru sekaligus (membaca `manifest.json` untuk commit dan waktu
backup):

```powershell
task backup
python scripts/restore.py --latest --out backups/restore-report.json
```

Atau pilih folder backup secara eksplisit:

```powershell
python scripts/restore.py `
  --backup-dir backups/<timestamp> `
  --out backups/restore-report.json
```

Laporan memuat `rto_seconds` (durasi restore), `backup.age_seconds` (proxy RPO),
jumlah baris Postgres, dan hasil parity Iceberg (`check_exit`). Verifikasi yang
diharapkan:

| Tabel | Baris |
|---|---:|
| `gold_cell_daily` | 317.160 |
| `gold_province_daily` | 3.420 |
| `gold_burn_scar_monthly` | 68 |
| `gold_risk_prediction_daily` | 4.716 |

Iceberg `--check` harus `ok` untuk empat tabel. Angka di atas adalah snapshot
2026-11-29; setelah data bertambah, ambil angka terbaru dari laporan restore,
bukan dari tabel ini.

### Hasil drill 2026-12-12

Drill dijalankan dari Postgres lokal hasil build ulang: Bronze/Silver disalin
dari `batch` (Tailscale), November di-backfill di lokal, lalu dbt + publish
Iceberg lokal.

| Tabel | Baris |
|---|---:|
| `gold_cell_daily` | 189.344 |
| `gold_province_daily` | 2.318 |
| `gold_burn_scar_monthly` | 34 |
| `gold_risk_prediction_daily` | 0 (tabel kosong; inferensi belum ada) |

- `ok`: **true**
- RTO: **3,74 detik** (restore Postgres ke `karhutla_restore`)
- Umur backup saat restore: **1,53 detik** (proxy RPO)
- Commit: `7bf078e`; laporan: `backups/restore-report.json`; data terakhir 2026-12-11

Snapshot 2026-11-29 (317.160 / 3.420 / 68 / 4.716) belum ada di mesin ini;
drill untuk snapshot itu tetap harus dijalankan di host yang memilikinya.

## Uji restart

1. Hentikan API: `docker restart karhutla-api`
2. Cek `/health` dan `/predictions/daily`.
3. Hentikan producer/consumer lalu nyalakan lagi.
4. Cek Prometheus target dan freshness.

## RTO dan RPO

- RTO diukur otomatis: lihat `rto_seconds` di `backups/restore-report.json`.
- RPO diproksikan oleh `backup.age_seconds` (selisih waktu backup dibuat vs
  restore dimulai). Untuk RPO sebenarnya, samakan dengan jadwal backup.
- Backup masih dijalankan manual; setelah jadwal backup dipasang (P1-3), RPO
  ditargetkan ≤ 24 jam.
- Simpan laporan drill dan sebutkan commit (`backup.git_commit`) serta
  `published_at` Iceberg saat melaporkan hasil.
