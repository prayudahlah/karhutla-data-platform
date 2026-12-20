# F-11 — Dataset ML, Eksperimen, dan Versioning

Tanggal verifikasi: 2026-12-19 (Paket D)
Bukti: `evidence/artifacts/f11-mlflow-sync-20261219.json`,
`evidence/artifacts/f11-experiment-comparison-20261219.json`.

## 1. Sinkronisasi ke MLflow server

MLflow server `http://127.0.0.1:15000` sebelumnya memiliki 3 run lama
`cell-risk-3d` (experiment `karhutla-hotspot-risk`, id `1`) tetapi belum memuat
run eksperimen temporal lokal (`mlruns/`, 31 run). Script baru
`scripts/sync_mlflow_experiments.py` menarik dua run lokal yang representatif
ke server secara **idempotent** (berdasarkan tag `source_local_run_id`), mencatat
parameter, metrik, tags versi, dan artifact, lalu mendaftarkan model ke MLflow
Model Registry.

Verifikasi setelah sinkronisasi:

- Experiment `karhutla-hotspot-risk` (id `1`) berisi **5 run** (3 lama + 2 hasil
  sinkronisasi); kedua run hasil sinkronisasi berstatus **FINISHED**.
- Idempotensi: sync pertama membuat dua run; sync berikutnya mengenali tag
  `source_local_run_id` dan tidak membuat run baru (`created=false`).
- Run yang dipilih:
  | Run | Server `run_id` | Local `run_id` | Model | Fitur | Artifact |
  |---|---|---|---|---|---|
  | `lr-t3-c10` | `079fa8dce45440efa55f3730bbd0f9ab` | `13d6b2aba967415c83e4ed5dd395582c` | LR | 29 fitur `t3` | `pipeline.joblib`, `metrics.json`, `calibration.json`, `coefficients.csv`, `threshold.json` |
  | `lgbm-t3-vif` | `02f8b87edbe04912827146dd42448b4a` | `5594d7c3db2f4606ada52874d76dc08e` | LightGBM | 29 fitur `t3`, VIF protected | `model.joblib`, `metrics.json`, `calibration.json`, `feature_importance.csv`, `threshold.json` |

Kedua run memiliki artifact tersimpan di MLflow artifact URI
`mlflow-artifacts:/1/<run_id>/artifacts` di volume `karhutla-mlflow-data`
(diverifikasi lewat `MlflowClient.list_artifacts` dan download artifact oleh client
HTTP). Catatan perbaikan: sebelumnya Compose MLflow memakai
`--default-artifact-root /mlflow/artifacts` sehingga client menulis artifact ke
path lokal host `E:\mlflow\artifacts`, bukan volume container. Compose
diperbaiki menjadi `--serve-artifacts --artifacts-destination /mlflow/artifacts`;
artifact lama disalin ke volume container dan artifact run F-11 diunggah lewat
server proxy MLflow.

## 2. Perbandingan pada test set yang sama

Kedua run memakai test set yang sama:

- Test window: **2026-09-19 s/d 2026-09-23**
- Jumlah baris test: **5.302**, positif: **635**, `label_fingerprint`:
  `8efc6a5bbe8556be84b5fa91a9a0572e2acec246f6eedaf940f48cf59f7e0652`
- `same_test_set=true` (dicek otomatis dari `test_rows`, `test_positives`,
  `test_window`).

| Metrik | `lr-t3-c10` | `lgbm-t3-vif` | Selisih (`lgbm - lr`) |
|---|---:|---:|---:|
| PR-AUC test | 0.631133 | 0.715612 | **+0.084479** |
| ROC-AUC test | 0.904150 | 0.926312 | +0.022162 |
| F1 test | 0.570738 | 0.630081 | +0.059344 |
| Brier test | 0.086506 | 0.067170 | -0.019336 (lebih baik) |
| PR-AUC valid | 0.682016 | 0.767507 | +0.085491 |
| Baris test / positif | 5.302 / 635 | 5.302 / 635 | sama |

**Caveat jujur:** test window September 2026 berstatus `seen` untuk baseline LR
(`test_looks=2`); perbandingan ini dilaporkan sebagai bukti pengembangan dan
tidak dipakai untuk tuning konfigurasi baru. Paket D tidak melakukan retrain
model scar (blocker F-06 tetap dihormati).

## 3. Versioning yang dapat ditunjukkan

Setiap run hasil sync memiliki tags:

- `code_version` — git commit training `79e891d1d0499df4c2787da1b1e3d09aef41a87e`
  (plus `sync_script_git_commit` commit script sinkronisasi);
- `dataset_version` — `label_fingerprint=...;manifest_hash=...;label_rule=kuat+sedang;label_horizon_days=7;grid_deg=0.25`;
- `test_window` — `2026-09-19/2026-09-23`;
- `model_version` — `lr-t3-c10@lr-2026-09-vif-protected@13d6b2aba967` dan
  `lgbm-t3-vif@lgbm-2026-09-vif-protected@5594d7c3db2f`;
- `freeze_id`, `label_fingerprint`, `manifest_hash`, `test_status`, serta tag
  bawaan MLflow (`mlflow.source.git.commit`, `mlflow.runName`, dll.);
- artifact checksums dicatat di tag `artifact_checksums` (sha256 per file) dan
  file artifact tersedia di server MLflow.

**Model Registry:**

| Nama model | Versi | Status | Run | Source |
|---|---:|---|---|---|
| `karhutla-hotspot-cell-fire-lr` | 1 | READY | `079fa8dce45440efa55f3730bbd0f9ab` | `runs:/079fa8dce45440efa55f3730bbd0f9ab/pipeline.joblib` |
| `karhutla-hotspot-cell-fire-lgbm` | 1 | READY | `02f8b87edbe04912827146dd42448b4a` | `runs:/02f8b87edbe04912827146dd42448b4a/model.joblib` |

Diverifikasi lewat `MlflowClient.get_registered_model` /
`search_model_versions`: kedua model ada, versi `1`, status `READY`, dengan
`run_id`, `source`, dan `artifact_uri` yang dapat ditunjukkan.

## 4. Perubahan kode & test

- `scripts/sync_mlflow_experiments.py` — sync lokal → server MLflow,
  idempotent, melengkapi tags versi, logs artifacts, set status `FINISHED`,
  register model version, dan menghasilkan ringkasan perbandingan.
- `tests/unit/test_mlflow_sync.py` — 2 test: reading run lokal + tags versi,
  perbandingan test set sama + delta.
- `docs/ml-experiment-log.md` — bagian bukti sinkronisasi MLflow F-11 ditambahkan.

## 5. Reproduksi

```powershell
python scripts/sync_mlflow_experiments.py --json-out evidence/artifacts/f11-mlflow-sync-20261219.json
pytest -q tests/unit/test_mlflow_sync.py
```

Cek UI/API MLflow: `http://127.0.0.1:15000` → experiment
`karhutla-hotspot-risk` → run `lr-t3-c10` dan `lgbm-t3-vif`; tab artifacts dan
Model Registry `karhutla-hotspot-cell-fire-lr` / `-lgbm`.

## Kesimpulan

Pass criteria F-11 terpenuhi: dua eksperimen dapat dibandingkan pada test set
yang sama; artifact, parameter, metrik, code version, dataset version, dan model
version dapat ditunjukkan di MLflow server dan Model Registry.
