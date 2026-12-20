# Testing dan Reproducibility

Status: 2026-12-19 (Paket E — F-18). Coverage unit test **76,19%** (ambang minimum
40%, ditegakkan via `fail_under = 40` di `pyproject.toml` dan CI).

## Prasyarat

- Python 3.13 (lokal) atau 3.12 (CI); virtualenv `.venv` sudah terpasang
  `pip install -e ".[dev,silver,ml,feast]"` + `pip install -r stream/requirements.txt`.
- Unit test tidak membutuhkan service eksternal (runtime side effects diisolasi
  oleh `tests/unit/conftest.py`).
- Integration test membutuhkan stack Docker lokal hidup: Postgres
  (`127.0.0.1:15432`), Garage (`127.0.0.1:3900`), dan environment
  `DATABASE_DSN` + `ICEBERG_WAREHOUSE=s3://lakehouse/gold/iceberg` (lihat
  `compose/local.override.yml`).

## Unit test + coverage

```powershell
pytest tests/unit -q --disable-warnings `
  --cov=src --cov-report=term-missing `
  --cov-report=xml:evidence/artifacts/f18-coverage-20261219.xml `
  --cov-report=json:evidence/artifacts/f18-coverage-20261219.json
```

- Jumlah: **590 test function / 66 berkas**; lulus exit 0.
- Coverage total: **76,19%** (5.867/7.700 statement; 1.833 missing); ambang
  `fail_under = 40`.
- Ringkasan: `evidence/artifacts/f18-coverage-summary-20261219.json`.
- CI `.github/workflows/ci.yml` menjalankan `pytest --cov=src --cov-report=xml`,
  upload `coverage.xml`, `ruff`, `check_docs_numbers`, `dbt build`, dan
  `gitleaks` working tree.

## Integration test

Set environment (nilai rahasia jangan dicetak/commit; `POSTGRES_PASSWORD` dari
`.env`, `DATABASE_DSN` dibentuk lokal):

```powershell
$env:DATABASE_DSN = "dbname=karhutla user=karhutla password=<dari .env> host=127.0.0.1 port=15432"
$env:ICEBERG_WAREHOUSE = "s3://lakehouse/gold/iceberg"
pytest -q tests/integration/test_garage_bronze.py
pytest -q tests/integration/test_iceberg_garage.py
pytest -q tests/integration/test_feast_pit.py
pytest -q tests/integration/test_serving_postgres.py
```

Status per berkas (19 Des 2026): semuanya **PASS** (`test_garage_bronze` 4,4 dtk,
`test_iceberg_garage` 73,8 dtk, `test_feast_pit` 23,6 dtk,
`test_serving_postgres` 16,3 dtk standalone). Catatan jujur: satu invocation
`pytest -q tests/integration` gabungan di laptop melebihi timeout 280 dtk karena
kontensi lokal DuckDB/Postgres extension; per berkas semuanya PASS. Log:
`evidence/artifacts/f18-integration-20261219.txt` / `.json`.

## Reproduksi CI

Langkah CI `.github/workflows/ci.yml`:

1. `pip install -e ".[dev,silver,ml,feast]"` + `stream/requirements.txt`
2. `ruff check .`
3. `python scripts/check_docs_numbers.py`
4. `pytest --cov=src --cov-report=xml`
5. `dbt build --project-dir dbt --profiles-dir dbt --target ci` dengan fixture
   `tests/fixtures/silver/_normalized`
6. Upload `coverage.xml`; job terpisah `secrets` menjalankan
   `gitleaks detect --no-git --source . --redact --exit-code 1`.

Keterbatasan: integration test tidak dijalankan otomatis di CI GitHub (butuh
service Postgres/Garage/Feast live); dijalankan lokal dengan stack Docker.
