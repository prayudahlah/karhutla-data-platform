# Rencana Lanjutan Setelah P0

Status: P0 selesai diimplementasikan dan diuji pada branch `dev` (16 Desember 2026).

## Ringkasan P0 yang sudah dikerjakan

- **Metabase dihapus total**: service/volume/env/route Caddy/Authelia/link portal/dokumentasi/screenshot; dashboard hanya React.
- **F-08 DQ gate**: `DQGateError` + `enforce_dq_gate` (default mode `block`, `DQ_GATE_MODE=warn` untuk degraded state); FIRMS, MCD64A1, dan Open-Meteo tidak mempublish Silver saat DQ gagal; laporan DQ + karantina tetap ditulis; artefak `evidence/artifacts/dq-injection-report.json`.
- **F-12 inference**: `risk_prediction_daily` kini punya `input_record_id` (`cell_id|tanggal`) dan `status` (`success`/`error`); baris gagal tidak menggagalkan run; log inference mencatat jumlah sukses/gagal; API mengembalikan kolom baru; tes invalid input ditambahkan.
- **F-15 alert**: rule `KarhutlaPrefectJobFailed`, `KarhutlaConsumerLagOrFreshnessHigh` (lag >1000 / freshness >30 menit selama 10 menit), dan `KarhutlaNodeResourceHigh` (RAM/disk >85% selama 15 menit), lengkap dengan severity/owner/channel; Alertmanager/Telegram tetap; runbook alert diperbarui.
- **F-14 observability**: helper log JSON terstruktur (`timestamp`, `severity`, `service`, `run_id`) untuk API, consumer, dan flow Prefect; middleware API menambah `X-Run-ID` dan audit log mencatat `run_id`; metrik textfile job Prefect (`prefect_job_status`, `prefect_job_duration_seconds`, `prefect_job_rows`, `prefect_model_info`) + node_exporter di Compose/Prometheus; Alloy proxy ditambah izin `NETWORKS=1`.
- **F-09 lineage per run**: helper `common.lineage` menulis event JSONL (`run_id`, job, inputs, outputs, consumers, status, details) dan dipanggil dari normalizer Silver, flow Bronze, Gold harian, training, dan inference.
- **F-17 backup**: `scripts/backup.py` sekarang mencakup Postgres, Iceberg, Garage (`backup_garage.backup_objects` dengan sha256 per objek), dan MLflow (`docker cp`), plus retensi 7 harian + 4 mingguan; drill backup+restore 16 Des 2026 berhasil (`ok: true`, RTO 20,55 dtk, parity 4/4) dan artefaknya disimpan di `evidence/artifacts/`.
- **Tes**: seluruh unit test lulus, `ruff` bersih, `scripts/check_docs_numbers.py` 9/9, `promtool check rules` 5 rule valid, `docker compose config` valid.

> Catatan operasional: tabel Postgres `gold_risk_prediction_daily` sudah ditambah kolom baru secara manual untuk data lama. Agar konsisten dengan jalur canonical, inference berikutnya harus dijalankan ulang agar Parquet/Iceberg juga memiliki skema baru.

---

## P1 — Berikutnya (wajib dikerjakan berurutan)

### 1. Regenerasi data dengan skema prediksi baru
- [ ] Jalankan `task ml-features` / flow inference untuk tanggal terbaru atau ulangi prediksi snapshot yang diinginkan.
- [ ] Pastikan Parquet `data/gold/published/risk_prediction_daily/` memuat `input_record_id` dan `status`.
- [ ] `task gold-publish` / publish upsert `risk_prediction_daily` ke Iceberg (schema evolution bila perlu).
- [ ] `task serving-sync` lalu cek `/predictions/daily` dan `/health`.
- [ ] Ganti data stale (snapshot sekarang 29 Nov 2026) dengan snapshot kanonik terbaru.

### 2. F-15 bukti end-to-end alert
- [ ] Trigger Alert A dengan menulis metrik job gagal (`prefect_job_status{job=...} 0`) atau menjalankan flow yang gagal.
- [ ] Trigger Alert B dengan mematikan producer / menaikkan lag atau freshness (simulasi terkontrol).
- [ ] Trigger Alert C dengan mengisi disk/RAM atau menguji query rule dengan data sintetis metrics.
- [ ] Rekam timeline trigger → Alertmanager → Telegram → resolved/clear di `evidence/artifacts/`.

### 3. F-14 pelacakan error end-to-end
- [ ] Pastikan `node_exporter` target `up` di Prometheus dan file metrics Prefect terbaca (`prefect_job_*`).
- [ ] Buat satu error API/inference yang disengaja lalu lacak memakai `X-Run-ID`/`run_id` dari log JSON, Loki, dan Prefect run.
- [ ] Simpan contoh structured log dan screenshot query Grafana/Loki.
- [ ] Tambahkan metrik error API/inference dan model version pada dashboard Grafana bila belum.

### 4. F-02 & F-03 pipeline batch
- [ ] Tambahkan `batch_id` eksplisit di manifest (tetap pertahankan `run_id`).
- [ ] Ubah key objek Bronze Open-Meteo menjadi deterministik per tanggal/kota (bukan `run_id`) atau overwrite; uji dua ingest snapshot sama tidak menambah objek ganda.
- [ ] Implementasikan Silver incremental/rebuild per partisi (bukan full rebuild).
- [ ] Tulis policy update/merge untuk revisi FIRMS NRT → standard.
- [ ] Buktikan run terjadwal benar-benar jalan dan run gagal bisa di-retry sukses.

### 5. F-04 & F-05 stream
- [ ] Tulis policy watermark/allowed lateness + metrik `late_dropped`.
- [ ] Tulis policy event tidak berurutan.
- [ ] Rekam bukti consumer memproses otomatis tanpa trigger manual.
- [ ] Uji restart consumer saat ada pending dan tunjukkan backlog habis.
- [ ] Simpan bukti query agregat sebelum/sesudah dedup, isi DLQ, dan replay DLQ/spool.

### 6. F-01 deployment hardening
- [ ] Lengkapi healthcheck untuk service yang belum punya (Redpanda Console, Prefect Services/Worker, Prometheus, Alertmanager, Loki, Alloy, docker-socket-proxy, node-exporter).
- [ ] Tambahkan tabel inventory port/volume + resource budget per layanan di `docs/runbooks/deploy.md`.
- [ ] Terapkan `mem_limit`/`cpus` sesuai budget.
- [ ] Uji redeploy dari clone bersih dan rekam log-nya.
- [ ] Uji restart container lalu pastikan data penting tetap ada.

### 7. F-18 integration test bersih
- [ ] Jalankan `tests/integration` dengan Garage/Postgres/Feast hidup sampai PASS (bukan skip): `pytest -m integration`.
- [ ] Tambahkan service container atau langkah CI untuk integration test.
- [ ] Perbarui laporan coverage (minimal 40%) dan simpan artefaknya di `evidence/artifacts/`.

### 8. F-19 benchmark
- [ ] Jalankan benchmark minimal 30 sampel per endpoint.
- [ ] Ukur stream freshness p50/p95, throughput batch, disk/resource usage, serving p95.
- [ ] Catat hardware, warm-up, seed/input; buat configuration diff dan analisis bottleneck.
- [ ] Perbarui `docs/benchmark-results.csv`, `docs/benchmark.md`, dan grafik.

### 9. F-07 & F-09 bukti
- [ ] Perbarui artefak parity Iceberg ke snapshot terbaru (317.160 baris) dan simpan `iceberg-check.json` baru di `evidence/artifacts/`.
- [ ] Uji expire snapshot >30 hari dan simpan buktinya.
- [ ] Pastikan `lineage/events.jsonl` dihasilkan oleh job nyata dan cocok dengan `run_id` manifest.
- [ ] Lengkapi katalog 4 dataset raw lain di `metadata/datasets/`.
- [ ] Tetapkan retensi konkret per layer.

### 10. F-10 SQL eksplisit
- [ ] Pindahkan/tulis DDL/view/query mart di `sql/gold/`.
- [ ] Lengkapi dokumentasi parameter, status code, schema respons, freshness di `docs/serving.md`/OpenAPI.
- [ ] Simpan contoh request-response sukses dan error tanggal invalid.

---

## P2 — Dokumen, ADR, dan demo

- [x] Isi `docs/adr/ADR-001-broker.md`, `ADR-004-inference.md`, `ADR-005-recovery.md` (Accepted + bukti) dan update bukti final ADR-002/003.
- [x] Lengkapi `docs/data-sources.md` (lisensi, deskripsi, keterbatasan, volume) dan pernyataan data non-sintetis; `docs/data-dictionary.md` diperluas dari kontrak.
- [x] Perbarui `docs/final-report.md`, `docs/demo.md`, `docs/slides-karhutla.pptx`, `README.md`, `docs/panduan-uas.md`, `docs/status-handoff.md`, `docs/sisa-pekerjaan.md`, `docs/audit-terkini.md`, dan `evidence/README.md` sesuai snapshot 2026-11-29 & status final.
- [x] MLflow `:15000` terisi 2 run (`lr-t3-c10` vs `lgbm-t3-vif`) + artifacts + tags + Model Registry v1 READY (Paket D/F-11).
- [ ] Putuskan pembersihan riwayat Git hash demo lama (butuh persetujuan pemilik; `git filter-repo`); hash sudah dirotasi, riwayat belum ditulis ulang dan tercatat di risk register R-02.
- [x] Buat risk register/threat checklist (14 risiko/15 kontrol), access matrix per path, audit log `run_id`, dan dokumentasi pembatasan port demo (Paket C/F-16).
- [x] Demo script + video visual walkthrough senyap 82 dtk + pemetaan spesifikasi; `docs/contributions.md` template siap (nama anggota tetap perlu diisi mahasiswa); bila diminta presenter/voice-over, rekam ulang mengikuti `docs/demo.md`.
- [x] Bukti terkini F-01-F-20 + artefak `evidence/artifacts/` diperbarui/diperiksa (lihat `evidence/README.md` dan `evidence/F-20-demo-report.md`).

---

## Urutan eksekusi yang disarankan

1. Regenerasi prediksi + publish Iceberg + sync (agar skema & data sinkron).
2. Bukti F-15/F-14 (alert end-to-end dan tracing error).
3. F-02/F-03 (idempotensi raw, incremental, merge policy).
4. F-04/F-05 (late data, replay/restart proof).
5. F-01 + F-18 (deployment hardening, integration test bersih).
6. F-19 + F-07/F-09/F-10 bukti.
7. P2: ADR, dokumen, MLflow, security docs, video/evidence.

---

## Status setelah eksekusi P1 (16 Des 2026)

- [x] P1.1 Regenerasi prediksi: Parquet 4.716 baris (1.192 h0 + 3.524 h2) dengan kolom input_record_id/status; Iceberg upsert + sync Postgres + API verified.
- [x] P1.2 Sebagian: Alert B (KarhutlaConsumerLagOrFreshnessHigh) teramati firing/active; bukti A/C end-to-end masih perlu skenario terkontrol.
- [x] P1.3 Sebagian: log error inference JSON dengan run_id dan Redis artifact alert-A-error-log; tracing lengkap Loki/Prefect masih perlu direkam.
- [x] P1.4 Sebagian: key raw Open-Meteo deterministik tanpa run_id + overwrite + batch_id di envelope/manifest; Silver incremental dan policy merge belum.
- [x] P1.5 Sebagian: policy streaming tertulis (docs/streaming-policy.md), metrik late_dropped dan pemeriksaan ALLOWED_LATENESS_HOURS ditambahkan; bukti restart/replay masih perlu direkam.
- [x] P1.6 Sebagian: inventory port/volume + resource budget target ditambahkan di runbook deploy; healthcheck sisa service dan penerapan mem_limit/cpus belum.
- [x] P1.7 Integration test lingkungan bersih: 4/4 lulus (`pytest tests/integration -q`) dengan Garage, Iceberg Garage, Postgres serving, dan Feast PIT; log `evidence/artifacts/pytest-integration-20261216.txt`. Perbaikan: `test_iceberg_garage` kini men-set `ICEBERG_WAREHOUSE` hanya di test agar tidak mencemari test Postgres serving.
- [x] P1.8 Benchmark 30 sampel CSV/grafik diperbarui; metrik freshness stream/resource usage belum diukur.
- [x] P1.9 Sebagian: lineage event nyata dari inference tercatat; artefak parity Iceberg baru dan katalog raw lain belum.
- [x] P1.10 SQL eksplisit (sql/gold/serving_marts.sql) ditambahkan; contoh request-response/freshness docs belum lengkap.

---

## Status Paket C ? Hardening Deployment & Keamanan (19 Des 2026)

- [x] F-01 deployment hardening: healthcheck seluruh long-running service/exemption terdokumentasi, `mem_limit`/`cpus` 21 service, semua port host lokal loopback, topologi+inventory, clean-clone deploy `verify_deploy` ok, restart persistence data identik.
- [x] F-16 keamanan & audit: access matrix, `require_user` seluruh router data JSON, 35 test auth/access/config, audit log `run_id`, config/secret audit tracked 0 temuan, risk register + threat checklist, pembatasan jaringan demo terdokumentasi.
- Catatan: clean-clone deploy diuji di Docker Desktop lokal; VM produksi terpisah belum. `gitleaks` hanya di CI (host lokal fallback scan); riwayat Git lama hash demo sudah dirotasi dan tidak ditulis ulang tanpa persetujuan pemilik.

---

## Status Paket D ? Metadata/Lineage, MLflow, Recovery (19 Des 2026)

- [x] F-09: rantai lineage nyata Bronze?Silver?Gold?Consumer dengan `run_id` cocok manifest/katalog; `lineage.json` memuat events; metadata 4 Gold + 4 raw lengkap (`refresh_schedule`, owner, schema, classification, retention, location, consumers); tests + evidence.
- [x] F-11: sinkronisasi 2 run lokal ke MLflow server (`lr-t3-c10` vs `lgbm-t3-vif`) pada test set sama; code/dataset/model version, artifacts, Model Registry v1 READY; bukti perbandingan; bug artifact serving MLflow diperbaiki.
- [x] F-17: state inventory + recovery runbook; backup segar + checksum; restore Postgres/Iceberg/Garage/MLflow terverifikasi; failure/recovery timeline; cleanup; evidence.
- Catatan residual: backup single-host, VM produksi belum, Prefect/Redpanda state via rebuild/replay, secret dari secret store, test window ML melihat `seen` (bukti pengembangan).

---

## Status Paket E ? Testing, Profiling, Bukti Pendukung (19 Des 2026)

- [x] F-18: coverage 76,19% ?40% (`fail_under=40`), 590 test/66 berkas lulus, artefak coverage, integration 4/4 PASS per berkas (catatan gabungan timeout lokal), docs/TESTING.md, evidence F-18.
- [x] F-19: benchmark API before/after input sama, batch 5 sampel, stream freshness event+poll p50/p95, resource/disk 20 container, CSV/grafik/config diff/analisis bottleneck; scripts/benchmark_profile.py + docs/benchmark.md + evidence F-19.
- [x] F-07/F-08/F-10/F-12/F-13: bukti terkini snapshot 2026-11-29, DQ terkini, contoh API+400, prediksi 8.430 (190+3.524 terkini), walkthrough + rekonsiliasi 2 rentang/2 horizon; evidence docs diperbarui.
- Catatan residual: benchmark bukan SLA & bervariasi di laptop; integration gabungan timeout lokal (per berkas PASS); screenshot prediksi lama historis; retrain scar tetap ditahan F-06.

---

## Status Paket F - Finalisasi Laporan, Demo & Evidence (19 Des 2026)

- [x] F-20: laporan akhir `docs/final-report.md`, slide `docs/slides-karhutla.pptx` (13 slide), demo script `docs/demo.md`, video visual walkthrough senyap 82 dtk `docs/demo-karhutla-20261219.mp4`, evidence table `evidence/README.md` + `evidence/F-20-demo-report.md`, pemetaan `docs/pemetaan-spesifikasi.md`, daftar kontribusi `docs/contributions.md`.
- [x] ADR-001/004/005 Accepted + update ADR-002/003; data-sources/data-dictionary; README/panduan-UAS/status-handoff/sisa-pekerjaan/audit-terkini sinkron.
- [x] `Checklist (2).xlsx` diperbarui (backup asli `Checklist (2).backup-20261219.xlsx` di Downloads): Definisi 3/3 Sudah, Arsitektur 8/8 Sudah, ADR final notes, FR 19 Selesai + F-06 Sebagian (blocker eksternal) + Notes/Bukti path.
- [ ] Tindakan manusia: isi nama anggota di `docs/contributions.md`; bila perlu presenter/voice-over rekam ulang demo mengikuti `docs/demo.md`; putuskan rewrite riwayat Git hash demo lama (butuh persetujuan pemilik).
- Blocker tetap: **F-06** (MCD64A1 Oktober-November 2026 0 granule -> label scar belum final, retrain ditahan, prediksi terakhir 2026-11-29).
