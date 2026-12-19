# Sisa Pekerjaan — Karhutla Data Platform

Diperbarui: **19 Desember 2026** (setelah Paket A–F). Dokumen ini hanya memuat
hal yang benar-benar belum selesai atau butuh tindakan manusia; status lengkap
ada di `docs/status-handoff.md`, `docs/audit-terkini.md`, dan
`docs/pemetaan-spesifikasi.md`.

## 1. Blocker eksternal — F-06 (scar MCD64A1)

**Status:** F-06 sebagian. Pipeline medallion, metadata, DQ, lineage, dan model
berjalan dengan data yang tersedia; namun granule **MCD64A1 Oktober–November
2026 = 0 granule** saat pemeriksaan. Label scar Oktober–November belum final,
sehingga **retrain model ditahan** dan prediksi terakhir adalah snapshot
2026-11-29 (190 same-day + 3.524 D-D+2; total tabel 8.430).

**Tindakan setelah granule tersedia:**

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

Setelah itu evaluasi ulang model (jangan retrain sebelum label lengkap),
publish/sync, lalu perbarui evidence F-06/F-11/F-12 dan angka di
`evidence/numbers.json`/dokumen terkait.

## 2. Tindakan manusia sebelum submit/UAS

| Item | Status | Tindakan |
|---|---|---|
| Nama anggota di `docs/contributions.md` | Template siap, nama masih placeholder `(isi nama)` | Isi nama sebenarnya dan pastikan setiap anggota bisa menjelaskan komponennya |
| Video demo | `docs/demo-karhutla-20261219.mp4` sudah ada: visual walkthrough senyap 82 dtk dari output aktual/evidence | Bila penguji mensyaratkan presenter/voice-over, rekam layar mengikuti `docs/demo.md` |
| Pembersihan riwayat Git hash demo lama | Hash sudah dirotasi; 3 commit lama masih memuat hash lama; tidak ditulis ulang tanpa persetujuan pemilik | Putuskan `git filter-repo` + force-push dengan persetujuan pemilik; prosedur di `docs/security.md`/`docs/risk-register.md` R-02 |
| Spreadsheet checklist | Diperbarui 19 Des 2026; backup asli `Checklist (2).backup-20261219.xlsx` di folder Downloads | Buka & cek tampilan bila perlu; status F-06 sengaja `Sebagian (blocker eksternal)` |

## 3. Residual teknis yang dicatat jujur

1. **Open-Meteo weather November** gagal HTTP 400 pada backfill archive;
   forecast harian tetap berjalan.
2. **Clean-clone deployment & restore** diuji di Docker Desktop lokal, bukan VM
   produksi terpisah; backup berada di disk lokal yang sama (belum off-site).
3. **State Prefect/Redpanda** tidak di-backup penuh; dipulihkan via rebuild/
   replay (topik `redpanda-init` + spool/Bronze); secret dari secret store.
4. **Benchmark F-19 bukan SLA**; angka bervariasi antar-run di laptop.
5. **Integration test** 4/4 PASS per berkas; satu invocation gabungan timeout
   lokal 280 dtk (per berkas PASS).
6. **Screenshot prediksi lama** (`same-day-inference.jpg`,
   `prediction-table-end-to-end.jpg`) adalah bukti historis 30 Sep 2026; bukti
   terkini berupa artefak API/SQL JSON 2026-11-29.
7. **Operator scope** read-only `/ops/status`; belum ada endpoint mutasi data
   operator; beberapa image tag `latest`; `NetworkPolicy` L3 belum ada; `gitleaks`
   hanya di CI (audit lokal memakai fallback scan 0 temuan).
8. **Model D-D+2** mencakup hari D (risiko tiga hari termasuk hari ini), bukan
   early-warning murni; test window ML sudah `seen` → bukti pengembangan,
   bukan tuning baru.
9. **Group uji kosong Redpanda** `pkgb-test-20261219` masih tercatat di
   coordinator (offset committed, tidak dipakai produksi); resource uji lain
   sudah dibersihkan.

## 4. Status P0/P1 historis

Semua item P0/P1/P2 yang menjadi cakupan Paket A–F sudah ditutup dan
dibuktikan di `evidence/` (lihat `docs/audit-terkini.md`). Satu-satunya
requirement yang tidak selesai penuh adalah **F-06** karena blocker eksternal
di atas; tidak ada data sintetis yang dipakai untuk dataset.
