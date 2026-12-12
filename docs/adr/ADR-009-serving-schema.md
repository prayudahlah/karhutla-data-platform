# ADR-009 — Skema serving: create/replace, bukan migrasi Alembic

Status: **diterima** · Tanggal: 2026-12-12

## Konteks

`serving.sync_marts` menyalin empat mart Gold dari snapshot Iceberg aktif ke
Postgres lewat DuckDB:

```
CREATE OR REPLACE TABLE pg.<schema>.gold_<mart> AS SELECT * FROM <arrow>
```

Skema tabel mengikuti Arrow hasil scan Iceberg, yang berasal dari dbt/Parquet
Gold. Tidak ada tabel milik aplikasi: API hanya membaca, tidak menulis. Karena
itu skema berubah ketika Gold berubah (kolom baru, tipe berubah), bukan lewat
serangkaian migrasi kolom.

Audit mencatat tidak ada versioning skema dan menawarkan dua jalan: Alembic,
atau dokumentasikan strategi create/replace.

## Keputusan

Kami memilih **create/replace yang didokumentasikan**, bukan Alembic, untuk
tabel `gold_*`.

Alasan:

1. Tabel adalah cermin snapshot Iceberg; sumber kebenaran skema ada di
   `docs/data-contracts/*.yml` dan `dbt/`, bukan di kode aplikasi.
2. `sync_marts` butuh menulis ulang tabel penuh agar konsisten dengan
   `current.json`; migrasi inkremental akan menduplikasi logika skema.
3. Tidak ada data yang ditulis aplikasi ke Postgres, jadi tidak ada risiko
   kehilangan data pengguna saat tabel dibangun ulang.
4. Satu pernyataan `CREATE OR REPLACE TABLE` berjalan dalam transaksi Postgres;
   pembaca melihat versi lama atau baru, bukan tabel setengah jadi.

## Konsekuensi

- Setiap sync membangun ulang tabel (biaya proporsional jumlah baris).
- Tidak ada riwayat migrasi/rollback per kolom. Rollback dilakukan dengan
  publish snapshot Iceberg sebelumnya lalu sync ulang.
- Perubahan skema yang breaking harus dikoordinasikan: publish Gold baru →
  `task serving-sync` → deploy API yang sesuai.
- `serving` tidak boleh menambah tabel milik aplikasi (mis. auth, audit DB).
  Kalau nanti dibutuhkan tabel seperti itu, gunakan Alembic untuk tabel
  tersebut dan biarkan `gold_*` tetap create/replace.

## Guardrail

- `sync_marts` hanya dijalankan setelah publish `--strict` lulus parity.
- `current.json` tetap pointer resmi; jangan sync dari warehouse yang belum
  lolos parity.
- Perubahan kontrak Gold wajib memperbarui `docs/data-contracts/` dan
  `evidence/numbers.json` bila menyangkut angka kunci.
