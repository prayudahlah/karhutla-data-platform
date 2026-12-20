# Roadmap: Gold

Status per 29 November 2026. Basis: `dev` setelah Silver selesai; build terbaru mencakup 1 September–29 November 2026.

## Yang sudah jalan

| Tabel | Grain | Baris | Uji |
|---|---|---|---|
| `cell_daily` | `cell_id` × `date` | 317.160 | 13 uji + 1 singular |
| `province_daily` | `province` × `date` | 3.420 | 6 uji + 2 singular |
| `burn_scar_monthly` | `burn_month` × `province` | 68 | 5 uji + 3 singular |
| `risk_prediction_daily` | `date` x `target_date` x `cell_id` | 8.430 (4.716 historis 30 Sep + 3.714 snapshot 2026-11-29) | inference + parity |

Total `dbt build`: **202 lulus, 0 gagal**, ±2 menit.

Rekonsiliasi yang diuji otomatis (angka kanonik di `evidence/numbers.json`):

- hotspot dan tier (kuat/sedang/lemah/kandidat)
- label September, Oktober, dan November (menunggu scar MCD64A1)
- scar: piksel dan km², tersebar di 34 provinsi
- dua build berturut-turut menghasilkan isi identik (0 baris berbeda)
- Iceberg v2: 4 tabel, ≥3 snapshot per tabel, upsert 1 partisi,
  schema evolution, backup/restore katalog (`task gold-publish`)

## Perintah

| Perintah | Fungsi |
|---|---|
| `task gold-build` | bersihkan tabel Gold dbt, `dbt build --select tag:gold`, lalu hasilkan katalog |
| `task gold-test` | jalankan uji model Gold saja |
| `task gold-catalog` | hasilkan `catalog.json` + `lineage.json` di `data/gold/_catalog/` |
| `task gold-publish` | publish Iceberg canonical + parity + pointer |
| `task gold-refresh` | `gold-build` lalu `gold-publish` |
| `task gold-maintenance` | expire snapshot + backup katalog + verify |
| `task gold-check` | lint, unit test, lalu build Gold |

Katalog memuat 4 tabel Gold (4 `implemented`) dengan owner, klasifikasi, retensi, grain, dan schema. Lineage berisi
13 node dan 13 edge Bronze → Silver → Gold.

Snapshot historis `risk_prediction_daily` berisi 4.716 baris untuk 30 September 2026 (1.192 same-day + 3.524 D-D+2); snapshot terkini 2026-11-29 menambah 3.714 baris (190 same-day + 3.524 D-D+2), total 8.430 baris.

## Keputusan desain

| Hal | Keputusan |
|---|---|
| Grid | 0,25°, 70 × 186 sel, batas dikunci di `dbt/macros/grid_cell.sql` |
| `cell_id` | `rrrr_cccc`, indeks baris/kolom, bukan koordinat |
| Provinsi | centroid provinsi terdekat dari `resources/indonesia_provinces.csv` |
| Semesta sel | sel yang pernah punya hotspot (2.980), laut otomatis keluar |
| Label | tier `kuat`/`sedang` pada D..D+2; `lemah`/`kandidat` bukan positif |
| Fitur model | jendela D-7..D-1, dihitung di `src/ml/features.py` |
| Partisi | `date=` untuk harian, `burn_month=` untuk scar bulanan |
| Format Gold | Iceberg v2 canonical; Parquet staging dbt; Postgres serving cache |
| Determinisme | agregat uang/float memakai `decimal(18,3)` agar tidak berubah antar run |

## Batasan yang harus ditulis di laporan

1. Cuaca hanya 38 titik (satu kota per provinsi), jadi fitur cuaca berlaku
   tingkat provinsi, bukan per sel.
2. Sebagian hari punya < 24 jam; ditandai `weather_complete = false`.
3. Provinsi dari Voronoi centroid bisa salah di perbatasan; `distance_km`
   disimpan untuk audit.
4. Semesta sel hanya sel yang pernah ada hotspot, jadi sel daratan yang tidak
   pernah terbakar tidak menjadi contoh negatif.
5. Scar di `cell_daily` hanya dari sel dalam semesta (sebagian piksel scar;
   total di `evidence/numbers.json`); rekonsiliasi penuh memakai `burn_scar_monthly` dan
   `province_daily`.

## Berikutnya (di luar ML)

Kontrak Gold (4 tabel `implemented`), `catalog.json`/`lineage.json`, Iceberg v2
(ADR-002), serving read-only, dan mart Postgres sudah ada. Serving membaca
Postgres yang disalin dari Iceberg. Yang belum:

1. Migrasi baseline same-day ke Iceberg; saat ini baseline masih membaca
   Parquet `hotspot_cell_day` agar 29 fitur tidak berubah. Model D-D+2 sudah
   membaca `cell_daily`. (Residual transisi, tidak mengubah contrak canonical.)
2. Penjadwalan expire/backup dan pengujian jalur Garage **sudah dilakukan**
   (Paket C/D/E: mirror Garage 208 objek, verify parity, integration Garage
   PASS, backup/restore F-17).

Pipeline ML temporal (`F-11`/`F-12` tahap training) sudah ada. Inference dan
penyajian prediksi ke API/dashboard sudah aktif; yang tersisa adalah evaluasi
future-only/spatial holdout dan retrain dengan data Oktober–November.
