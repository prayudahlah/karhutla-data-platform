# Sisa Pekerjaan — Audit Karhutla

Per 2026-12-12 · branch `fix/md-completion`.
Hanya berisi item yang **belum** selesai. Status lengkap ada di
`docs/status-handoff.md`.

## 1. Item audit P0/P1

| Kode | Yang kurang | Penghambat | Selesai bila |
|---|---|---|---|
| P0-2 | Scan/bersihkan riwayat Git | hash demo masih di history; butuh keputusan force-push | `git log -p -- infra/authelia/users.yml` kosong |
| P0-3 | Angka `317.160 / 3.420 / 68 / 4.716` | snapshot audit tidak ada di mesin/host yang bisa diakses | laporan restore menyebut angka itu + parity 4/4 |
| P1-4 | Scar Oktober–Desember | produk MCD64A1 belum dirilis | `burn_scar_monthly` memuat 2026-10 s.d. 2026-12 |

### P0-2 — Riwayat Git

- `infra/authelia/users.yml` sudah keluar dari tree dan hash sudah dirotasi.
- Hash demo lama masih ada di riwayat commit.
- Force-push hanya di branch kerja (`fix/md-completion`) dengan tag backup;
  jangan `dev`/`main`, jangan branch `feat/ui-react` milik teman.

```bash
git tag backup-before-filter
git filter-repo --path infra/authelia/users.yml --invert-paths
git push --force-with-lease
```

### P0-3 — Baseline backup/restore

| Sumber | Baris `cell_daily` | Tanggal |
|---|---:|---|
| Audit (`handoff-audit-dabd.md`) | 317.160 | 2026-11-29 |
| Garage teman | 95.360 | 2026-11-14 |
| Build lokal | 225.648 | 2026-12-12 |

Drill lokal sudah lolos (225.648 / 2.736 / 34 / 6.716, parity 4/4,
RTO 8,56 dtk, RPO 3,70 dtk). Yang kurang hanya angka 317k karena snapshot
tersebut tidak ada di mesin yang bisa diakses.

Pilihan:
1. Cari mesin yang menyimpan snapshot 317k, lalu jalankan `task backup` +
   `python scripts/restore.py --latest` di sana.
2. Ubah baseline P0-3 ke 225k (lokal) atau 95k (teman), lalu perbarui dokumen.

### P1-4 — Scar Oktober–Desember

- Cuaca dan FIRMS November–Desember sudah lengkap lokal.
- Scar masih September; `burn_scar_monthly` hanya 34 baris.
- Dampak ke UI: semua hotspot November–Desember jatuh ke tier **kandidat**,
  sehingga peta hijau semua, KPI “Hotspot kuat” = 0, dan “Luas terbakar” = 0.

Setelah produk rilis:

```bash
python -m flows.burned_area_ingestion
python -m batch.silver.mcd64a1 normalize --month 2026-10
python -m batch.silver.mcd64a1 normalize --month 2026-11
python -m batch.silver.mcd64a1 normalize --month 2026-12
python -m batch.silver.mcd64a1_pixel
python -m batch.silver.mcd64a1_event_evidence
dbt build --project-dir dbt --profiles-dir dbt
task gold-refresh
```

## 2. Temuan UI dan ML (2026-12-12)

### 2.1 Panel prediksi kosong

- Dashboard meminta `/predictions/daily?date=…&horizon_days=2&limit=5000`.
- API membatasi `limit` maksimal **1.000**, sehingga balasannya HTTP 400
  (`Input should be less than or equal to 1000`).
- Kode menelan error itu, lalu tab “Detail & prediksi” menampilkan
  “Model belum tersedia / 0 sel” padahal datanya ada.
- Data prediksi yang tersedia:

| Tanggal | Horizon | Baris | Tinggi / sedang / rendah |
|---|---|---:|---|
| 2026-12-12 | 0 | 181 | 2 / 4 / 175 |
| 2026-12-12 | 2 | 3.134 | 1 / 146 / 2.987 |
| 2026-12-11 | 2 | 3.104 | — |
| 2026-11-30 | 0 | 297 | — |

Perbaikan yang disarankan:
1. Dashboard meminta `limit=1000`.
2. KPI memakai `total` dan `tier_counts` dari respons API, bukan `rows.length`
   (supaya tetap tampil 3.134 baris walau tabel hanya memuat 1.000 teratas).
3. Tampilkan catatan “menampilkan 1.000 dari 3.134 sel”.

### 2.2 Peta hijau semua dan KPI 0

- Warna **Kuat/Sedang/Lemah** berasal dari jarak hotspot ke burn scar MCD64A1.
- Karena scar berhenti September, seluruh hotspot November–Desember menjadi
  **kandidat** (hijau).
- Data 1 November–12 Desember: 83.053 hotspot, 2.162 sel unik, median 7,
  p90 85, maksimum 1.570 per sel. Peta menampilkan 1.000 sel teratas.

Pilihan:
1. **Warna kepadatan** — sel 10% terpadat merah, berikutnya oranye/kuning,
   sisanya hijau; legenda berubah menjadi “Kepadatan hotspot”.
2. **Tunggu scar** — merah tetap berarti bukti scar, tetapi November–Desember
   akan hijau sampai MCD64A1 terbit.

KPI yang ikut terdampak:
- “Hotspot kuat” = 0 → bisa diganti “Sel padat” (jumlah sel 10% teratas).
- “Luas terbakar” = 0 → beri label “scar NASA s.d. Sep 2026” agar tidak
  terlihat seperti error.

### 2.3 Prediksi baru untuk sebagian tanggal

- Inferensi baru dijalankan untuk 11–12 Desember dan 30 November.
- Tanggal lain belum punya baris prediksi.
- Jalankan per tanggal:

```bash
python -m flows.ml_inference --date 2026-12-10
```

### 2.4 Login SSO

- Caddy, Authelia, dan Grafana sudah hidup.
- Tombol **Masuk SSO** ada di nav peta dan header portal.
- Log Authelia belum mencatat login berhasil; sertifikat internal Caddy harus
  diterima dulu di browser.
- URL: `https://app.127.0.0.1.nip.io` (akun `viewer` / `admin`; sandi tidak
  disimpan di repo).

### 2.5 Docker Desktop

- Docker Desktop tidak otomatis menyala; saat mati, API/Postgres/Caddy ikut
  mati dan tab lama menampilkan peta kosong.
- Nyalakan Docker Desktop sebelum demo, lalu hard refresh halaman.

## 3. Deploy dan operasional host

- Tidak ada host bersama/SSH/SMB; teman menjalankan perintah di laptopnya dan
  mengirim log.
- Yang perlu dijalankan di sana: `git pull`, `pip install -e ".[dev,ml,feast]"`,
  `task gold-refresh`, `task serving-sync`, `prefect deploy --all`,
  `task render-alertmanager` + restart Alertmanager.
- Tidak bisa dikerjakan dari mesin ini.

## 4. Keputusan yang menunggu

1. Warna peta November–Desember: pakai kepadatan hotspot atau tunggu scar.
2. Baseline P0-3: tetap 317k (cari mesinnya) atau ganti ke 225k/95k.
3. Force-push riwayat Git: ya/tidak (hanya di `fix/md-completion`).
