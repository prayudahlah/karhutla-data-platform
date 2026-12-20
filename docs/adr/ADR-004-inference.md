# ADR-004: Metode Inference ML

## Status

Accepted — 19 Desember 2026 (diperbarui dari draft TBD setelah Paket A–E).

## Context

- Prediksi risiko hotspot digunakan untuk dashboard analitik, peringatan, dan
  tabel `risk_prediction_daily`; keputusan konsumen bersifat harian, bukan
  permintaan interaktif latency-rendah per pengguna.
- Data fitur berasal dari Gold/Silver harian (hotspot FIRMS, cuaca/kualitas
  udara Open-Meteo, scar MCD64A1) dengan volume ribuan sel/hari; scoring model
  batch jauh lebih sederhana daripada melayani inference online dengan feature
  store yang harus konsisten real-time.
- Model yang ada dilatih pada data September 2026; model should be versioned,
  dapat diaudit, dan aman diakses.
- Keterbatasan data: MCD64A1 Oktober–November belum tersedia (blocker F-06),
  sehingga retrain model scar belum dapat dilakukan.

## Decision

- **Metode utama: scheduled batch inference** melalui Prefect deployment
  `ml-inference-daily` (04:00 WIB, setelah `gold-daily` 03:00 WIB), CLI
  `python -m flows.ml_inference --date YYYY-MM-DD`.
- Alur satu run:
  1. bangun/refresh tabel fitur Gold (`ml.feature_publish`),
  2. pilih model terbaru per nama (`lgbm-temporal-29` untuk same-day/horizon 0,
     `lgbm-cell-risk-3d` untuk D-D+2/horizon 2),
  3. scoring batch per sel → `risk_prediction_daily` dengan kolom
     `input_record_id`, `model_version`, `predicted_at`, `risk_score`,
     `risk_tier`, `status`,
  4. publish upsert ke Iceberg (parity check) + sync Postgres,
  5. mirror Garage + metrik job + lineage event.
- **Model baseline/versioning:**
  - Baseline LR `lr-t3-c10` dan pembanding LightGBM `lgbm-t3-vif` telah
    dilatih/dievaluasi pada test window yang sama (5.302 baris/635 positif;
    PR-AUC 0,6311 vs 0,7156; caveat test window sudah `seen` → bukti
    pengembangan, bukan tuning baru).
  - Run dan artifact disinkronkan ke MLflow server (`:15000`), dengan tags
    `code_version`, `dataset_version`, `test_window`, `model_version`,
    `source_local_run_id`, checksum artifact; Model Registry
    `karhutla-hotspot-cell-fire-lr` v1 & `-lgbm` v1 READY.
  - Inference memakai artefak model dari `data/gold/models/` /
    MLflow artifacts; nilai `model_version` tercatat per baris prediksi.
- **Keamanan endpoint:**
  - API serving read-only; seluruh router data JSON wajib `require_user`
    (SSO/Remote-User) saat `AUTH_REQUIRED=true`; `/admin` admin-only;
    `/ops/status` operator/admin; `/predictions/daily` diaudit.
  - `AUTH_REQUIRED=false` hanya untuk demo lokal loopback di
    `compose/local.override.yml`; port internal bind `127.0.0.1`; Caddy/Authelia
    menjadi edge SSO; secret di `.env` gitignored; CORS allowlist; audit log
    JSONL dengan `run_id`.
  - Input tanggal invalid pada `/predictions/daily` ditolak **400** dengan
    pesan error; tidak ada endpoint mutasi data.
- **Alasan batch dipilih dibanding online inference API:** data fitur berubah
  harian; prediksi bisa dihitung sekali untuk seluruh grid dan langsung
  dipublish ke Iceberg/Postgres; tidak perlu mengelola latency/scale API
  scoring atau feature freshness per request; lebih mudah direproduksi dan
  diaudit (`run_id`, model version, status per baris).

## Alternatives

- **Online API inference**: ditolak untuk use case harian karena kompleksitas
  serving/model server, feature store real-time, dan skalabilitas tidak sepadan;
  API read-only existing tetap bisa ditambah endpoint scoring terpisah bila
  suatu saat dibutuhkan.
- **Model deep learning/sequence**: belum ada bukti nilai tambah pada dataset
  tabular kecil dengan label terbatas; LR/LightGBM lebih terkalibrasi dan mudah
  dijelaskan.
- **Retrain sekarang dengan scar Oktober–November**: ditolak karena granule
  MCD64A1 belum tersedia; melanggar batasan kualitas data.

## Consequences

- Prediksi dapat dikaitkan ke record input (`input_record_id`), model
  (`model_version`), waktu (`predicted_at`), dan status per record; kegagalan
  baris/model tercatat tanpa menggagalkan seluruh run.
- Prediksi bergantung pada jadwal Gold dan artefak model; freshness dipantau
  (`/health.predictions.stale`, default 26 jam) dan alert job gagal.
- Keterlambatan data sumber (mis. MCD64A1) menunda retrain; prediksi terbaru
  saat ini adalah snapshot 2026-11-29 (190 same-day + 3.524 D-D+2 = 3.714 baris;
  total tabel 8.430 termasuk 4.716 snapshot historis 30 Sep 2026).
- Model D-D+2 mencakup hari D; bukan early-warning murni—dicatat sebagai
  batasan interpretasi.

## Bukti

- `evidence/F-11-mlflow.md`, `evidence/F-12-predictions.md`,
  `evidence/F-16-security.md`, `docs/access-matrix.md`.
- Artefak `f11-*`, `f12-predictions-20261219.json`,
  `f16-access-matrix-tests-20261219.txt`, `f16-audit-log-sample-20261219.jsonl`.
- Test: `tests/unit/test_mlflow_sync.py`, `test_access_matrix.py`,
  `test_serving_auth.py`; full suite 590 test/66 berkas lulus, coverage 76,19%.
