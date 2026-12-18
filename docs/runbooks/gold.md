# Runbook — Gold Refresh dan Maintenance

Panduan operasional Gold: build, publish Iceberg, parity, expire, dan backup.

## Prasyarat

- Silver sudah dibangun (`task dbt-build` atau flow Silver).
- `dbt/profiles.yml` tersedia.
- `pyiceberg` terpasang (`pip install -e ".[dev]"`).
- Untuk Garage: `ICEBERG_WAREHOUSE=s3://lakehouse/gold/iceberg` dan
  `GARAGE_*` di `.env` terisi. Default lokal: `data/gold/_iceberg/warehouse`.

## Refresh harian

```bash
task gold-refresh
python -m batch.gold.publish --check
python -m batch.gold.publish --verify
```

`gold-refresh` = `gold-build` → `gold-publish --strict`.

- `--strict` menulis Iceberg, menjalankan parity Parquet vs Iceberg, lalu
  menulis `publish_state.json` dan `current.json`.
- Kalau parity gagal, `current.json` **tidak** berubah; serving tetap snapshot
  lama.
- `--check` membandingkan ulang tanpa menulis.
- `--verify` menampilkan jumlah baris dan snapshot per tabel.

## Maintenance mingguan

```bash
task gold-maintenance
```

Isinya:

1. `--expire --retention-days 30 --min-snapshots 2`
2. `--backup data/gold/_iceberg_backup`
3. `--verify`

Backup katalog SQLite + warehouse. Simpan 7 salinan harian/mingguan; hapus
yang lebih lama secara manual atau lewat cron.

## Jadwal

### Linux (cron)

```cron
# refresh Gold setiap hari 03.00
0 3 * * * cd /opt/karhutla && /usr/bin/env task gold-refresh >> logs/gold-refresh.log 2>&1

# maintenance setiap Minggu 04.00
0 4 * * 0 cd /opt/karhutla && /usr/bin/env task gold-maintenance >> logs/gold-maintenance.log 2>&1
```

Jika `task` tidak tersedia, pakai perintah langsung:

```cron
0 3 * * * cd /opt/karhutla && python -m batch.gold.publish --table all --mode full --strict >> logs/gold-refresh.log 2>&1
```

### Windows Task Scheduler (lokal)

Buat dua task:

1. **Gold Refresh**, harian 03.00:
   `cmd /c cd /d F:\path\karhutla-data-platform && python -m batch.gold.publish --table all --mode full --strict`
2. **Gold Maintenance**, mingguan:
   `cmd /c cd /d F:\path\karhutla-data-platform && python -m batch.gold.publish --expire --retention-days 30 --min-snapshots 2 && python -m batch.gold.publish --backup data\gold\_iceberg_backup`

### Prefect (default)

Flow `flows/batch_daily.py` sudah tersedia dengan dua deployment:

| Deployment | Jadwal | Isi |
|---|---|---|
| `gold-daily` | 03.00 WIB setiap hari | katalog → publish Iceberg (`--strict`) → sync Postgres |
| `gold-maintenance-weekly` | Minggu 05.00 WIB | expire snapshot → backup Iceberg → verify |

Flow **tidak** memanggil dbt. Build Parquet Gold tetap lewat `task gold-build`
(manual atau cron). Backup Postgres (`task backup`) juga tetap di host karena
butuh akses Docker, bukan dari worker Prefect.

Daftarkan deployment: `prefect deploy --all`.

Status lokal 2026-12-12: 6 deployment terdaftar di Prefect (port host
`PREFECT_HOST_PORT`, default 4200; scheduler berjalan sebagai container
`prefect-services`). Di Windows, jadwal operasional dijalankan Task Scheduler
agar tidak bergantung pada scheduler Prefect lokal:

| Task | Jadwal |
|---|---|
| `Karhutla Gold Daily` | 03.00 setiap hari |
| `Karhutla Gold Maintenance` | Minggu 05.00 |
| `Karhutla Backup` | 04.30 setiap hari |
| `Karhutla Prefect Worker` | dicek tiap 15 menit + autostart Startup |

Pasang dengan `scripts/install_schedules.ps1` dan
`scripts/install_worker_startup.ps1`. Task dibuat dengan opsi
start-on-battery agar tetap jalan saat laptop memakai baterai.

## Mirror Gold/ML ke Garage

Gold canonical lokal tetap di `data/gold/_iceberg` (dipakai worker Windows),
sedangkan Garage menyimpan mirror lengkap data Gold dan artefak ML:

| Prefix Garage (`lakehouse`) | Isi |
|---|---|
| `gold/iceberg/` | Iceberg v2: `cell_daily`, `province_daily`, `burn_scar_monthly`, `risk_prediction_daily` (katalog mirror SQLite lokal `data/gold/_iceberg_garage`) |
| `gold/published/` | Parquet Gold + fitur ML: `hotspot_cell_day`, `hotspot_cell_day_labeled`, `ml_feature_cell_day`, `ml_feature_province_day`, `cell_daily`, `province_daily`, `burn_scar_monthly`, `risk_prediction_daily` |
| `gold/models/` | Artefak model, metrik, dan analisis ML (`data/gold/models`) |
| `gold/splits/` | Manifest split temporal ML |
| `gold/manifests/` | Manifest tabel fitur ML |

Perintah:

```bash
task gold-sync-garage          # Iceberg + Parquet + models/splits/manifests
task gold-verify-garage        # parity Iceberg Garage vs Parquet lokal
python -m batch.gold.garage_sync all --clean   # reset warehouse mirror lalu publish ulang
python -m batch.gold.garage_sync parquet
python -m batch.gold.garage_sync ml
```

- `flows/batch_daily.py` (`gold-daily`) dan `flows/ml_inference.py`
  (`ml-inference-daily`) ikut memperbarui mirror Garage secara otomatis.
- Jika `publish_state.json` lokal dan mirror sama, publish Iceberg full dilewati
  agar tidak menulis ulang seluruh tabel; sync Parquet tetap idempotent
  (file dengan ETag/size sama dilewati).
- `--clean` menghapus prefix `gold/iceberg/` dan katalog mirror lokal, lalu
  publish ulang 4 tabel (dipakai untuk membuang artefak tes lama
  `garage_test_*`).

## Kalau gagal

| Gejala | Tindakan |
|---|---|
| `ParityError` saat publish | jangan lanjut; periksa `--check`; build ulang Gold; publish lagi |
| `current.json` tidak berubah | serving tetap snapshot lama; tidak ada data setengah jadi |
| Catalog hilang | restore dari backup: `python -m batch.gold.publish --restore <dir>` lalu `--verify` |
| Snapshot menumpuk | jalankan `--expire --retention-days 30 --min-snapshots 2` |
| Warehouse Garage tidak bisa diakses | cek `GARAGE_ENDPOINT`, kredensial, region, path-style |

## Bukti

- `evidence/F-07-iceberg.md`
- `evidence/artifacts/iceberg-publish-state.json`
- `evidence/artifacts/iceberg-current.json`
- `evidence/artifacts/iceberg-check.json`

## Batasan

- Katalog canonical utama dan worker Windows masih memakai warehouse lokal
  (`data/gold/_iceberg`) karena metadata SQLite menyimpan path drive Windows.
  Garage saat ini adalah mirror lengkap Gold/ML yang diverifikasi parity-nya.
- Serving membaca Postgres hasil `sync_marts`; baseline ML same-day masih
  membaca Parquet `hotspot_cell_day`, sedangkan model D-D+2 membaca
  `cell_daily` dari salinan kerja lokal (isinya sudah dimirror ke Garage).
  `current.json` adalah pointer Gold canonical, bukan pointer konsumen.
