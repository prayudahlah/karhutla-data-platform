# Sisa Pekerjaan — Audit Karhutla

Per 2026-12-12 · branch `fix/md-completion`.
Hanya berisi item yang **belum** selesai. Status lengkap ada di
`docs/status-handoff.md`.

## Daftar

| P | Yang kurang | Penghambat | Selesai bila |
|---|---|---|---|
| P0-2 | Scan/bersihkan riwayat Git | hash demo masih di history; butuh keputusan force-push | `git log -p -- infra/authelia/users.yml` kosong |
| P0-3 | Angka `317.160 / 3.420 / 68 / 4.716` | snapshot audit tidak ada di mesin/host yang bisa diakses | laporan restore menyebut angka itu + parity 4/4 |
| P1-4 | Scar Oktober–November | MCD64A1 belum dirilis | `burn_scar_monthly` memuat 2026-10 dan 2026-11 |

Di luar daftar P: **deploy/operasional host** tidak bisa dilakukan karena
teman tidak menyediakan SSH/SMB; semua jalan di Docker lokalnya.

## Detail

### P0-2 — Riwayat Git

- `infra/authelia/users.yml` sudah keluar dari tree, hash baru sudah dirotasi.
- Hash demo lama masih ada di riwayat commit.
- Force-push hanya di branch kerja (`fix/md-completion`) dengan tag backup;
  jangan `dev`/`main`, jangan branch `feat/ui-react` milik teman.

```bash
git tag backup-before-filter
git filter-repo --path infra/authelia/users.yml --invert-paths
git push --force-with-lease
```

### P0-3 — Backup/restore angka md

Ada tiga dataset berbeda:

| Sumber | Baris `cell_daily` | Tanggal |
|---|---:|---|
| Audit (`handoff-audit-dabd.md`) | 317.160 | 2026-11-29 |
| Garage teman | 95.360 | 2026-11-14 |
| Build lokal | 225.648 | 2026-12-12 |

Drill lokal sudah berhasil (225.648 / 2.736 / 34 / 6.716, parity 4/4,
RTO 8,56 dtk, RPO 3,70 dtk). Yang kurang hanya **angka 317k**, karena data
itu tidak ada di mesin yang bisa diakses.

Pilihan:
1. Cari mesin yang menyimpan snapshot 317k, lalu jalankan
   `task backup` + `python scripts/restore.py --latest` di sana.
2. Ubah baseline P0-3 ke 225k (lokal) atau 95k (teman) dan perbarui dokumen.

### P1-4 — Scar Oktober–November

- Cuaca dan FIRMS November sudah lengkap lokal.
- Scar masih September (34 baris).
- MCD64A1 Oktober–November belum tersedia.

Setelah produk rilis:

```bash
python -m flows.burned_area_ingestion
python -m batch.silver.mcd64a1 normalize --month 2026-10
python -m batch.silver.mcd64a1 normalize --month 2026-11
python -m batch.silver.mcd64a1_pixel
python -m batch.silver.mcd64a1_event_evidence
dbt build --project-dir dbt --profiles-dir dbt
task gold-refresh
```

### Deploy / operasional host

- Tidak ada host bersama; teman menjalankan perintah di laptopnya dan
  mengirim log.
- Yang perlu dijalankan di sana: `git pull`, `pip install -e ".[dev,ml,feast]"`,
  `task gold-refresh`, `task serving-sync`, `prefect deploy --all`,
  `task render-alertmanager` + restart Alertmanager.
- Tidak bisa dikerjakan dari sini.

## Keputusan yang menunggu

1. Force-push riwayat Git: ya/tidak.
2. Baseline P0-3: tetap 317k (cari mesinnya) atau ganti ke 225k/95k.
3. Kirim model ke teman atau cukup metrik (paket handoff sudah disiapkan).
