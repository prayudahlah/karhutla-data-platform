# F-07 — Iceberg v2 sebagai Jalur Resmi Gold

Status: data asli, 21 November 2026. Branch `feat/gold-layer`.

> Catatan 29 November 2026: build ulang mencakup 1 September–29 November 2026
> dengan 317.160 `cell_daily`, 3.420 `province_daily`, dan 68
> `burn_scar_monthly`. Artefak dan snapshot di dokumen ini berasal dari run
> 21 November 2026; `risk_prediction_daily` tidak termasuk dalam run F-07.

## Data yang dipakai

Bukan fixture. Ini Gold hasil `dbt build --select tag:gold` dari Silver
Sep–Nov 2026:

| Tabel | Baris |
|---|---|
| `cell_daily` | 95.360 |
| `province_daily` | 1.216 |
| `burn_scar_monthly` | 34 |

## Perintah

```bash
task gold-build
python -m batch.gold.publish --table all --mode full --strict --run-id evidence-1
python -m batch.gold.publish --table all --mode full --strict --run-id evidence-2
python -m batch.gold.publish --table province_daily --mode upsert --date 2026-09-20 --strict --run-id evidence-3
python -m batch.gold.publish --check
python -m batch.gold.publish --verify
python -m batch.gold.publish --schema-evolution-demo
python -m batch.gold.publish --backup data/gold/_iceberg_evidence_backup
python -m batch.gold.publish --restore data/gold/_iceberg_evidence_backup
```

## Hasil

| Langkah | Hasil |
|---|---|
| Publish penuh pertama | 1 snapshot per tabel |
| Publish penuh kedua | 3 snapshot per tabel (`delete` + `append`) |
| Upsert `province_daily` 2026-09-20 | 7 snapshot; paritas tetap benar |
| `--check` | `ok: true` untuk ketiga tabel |
| `--verify` | 95.360 / 1.216 / 34 baris |
| Schema evolution | `id,label` → `id,label,note` |
| Backup/restore | `--verify` setelah restore sama |

`current.json` setelah upsert menunjuk snapshot ketiga tabel:

```json
{
  "run_id": "evidence-3",
  "published_at": "2026-11-21T08:18:01.182790+00:00",
  "snapshots": {
    "cell_daily": 5730114291177768438,
    "province_daily": 1135712900791749098,
    "burn_scar_monthly": 8954783690607722154
  }
}
```

Paritas Parquet vs Iceberg (checksum minimum):

| Tabel | Baris | Checksum |
|---|---|---|
| `cell_daily` | 95.360 | hotspot 486.238 |
| `province_daily` | 1.216 | hotspot 486.238; scar 721.226 (jumlah kumulatif harian) |
| `burn_scar_monthly` | 34 | scar 36.916 |

Angka di tabel ini adalah snapshot publish pertama (bukti artefak), bukan angka
terkini. Jumlah terkini ada di `README.md`, `docs/architecture.md`, dan
`docs/roadmap-gold.md` (cell_daily 317.160, burn_scar_monthly 68, scar 36.924
piksel).

## Artefak

- `evidence/artifacts/iceberg-publish-1.json`
- `evidence/artifacts/iceberg-publish-2.json`
- `evidence/artifacts/iceberg-upsert.json`
- `evidence/artifacts/iceberg-check.json`
- `evidence/artifacts/iceberg-verify.json`
- `evidence/artifacts/iceberg-publish-state.json`
- `evidence/artifacts/iceberg-current.json`
- `evidence/artifacts/iceberg-schema-evolution.json`
- `evidence/artifacts/iceberg-backup.json`
- `evidence/artifacts/iceberg-restore.json`
- `evidence/artifacts/iceberg-verify-after-restore.json`
- `evidence/artifacts/iceberg-expire.json`

## Retensi

`--expire --retention-days 30 --min-snapshots 2` dijalankan pada data asli.
Karena semua snapshot dibuat hari ini, tidak ada yang lebih tua dari 30 hari,
jadi hasilnya `before = after` (3 / 7 / 3). Unit test
`test_expire_keeps_min_snapshots` membuktikan expire benar-benar mengurangi
snapshot dengan `--retention-days 0 --min-snapshots 1` dan menyisakan minimal
satu snapshot.

Perintah maintenance:

```bash
task gold-maintenance
```

## Batasan yang masih terbuka

1. Warehouse yang dipakai bukti ini adalah **lokal**
   (`data/gold/_iceberg_evidence`). Integration test
   `tests/integration/test_iceberg_garage.py` tersedia, tetapi belum dijalankan
   karena Garage belum dikonfigurasi. Kontrak dan ADR menyebut warehouse lokal
   sampai test itu lolos.
2. `--expire` dan `--backup` sudah bisa dijalankan dan diuji. Urutan
   operasionalnya ada di `docs/runbooks/gold.md` (`task gold-maintenance`);
   deployment cron/Prefect belum dipasang.
3. Serving sekarang membaca Postgres yang disalin dari Iceberg (`sync_marts`);
   API memakai Postgres bila `DATABASE_DSN` diisi. ML same-day masih membaca
   Parquet; model D-D+2 membaca `cell_daily`.

## Kesimpulan

Untuk F-07, bukti snapshot/upsert/schema evolution/backup/expire sudah berdiri
di atas data asli 95.360 baris, bukan fixture. Yang belum ditutup adalah
Garage, penjadwalan expire/backup, dan migrasi konsumen.

## Update 19 Des 2026 ? Snapshot aktif 2026-11-29 (Paket E)

- `python -m batch.gold.publish --check` exit 0; `current.json` menunjuk
  `published_at=2026-12-18T21:35:39.181473+00:00` dengan **4 snapshot** (termasuk
  `risk_prediction_daily`), row count aktif: `cell_daily=317.160`,
  `province_daily=3.420`, `burn_scar_monthly=68`, `risk_prediction_daily=8.430`.
- Bukti artefak terbaru: `evidence/artifacts/f07-iceberg-current-20261219.json`
  (check output + pointer current + publish_state); bukti historis snapshot/upsert/
  schema evolution/expire/backup-restore 21 Nov tetap di atas.
- Integration test `tests/integration/test_iceberg_garage.py` PASS pada 19 Des
  2026 (lihat F-18) ? menjawab batasan lama "belum dijalankan karena Garage belum
  dikonfigurasi"; warehouse mirror Garage tersedia (`s3://lakehouse/gold/iceberg`).
- Catatan: bukti expiry snapshot lama dan backup/restore Iceberg tetap valid
  secara historis; belum ada snapshot yang lebih tua dari 30 hari untuk di-expire
  pada snapshot aktif saat ini.
