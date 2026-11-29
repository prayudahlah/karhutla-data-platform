# Phase 01 Batch 4 — Gold Labeled Loader Integration

Tanggal build: 22 November 2026  
Branch: `phase01-gate2-labeled-loader`  
Base: `96b0c6a6aee2f23f500525e0b1d990a412e232c5`  
Scope: Gate 2; tidak ada training, perubahan fitur, split, model, Feast, atau Gold.

## 1. Ringkasan

Gate 2 mengintegrasikan Gold labeled ke jalur training Gold tanpa mengubah
loader legacy yang dipakai Feast/feature publishing.

Hasil utama:

- `feature_source='gold'` memakai
  `data/gold/published/hotspot_cell_day_labeled`.
- `feature_source='feast'` tetap memakai Feast.
- Strict loader memvalidasi `label_status`, `label`, `label_complete`, dan
  fingerprint.
- Incomplete tidak masuk target training.
- Old Gold hanya tetap tersedia untuk legacy loader/Feast.
- Tidak ada fallback otomatis ke old Gold.

## 2. File

### Baru

- `src/ml/labeled_dataset.py`
- `tests/unit/test_ml_labeled_loader.py`
- `docs/ml-phase-01-batch-4-loader.md`

### Diubah

- `src/ml/config.py`
- `src/ml/dataset.py`
- `src/ml/train.py`
- `tests/unit/test_ml_dataset.py`
- `tests/unit/test_ml_lgbm.py`
- `tests/unit/test_ml_train.py`
- `docs/ml-label-contract.md`

### Tidak diubah

- `src/ml/feature_publish.py`
- `src/ml/feast_dataset.py`
- `src/ml/feast_store.py`
- `feature_repo/`
- `flows/ml_training.py`
- `src/ml/audit.py`
- fitur, preprocessing, split, model, atau training configuration.

## 3. Loader Architecture

```text
Gold labeled parquet
  data/gold/published/hotspot_cell_day_labeled
        │
        ▼
load_labeled_cell_day(require_complete=True)
  - required columns
  - label_status validation
  - label/status/complete consistency
  - fingerprint validation
  - label_rule_version validation
        │
        ▼
prepare_dataset()
        │
        ▼
train LR/LGBM gold
```

Legacy/Feast:

```text
old Gold hotspot_cell_day
        │
        ▼
load_cell_day() legacy
        │
        ▼
feature_publish -> Feast -> feast_dataset -> train feast
```

## 4. Configuration

`MLSettings` sekarang memiliki:

```text
gold_labeled_root
ML_GOLD_LABELED_ROOT
```

Default:

```text
data/gold/published/hotspot_cell_day_labeled
```

`gold_cell_root` tidak diubah. Legacy loader dan Feast tetap memakai old Gold.

## 5. Contract Validation

Strict loader menerapkan:

| label | status | complete | Hasil |
|---|---|---|---|
| 1 | positive | true | diterima |
| 0 | negative | true | diterima |
| NULL | incomplete | false | dikecualikan dari training |
| lainnya | — | — | error |

Validasi tambahan:

- `label_status` hanya `positive`, `negative`, `incomplete`.
- `label` null hanya untuk incomplete.
- label 0/1 hanya untuk complete.
- `label_complete` tidak boleh null.
- duplicate `cell_id + date` ditolak.
- missing required columns ditolak.
- missing source ditolak.
- old Gold tanpa `label_status` ditolak oleh strict loader.
- `label_rule_version` harus `phase01-temporal-label-v1`.

`require_complete=False` mempertahankan nullable untuk audit; jalur training
menolak mode ini secara eksplisit.

## 6. Fingerprint

Fingerprint Gold labeled menggunakan enam field:

```text
cell_id
date
label
label_status
label_complete
label_reason
```

Implementasi:

- tanggal ISO;
- NULL sebagai `<NULL>`;
- delimiter `|`;
- UTF-8;
- SHA-256;
- fingerprint per baris divalidasi terhadap kolom `fingerprint` Gold;
- manifest memakai hash agregat dari **per-row fingerprint Gold**, diurutkan
  berdasarkan `cell_id` lalu `date`, digabung newline.

Fingerprint legacy `label_fingerprint()` tidak diubah.

Manifest memisahkan source dan training:

```text
source_label_fingerprint     seluruh 34.460 baris
training_label_fingerprint   16.277 baris complete
label_fingerprint            alias training_label_fingerprint
```

Nilai aktual:

```text
source_label_fingerprint:
49dbc5a4e9b3fc343304a470eb0e194a6e83124c5b03fc9fa82a794f09cab1f5

training_label_fingerprint:
51ce1fb676ac2d0745c52ea2d3d740e502ba9344ce636e765070a55112e25c36
```

`label_fingerprint` sama dengan `training_label_fingerprint`.

Catatan rekonsiliasi: nilai `be50...`/`a34f...` yang sempat dicatat pada
verifikasi sebelumnya berasal dari pengurutan fingerprint secara leksikografis.
Kontrak final mengurutkan baris berdasarkan `cell_id` lalu `date`, sehingga
nilai aktual yang benar adalah `49db...`/`51ce...`.

## 7. Gold Baseline Validation

| Metrik | Hasil |
|---|---:|
| Total Gold labeled | 34.460 |
| Complete | 16.277 |
| Incomplete | 18.183 |
| Positive | 2.066 |
| Negative | 14.211 |
| Training eligible | 16.277 |
| Null target | 0 |

Manifest training:

```text
source_label_fingerprint   49dbc5a4...cab1f5
training_label_fingerprint 51ce1fb6...e25c36
label_fingerprint          51ce1fb6...e25c36
rows_total                 34.460
rows_complete              16.277
rows_excluded_incomplete   18.183
rows_positive              2.066
rows_negative              14.211
label_rule_version         phase01-temporal-label-v1
```

Grid identity `rrrr_cccc` dipertahankan; tidak ada remapping.

## 8. Tests

| Check | Hasil |
|---|---|
| New labeled loader tests | PASS |
| Existing ML dataset tests | PASS |
| Train integration tests | PASS |
| LGBM integration tests | PASS |
| Feast dataset/publish tests | PASS |
| Full unit tests | **517 passed, 1 skipped** |
| dbt tests | **166 passed** |
| Ruff | **All checks passed** |

Test loader mencakup valid, positive, negative, incomplete, nullable, invalid
status, invalid binary, missing columns, missing path, fingerprint, rule
version, legacy compatibility, Gold/Feast source, old Gold rejection, grid
identity, dan incomplete exclusion.

## 9. Gold Integrity

| Item | Hash |
|---|---|
| Old Gold | `eacf1d9d44d9c5d591f40b3910d95e7cb88af83da6f15615638e88c05b1d8b71` |
| Gold labeled | `ee3c8cafbb2f0031c2f5000f5e9cab58e18115287d6fdc829778546f03649f2c` |

Old Gold dan Gold labeled tidak diubah oleh Gate 2.

## 10. Feast Regression

Tidak ada perubahan pada:

- `feature_publish.py`;
- `feast_dataset.py`;
- `feast_store.py`;
- `feature_repo/`;
- `flows/ml_training.py`.

`feature_source='feast'` tetap memakai feature table dan loader Feast. Existing
Feast tests lulus.

## 11. Limitasi

1. `feature_publish`/Feast masih menggunakan old Gold; ini tetap out-of-scope.
2. Old model artifacts pre-grid tetap tidak sebanding dengan identity grid baru.
3. Data Gold labeled ignored oleh Git dan harus tersedia di environment.
4. Training tidak dijalankan.
5. `ml.audit` tetap memakai legacy loader; tidak diubah.

## 12. Verdict

**PASS**

Gate 2 memenuhi kontrak loader Gold labeled, mengecualikan incomplete,
mempertahankan nullable, memakai fingerprint enam field, mempertahankan legacy
loader/Feast, dan tidak mengubah Gold, fitur, split, model, atau pipeline Feast.
