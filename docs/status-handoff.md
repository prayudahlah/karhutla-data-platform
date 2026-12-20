# Status Handoff — Karhutla Data Platform

Diperbarui: **19 Desember 2026** (setelah Paket A–F). Branch kerja: `dev`
(basis commit `906f043` + finalisasi Paket F). Dokumen ini menggantikan
status handoff historis 12 Desember 2026 yang sudah tidak berlaku.

## Ringkasan status

| Area | Status | Bukti / catatan |
|---|---|---|
| Requirement F-01–F-20 | Selesai 19/20; **F-06 sebagian (blocker eksternal)** | `docs/pemetaan-spesifikasi.md`, `evidence/README.md` |
| Blocker F-06 | Terbuka | MCD64A1 Oktober–November 2026 = 0 granule; label scar belum final, retrain model ditahan; prediksi terakhir snapshot 2026-11-29 |
| Data & Gold | Selesai | Silver FIRMS 1.064.494 unik; Gold 317.160 `cell_daily`, 3.420 `province_daily`, 68 `burn_scar_monthly`, 8.430 `risk_prediction_daily` |
| Batch & stream | Selesai | Prefect auto-scheduled + idempotensi/retry; policy merge FIRMS; Silver incremental; Redpanda raw/DLQ; lag 3→0; late/DLQ/replay |
| Storage | Selesai | Parquet zstd staging + Iceberg v2 canonical (4 snapshot aktif 2026-11-29) + mirror Garage + Postgres serving; integration Garage PASS |
| Governance & DQ | Selesai | Katalog 4 Gold + 4 raw, lineage nyata `run_id` (13 node/13 edge; snapshot live 20 Des: 22 event = 18 sukses + 4 gagal; /lineage menampilkan Aktivitas run), DQ gate, 0 quarantine |
| Serving & dashboard | Selesai | 4 mart Postgres, 17 endpoint serving (14 data read-only + `/health` + `/livez` + `/readyz`) + OpenAPI; liveness/readiness dipisah; walkthrough 5 halaman 200; rekonsiliasi API vs SQL cocok 0 selisih |
| ML & inference | Selesai (dengan caveat) | MLflow `lr-t3-c10` vs `lgbm-t3-vif` test set sama (PR-AUC 0,6311 vs 0,7156), Model Registry v1 READY; inferensi 2026-11-29: 190 same-day + 3.524 D-D+2; test window `seen` = bukti pengembangan, bukan tuning baru |
| Observability & alert | Selesai | Metrics/structured log JSON/tracing `run_id`; alert A/B/C trigger → Alertmanager → Telegram → resolved; failed_total=0 |
| Security | Selesai (residual dicatat) | Access matrix, 35 test auth/access/config, audit log `run_id`, config/secret audit 0 temuan tracked, loopback, risk register + threat checklist; hash demo lama dirotasi tanpa rewrite riwayat (butuh persetujuan pemilik) |
| Recovery | Selesai (lokal) | Backup `20261219T022547Z` + checksum 4 komponen; restore Postgres+Iceberg RTO 33,64 dtk, Garage 2.704 objek verified, MLflow 40 file verified; failure timeline API 12,73 dtk |
| Testing & benchmark | Selesai | Coverage 76,19% (590 test/66 berkas), integration 4/4 PASS per berkas; benchmark before/after + bottleneck (bukan SLA) |
| Demo & laporan | Selesai | `docs/final-report.md`, `docs/slides-karhutla.pptx` (13 slide), `docs/demo.md`, `docs/demo-karhutla-20261219.mp4` (visual walkthrough senyap 82 dtk), `docs/pemetaan-spesifikasi.md`, `docs/contributions.md` (isi nama anggota), `Checklist (2).xlsx` diperbarui |

## Yang perlu ditindaklanjuti manusia

1. **Isi nama anggota** di `docs/contributions.md` dan sesuaikan pembagian
   penjelasan sebelum submit/UAS.
2. **Pantau MCD64A1** (NASA CMR/LAADS) untuk Oktober–November 2026; setelah
   granule tersedia: normalize MCD64A1 → label scar → rebuild Gold → evaluasi
   ulang model → publish/sync → perbarui evidence F-06/F-11/F-12. Jangan retrain
   sebelum label lengkap.
3. Putuskan apakah perlu **pembersihan riwayat Git** (`git filter-repo`) untuk
   3 commit lama yang memuat hash demo yang sudah dirotasi; jangan rewrite tanpa
   persetujuan pemilik.
4. Bila mensyaratkan **video dengan presenter/voice-over**, rekam ulang layar
   mengikuti `docs/demo.md`; video saat ini adalah visual walkthrough senyap
   dari output aktual/evidence.
5. Untuk produksi: siapkan VM terpisah, backup off-site, uji clean-clone/restore
   dan benchmark di lingkungan produksi; state Prefect/Redpanda dipulihkan via
   rebuild/replay, secret dari secret store.

## Bukti utama

- Indeks: `evidence/README.md`
- Laporan: `docs/final-report.md`
- Pemetaan F-01–F-20: `docs/pemetaan-spesifikasi.md`
- Panduan UAS: `docs/panduan-uas.md`
- Audit & rencana: `docs/audit-terkini.md`, `docs/rencana-lanjutan.md`,
  `docs/sisa-pekerjaan.md`
