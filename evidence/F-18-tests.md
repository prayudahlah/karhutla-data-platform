# F-18 — Tests, Version Control, dan Reproducibility

Tanggal verifikasi: 2026-12-19 (Paket E)
Dokumen cara menjalankan test: `docs/TESTING.md`.

## 1. Unit test & coverage

Perintah:

```powershell
pytest tests/unit -q --disable-warnings `
  --cov=src --cov-report=term-missing `
  --cov-report=xml:evidence/artifacts/f18-coverage-20261219.xml `
  --cov-report=json:evidence/artifacts/f18-coverage-20261219.json
```

Hasil:

| Metrik | Nilai |
|---|---:|
| Test function / berkas | **590 / 66** |
| Exit code | **0** (lulus semua) |
| Statements | 7.700 |
| Covered | 5.867 |
| Missing | 1.833 |
| **Coverage** | **76,19%** |
| Ambang minimum | **40%** (`fail_under = 40` di `pyproject.toml`, CI `pytest --cov=src --cov-report=xml`) |

Artefak: `evidence/artifacts/f18-coverage-20261219.xml`,
`f18-coverage-20261219.json`, `f18-coverage-summary-20261219.json` (termasuk
20 berkas dengan coverage terendah untuk perbaikan berikutnya).

Perubahan Paket E: `pyproject.toml` `[tool.coverage.report]` diberi
`fail_under = 40` agar CI gagal bila coverage turun di bawah ambang.

## 2. Integration test pipeline

Berkas integration (`tests/integration/`) membutuhkan stack Docker hidup:
Postgres `127.0.0.1:15432`, Garage `127.0.0.1:3900`, env `DATABASE_DSN` dan
`ICEBERG_WAREHOUSE=s3://lakehouse/gold/iceberg`.

Hasil per berkas (19 Des 2026):

| Berkas | Status | Elapsed |
|---|---|---:|
| `test_feast_pit.py` | **PASS** | 23,6 dtk |
| `test_garage_bronze.py` | **PASS** | 4,4 dtk |
| `test_iceberg_garage.py` | **PASS** | 73,8 dtk |
| `test_serving_postgres.py` | **PASS** | 16,3 dtk (standalone) |

**Catatan jujur:** satu invocation gabungan `pytest -q tests/integration` di
laptop melebihi timeout lokal 280 detik (kontensi DuckDB/Postgres extension);
semua 4 berkas dijalankan per berkas dan **PASS**. Resource uji (prefix Garage
`garage_test_*`, schema Postgres `serving_test_*`) dibersihkan oleh test.
Log/ringkasan: `evidence/artifacts/f18-integration-20261219.txt` dan `.json`.

## 3. Reproducibility & CI

- `docs/TESTING.md` menjelaskan prasyarat, perintah unit+coverage, integration
  per berkas, env yang dibutuhkan (tanpa secret), dan langkah CI.
- `.github/workflows/ci.yml` sudah menjalankan `ruff check .`,
  `python scripts/check_docs_numbers.py`, `pytest --cov=src --cov-report=xml`,
  upload `coverage.xml`, `dbt build` dengan fixture `tests/fixtures/silver/_normalized`,
  dan job terpisah `secrets` (`gitleaks detect --no-git --source . --redact --exit-code 1`).
- Keterbatasan: integration test membutuhkan service lokal, tidak berjalan di
  job CI GitHub tanpa service tambahan; dicatat di `docs/TESTING.md`.

## Kesimpulan

Pass criteria F-18 terpenuhi: coverage ≥ 40% (76,19%) dengan artefak test report,
unit test transform & integration test pipeline memiliki status PASS/FAIL jelas,
dan cara menjalankan test terdokumentasi untuk lingkungan yang mirip.
