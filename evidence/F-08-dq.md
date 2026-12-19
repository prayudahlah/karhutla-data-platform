# F-08 — DQ Report dan Quarantine

Tanggal verifikasi: 2026-11-30

## Ringkasan

- Laporan DQ Silver yang tersedia: 4 file JSON.
- Status seluruh laporan: `passed`.
- Baris ditolak: 0.
- Baris duplikat: 0.
- Folder `data/silver/_quarantine` belum ada karena belum ada baris yang
  dikarantina.
- dbt Gold: 202/202 test lulus.

## Laporan DQ

| Sumber | Dataset | Run ID | Input | Rejected | Status |
|---|---|---|---:|---:|---|
| open_meteo | air_quality | `20261116T053300Z-c4938804` | 27.360 | 0 | passed |
| open_meteo | weather | `20261116T053300Z-c4938804` | 27.360 | 0 | passed |
| open_meteo | air_quality | `20261129T104521Z-0bc783ce` | 106.032 | 0 | passed |
| open_meteo | weather | `20261129T104521Z-0bc783ce` | 82.992 | 0 | passed |

Lokasi:

```text
data/silver/_dq/open_meteo/dataset=air_quality/run_id=*.json
data/silver/_dq/open_meteo/dataset=weather/run_id=*.json
```

## Pemeriksaan yang lulus

- `objects_loaded`
- `row_count_matches_bronze`
- `no_rejected_rows`
- `units_complete`
- `24h_completeness`
- `duplicates_reported`
- `dataset_non_empty`
- `normalized_outputs`

## Quarantine

Tidak ada file di `data/silver/_quarantine` pada saat laporan dibuat. Ini
berarti tidak ada baris yang dikarantina oleh pipeline Open-Meteo yang
menghasilkan laporan DQ di atas.

Catatan: FIRMS menggunakan laporan DQ terpisah saat normalisasi dan tidak
menulis file dengan format yang sama. Hasil normalisasi FIRMS terakhir:

```json
{
  "bronze_objects": 84,
  "dates": 90,
  "rows_written": 1067504,
  "rows_quarantined": 0,
  "duplicate_event_ids": 3010,
  "dq_status": "passed"
}
```

`rows_written` (1.067.504) adalah jumlah baris yang ditulis normalisasi,
termasuk 3.010 `duplicate_event_ids`. Setelah deduplikasi, Silver FIRMS berisi
**1.064.494** baris — angka inilah yang dipakai di dokumen lain dan uji
rekonsiliasi.

## Perintah reproduksi

```powershell
python -m batch.silver.openmeteo normalize
python -m batch.silver.firms normalize
dbt build --project-dir dbt --profiles-dir dbt
```

Cek quarantine:

```powershell
Get-ChildItem data/silver/_quarantine -Recurse -File -ErrorAction SilentlyContinue
```

## Kesimpulan

Tidak ada baris quarantine pada run terakhir. DQ Open-Meteo dan FIRMS lulus;
yang masih perlu diperhatikan adalah label scar Oktober–November yang belum
final, bukan kegagalan DQ sumber.

## Update 19 Des 2026 ? Verifikasi DQ terkini (Paket E)

- Laporan DQ Open-Meteo terbaru di Garage (run normalisasi
  `f09-silver-openmeteo-20261219b` untuk weather & air_quality) berstatus
  **passed**, 0 rejected; daftar 12 laporan terbaru & detailnya ada di
  `evidence/artifacts/f08-dq-20261219.json`.
- FIRMS (data normalized saat ini): **1.067.504** baris ditulis,
  **1.064.494** `event_id` unik, **3.010** duplikat dibuang, Silver published
  **1.064.494** baris; DQ status passed, 0 quarantine (folder
  `data/silver/_quarantine` kosong).
- MCD64A1 Oktober?November 2026 tetap **0 granule** (blocker F-06 dicatat;
  bukan kegagalan DQ).
- dbt build/check & integration test terjaga di CI/Paket E; detail angka kanonik
  tetap di `evidence/numbers.json`.
