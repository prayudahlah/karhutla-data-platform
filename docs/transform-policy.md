# Transform Policy — Merge FIRMS, Incremental Silver, Backfill

Dokumen ini melengkapi `docs/streaming-policy.md` untuk F-03.

## 1. Policy merge FIRMS NRT -> standard (SP)

Satu hotspot diidentifikasi oleh `event_id` (hash koordinat + waktu akuisisi +
satelit). Sumber FIRMS dapat mengirim event yang sama dalam versi near-real-time
(`*_NRT`) dan versi standard processing (`*_SP`). Aturan merge:

| Prioritas | Jenis sumber | Rank | Alasan |
|---|---|---:|---|
| 1 | Standard processing (`*_SP`) | 0 | Kualitas radiometri/geolokasi sudah final |
| 2 | Sumber non-NRT lain (bukan `*_NRT`) | 1 | Dianggap lebih matang dari NRT |
| 3 | Near-real-time (`*_NRT`) | 2 | Cepat tetapi bisa direvisi |

Tie-break di dalam rank yang sama:
1. `ingested_at` terbaru (`desc nulls last`)
2. `source_file` terbesar (`desc`)

Implementasi:
- Macro dbt `dbt/macros/firms_source_priority.sql` dipakai di
  `dbt/models/silver/firms_hotspot.sql`.
- Jalur incremental `src/batch/silver/incremental.py` memakai ekspresi rank yang
  sama (`FIRMS_SOURCE_PRIORITY_SQL`).
- Bronze tetap menyimpan semua versi (termasuk NRT lama) untuk audit/replay;
  hanya Silver final yang memilih satu baris per `event_id`.

Jika suatu saat standard processing dirilis untuk event yang sebelumnya NRT,
cukup ingest/backfill sumber `*_SP` ke Bronze lalu jalankan rebuild partisi
tanggal terkait (`python -m batch.silver.incremental --dataset firms_hotspot
--dates YYYY-MM-DD`); baris Silver akan otomatis memakai versi SP.

## 2. Silver incremental per partisi tanggal

`dbt` dengan materialization `external` menulis ulang seluruh tabel. Untuk
backfill/revisi kecil tersedia jalur incremental:

```bash
python -m batch.silver.incremental --dataset firms_hotspot --dates 2026-11-29
python -m batch.silver.incremental --changed-only
task silver-incremental -- --changed-only
```

Prinsip:
- Partisi normalized yang diproses: `firms/dataset=hotspot/date=YYYY-MM-DD`,
  `open_meteo/dataset=weather`, `open_meteo/dataset=air_quality`.
- Hanya partisi tanggal yang diminta/berubah yang dihitung ulang; file partisi
  tanggal lain tidak disentuh.
- Output ditulis atomik ke `<published>/<dataset>/date=YYYY-MM-DD/data_0.parquet`
  (temporary di folder yang sama lalu `replace`).
- State fingerprint normalized + row count + sha256 output disimpan di
  `data/silver/_state/incremental.json`; `--changed-only` melewati partisi yang
  fingerprint-nya tidak berubah.
- Aturan dedup sama dengan dbt:
  - FIRMS: `event_id` + prioritas sumber/`ingested_at`/`source_file`.
  - Open-Meteo: `province, city, ts_utc` + `ingestion_timestamp` terbaru lalu
    `run_id` terbesar.

## 3. Backfill dan retry

- Backfill FIRMS/Open-Meteo memakai kunci objek deterministik per periode
  (`period=YYYY-MM` / `ingest_date=YYYY-MM-DD`); menjalankan ulang bulan yang
  sama tanpa `--overwrite` akan mencatat `skipped` untuk objek yang sudah ada
  dan menulis manifest baru (overwrite manifest untuk `run_id` yang sama).
- Manifest ditulis dengan `overwrite=True` agar retry dengan `run_id` sama tidak
  gagal karena manifest lama sudah ada.
- Retry HTTP tersedia di klien Open-Meteo/FIRMS; kegagalan job tercatat sebagai
  status failed di Prefect/manifest dan dapat diulang dengan perintah yang sama.

## 4. Bukti terkait

- `evidence/F-02-openmeteo-bronze.md`
- `evidence/F-03-backfill.md`
- `evidence/artifacts/f03-silver-incremental-20261219.json`
- `evidence/artifacts/f03-backfill-idempotency-20261219.json`
- `evidence/artifacts/f02-scheduled-runs-20261219.json`
- `evidence/artifacts/f02-raw-idempotency-20261219.json`
- `evidence/artifacts/f02-failure-retry-20261219.json`
