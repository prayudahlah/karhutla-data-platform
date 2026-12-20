# F-20 — Demo, Laporan, Evidence Table, dan Kontribusi

Tanggal finalisasi: **19 Desember 2026** (Paket F, basis commit `906f043` +
finalisasi Paket F). Status: **selesai** dengan catatan jujur di bagian 6.

## 1. Deliverable yang dihasilkan

| Deliverable | Lokasi | Isi / verifikasi |
|---|---|---|
| Laporan akhir | `docs/final-report.md` | Ringkasan eksekutif, arsitektur & keputusan teknologi, sumber data & kontrak, medallion/DQ/lineage, batch/stream, ML/MLflow/inference, serving/dashboard, observability/alert, security, testing/benchmark/recovery, tabel status F-01–F-20, residual jujur, evidence. Angka memakai snapshot **2026-11-29** dan bukti Paket A–E. |
| Slide presentasi ringkas | `docs/slides-karhutla.pptx` | **13 slide** (350.601 byte), dibuat ulang 19 Des 2026: judul, ringkasan eksekutif/status, arsitektur & keputusan, sumber/kontrak, medallion/DQ/metadata/lineage, Iceberg/serving/dashboard, batch/stream, ML/MLflow/inference, observability/tiga alert, security/audit, recovery/testing/benchmark, evidence/deliverable/kontribusi, penutup. |
| Demo script live | `docs/demo.md` | Urutan demo 15–20 menit + persiapan, URL lokal, perintah curl, angka aktual yang diharapkan, peta bukti, catatan operasional/secret, langkah fault injection aman. |
| Video demo | `docs/demo-karhutla-20261219.mp4` | **82,03 detik**, H.264 1920×1080, 1.200.477 byte. Visual walkthrough senyap dari output aktual/evidence: ringkasan angka, diagram arsitektur, sumber/kontrak, medallion/lineage, output live API (diambil saat pembuatan: `/health` 200 `predictions.rows=8430`, h0 total 190, h2 total 3524), screenshot dashboard arsip, bukti batch/stream, perbandingan MLflow, timeline alert, security, backup/restore/testing/benchmark, grafik benchmark, penutup + batasan F-06. **Bukan rekaman presenter/voice-over.** |
| Evidence table | `evidence/README.md` | Baris F-01–F-20 diperbarui; baris F-20 menautkan laporan, PPTX, demo script, video, pemetaan, kontribusi, dan laporan ini. |
| Pemetaan spesifikasi ↔ bukti | `docs/pemetaan-spesifikasi.md` | Tabel 20 requirement (implementasi/pass criteria, status, bukti & perintah) + pemetaan aspek penilaian Ketentuan §5 + ringkasan status jujur. |
| Daftar kontribusi | `docs/contributions.md` | Template peran/komponen utama + pembagian penjelasan minimum saat UAS + contoh cara mengisi. Nama anggota masih placeholder `(isi nama)` agar diisi mahasiswa. |
| Spreadsheet checklist | `C:\Users\Asus\Downloads\Checklist (2).xlsx` (backup asli `Checklist (2).backup-20261219.xlsx`) | Diperbarui 19 Des 2026: **Definisi Hasil Minimum** 3/3 `Sudah` + Notes/Bukti; **Arsitektur** 8/8 `Sudah` + Notes final; **ADR** ADR-01..05 ditambah catatan status final Accepted + bukti/path; **FR** F-01..F-20: 19 `Selesai`, F-06 `Sebagian (blocker eksternal)`, Notes & Bukti berisi path evidence/command aktual. |

## 2. Dokumen pendukung yang disinkronkan

- `docs/adr/ADR-001-broker.md`, `ADR-004-inference.md`, `ADR-005-recovery.md`:
  diubah dari draft `TBD` menjadi **Accepted** dengan konteks, keputusan,
  alternatif, konsekuensi, dan bukti.
- `docs/adr/ADR-002-storage.md`, `ADR-003-processing.md`: ditambah update bukti
  final 19 Des 2026 (Garage warehouse/integration PASS, artifact MLflow,
  resource limit/healthcheck, bukti stream/batch/benchmark).
- `docs/data-sources.md`: lisensi/atribusi, volume & cakupan terverifikasi,
  lokasi layer, keterbatasan, pernyataan **tidak ada data sintetis untuk dataset**.
- `docs/data-dictionary.md`: **277 baris**; ringkasan raw (4 dataset) dan Gold
  (4 tabel) dari kontrak `metadata/datasets/*.yaml` + `docs/data-contracts/*.yml`
  beserta daftar tabel Silver, grain/lokasi/freshness, tipe & deskripsi kolom.
- `docs/panduan-uas.md`: banner status final 19 Des 2026, tabel status
  F-01–F-20 bagian 10 diperbarui (19 selesai + F-06 sebagian), catatan audit
  historis yang sudah tertangani diberi catatan final.
- `README.md`, `docs/status-handoff.md`, `docs/sisa-pekerjaan.md`,
  `docs/audit-terkini.md`, `docs/rencana-lanjutan.md`, `docs/architecture.md`,
  `docs/roadmap-gold.md`, `docs/roadmap-silver.md`: status/angka/tautan
  diluruskan; dokumen historis diberi penanda atau diganti ringkasan final.
- `evidence/numbers.json`: `risk_prediction_daily` total **8430** + rincian
  historis 4716 / snapshot 2026-11-29 3714 (h0 190, h2 3524) + coverage 76,19.

## 3. Alur demo end-to-end yang ditunjukkan

1. **Arsitektur & deployment:** diagram topologi, inventaris service/port/
   volume, `docs/runbooks/deploy.md`, clean-clone `f6a1b98` + restart 7
   container data identik (`F-01`).
2. **Sumber & kontrak:** FIRMS 1.067.504 → 1.064.494 unik, Open-Meteo DQ
   passed 0 rejected, MCD64A1 Agustus–September tersedia / Oktober–November
   0 granule, metadata 4 raw + 4 Gold, non-sintetis.
3. **Medallion & lineage:** Bronze Garage → Silver Parquet → Gold Iceberg v2
   (317.160/3.420/68/8.430) → Postgres/FastAPI/ML; rantai `run_id` nyata
   `20261218T210607Z-e2f2e8ea` → `f09-silver-openmeteo-20261219b` →
   `65f8ce7e-fbfc-4884-928d-c462c54c738d` → `2026-11-29`; 18 event, 13 node/13 edge (snapshot 19 Des; live 20 Des: 22 event = 18 sukses + 4 gagal setelah perbaikan refresh lineage).
4. **Quality gate & storage:** DQ report, 0 quarantine, snapshot aktif
   2026-11-29 `publish --check` exit 0, parity/upsert/schema evolution/expire,
   integration Garage PASS.
5. **Batch & stream:** Prefect auto-scheduled Completed, idempotensi raw 5 objek,
   retry gagal→sukses, policy FIRMS SP>non-NRT>NRT, backfill 18/18 skip;
   Redpanda topics, consumer otomatis, restart lag 3→0, late drop
   (`late_dropped=1`), out-of-order accepted, malformed→DLQ, repaired replay
   (`replay_dlq.py` 1 valid dari 2 DLQ), dedup 1.067.504→1.064.494.
6. **ML & inference:** MLflow 2 run test set sama (5.302/635):
   `lr-t3-c10` PR-AUC 0,6311 vs `lgbm-t3-vif` 0,7156; ROC-AUC 0,9041 vs
   0,9263, F1 0,5707 vs 0,6301, Brier 0,0865 vs 0,0672; 5 artifact/run di
   `mlflow-artifacts:/1/...`; Model Registry lr v1 & -lgbm v1 READY. Prediksi
   2026-11-29: 190 same-day + 3.524 D-D+2; total 8.430 = 4.716 historis +
   3.714 terkini; kolom `input_record_id`, `model_version`, `predicted_at`,
   `risk_score`, `risk_tier`, `status`; caveat test `seen` & blocker F-06.
7. **Serving & dashboard:** 4 mart Postgres, 17 endpoint serving (14 data
   read-only + `/health` + `/livez` + `/readyz`) + OpenAPI; kontrak
   liveness/readiness dipisah; 20 Des semua 17 endpoint diuji 200 + validasi
   parameter 400 (`f10-api-examples-20261220b.json`); walkthrough `/`,
   `/dashboard`, `/peta`, `/catalog`, `/lineage` semua 200; rekonsiliasi API vs
   SQL 2 rentang
   (Sep 42.703/42.703, FRP 496.474,24; Nov 3.018/3.018, FRP 27.889,24) dan
   2 horizon (190/190, 3.524/3.524, score diff 0).
8. **Security/audit:** Authelia/Caddy SSO, role viewer/operator/admin,
   `require_user` semua router data JSON, 35 test auth/access/config lulus,
   audit log `run_id` sample 5 record, config audit 556 file tracked 0 temuan
   secret fallback, loopback + proxy read-only, risk register 14 + threat
   checklist 15, residual riwayat Git hash demo lama.
9. **Observability & alert:** metrik Prometheus/job Prefect, structured log JSON
   + `run_id`, tracing error inference/API, Grafana/Loki/Alloy; alert A job
   gagal, B lag/polling freshness, C resource >93% dengan timeline
   trigger→Alertmanager→Telegram→resolved (`failed_total=0`).
10. **Fault injection/recovery/testing/benchmark:** restart consumer/clean-clone
    /restart stateful, API failure→recovery 12,73 dtk; backup
    `20261219T022547Z` + checksum; restore Postgres+Iceberg RTO 33,64 dtk,
    Garage 2.704 objek + 28/28 sampel sha256 cocok, MLflow 40 file verified,
    2 model version READY; coverage 76,19% (590 test/66 berkas), integration
    4/4 PASS per berkas; benchmark serving before/after, batch p50 10,60 dtk,
    stream freshness, disk 55,6%, bottleneck (bukan SLA).

## 4. Bukti live yang diverifikasi saat finalisasi

- `GET http://127.0.0.1:8010/health` → 200, `status=ok`,
  `latest_date=2026-11-29`, `iceberg.stale=false`,
  `predictions.rows=8430`, `predictions.latest_date=2026-11-29`,
  `predictions.stale=false` (probe `scripts/verify_deploy.py` exit 0,
  `probe_failures=[]`).
- `GET /predictions/daily?date=2026-11-29&horizon_days=0&limit=1` → 200,
  `total=190`, `model_version=20261122T072446Z/lgbm-temporal-29`,
  `tier_counts={"rendah":177,"sedang":8,"tinggi":5}`, row `status=success`.
- `GET /predictions/daily?date=2026-11-29&horizon_days=2&limit=1` → 200,
  `total=3524`, `model_version=20261130T023327Z/lgbm-cell-risk-3d`,
  `tier_counts={"rendah":3518,"sedang":6}`, row `status=success`.
- Nilai live di atas dipakai pada scene output API di video walkthrough.

## 5. Validasi akhir

| Pemeriksaan | Hasil |
|---|---|
| `pytest tests/unit -q --disable-warnings --cov=src ...` | **exit 0**, **590 test/66 berkas**, coverage **76,19%** (5.867/7.700 statement; ambang 40% tercapai) |
| `ruff check .` | **All checks passed!** |
| `python scripts/check_docs_numbers.py` | **ok: 9 angka cocok, 0 klaim lama (snapshot 2026-11-29)** |
| `docker compose ... config --quiet` | **exit 0** |
| `python scripts/verify_deploy.py` | **exit 0**, `ok=true`, `probe_failures=[]` |

Ringkasan artefak: `evidence/artifacts/f20-validation-20261219.json`.

## 6. Catatan jujur / residual F-20

1. **Video senyap:** `docs/demo-karhutla-20261219.mp4` adalah visual
   walkthrough senyap dari output aktual & evidence (tanpa presenter/voice-over).
   Bila penguji mensyaratkan rekaman presenter/voice-over, rekam ulang layar
   mengikuti `docs/demo.md`; skrip live sudah lengkap dengan angka & URL.
2. **Nama anggota:** `docs/contributions.md` sengaja berupa template dengan
   placeholder `(isi nama)` karena nama anggota kelompok belum diberikan ke agen;
   mahasiswa perlu mengisi nama & memastikan setiap anggota bisa menjelaskan
   komponennya.
3. **F-06 tetap sebagian/blocker eksternal:** granule MCD64A1 Oktober–November
   2026 = 0; label scar belum final; retrain model ditahan; prediksi terakhir
   snapshot 2026-11-29. Tidak ada data sintetis untuk dataset.
4. **Residual teknis lain:** VM produksi terpisah belum diuji; backup lokal
   single-host belum off-site; state Prefect/Redpanda via rebuild/replay;
   benchmark bukan SLA; integration gabungan timeout lokal (per berkas PASS);
   screenshot prediksi lama historis 30 Sep 2026; 3 commit lama hash demo
   dirotasi tanpa rewrite riwayat (butuh persetujuan pemilik); operator
   read-only; Open-Meteo weather November gagal HTTP 400 archive; group uji
   kosong `pkgb-test-20261219` masih tercatat di coordinator Redpanda.

## 7. Cara memverifikasi deliverables

```powershell
# Baca laporan & pemetaan
Get-Content docs/final-report.md
Get-Content docs/pemetaan-spesifikasi.md

# Buka slide (PowerPoint/LibreOffice) atau periksa via python-pptx
.\.venv\Scripts\python.exe -c "from pptx import Presentation; p=Presentation('docs/slides-karhutla.pptx'); print(len(p.slides))"

# Putar video (Windows Media Player / VLC / browser)
Start-Process docs\demo-karhutla-20261219.mp4

# Demo live mengikuti docs/demo.md
python scripts/verify_deploy.py
curl http://127.0.0.1:8010/health
```

Backup spreadsheet asli tersimpan di
`C:\Users\Asus\Downloads\Checklist (2).backup-20261219.xlsx` (tidak di-commit,
di luar repo).
