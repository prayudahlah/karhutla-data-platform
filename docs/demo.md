# Demo

## Urutan

1. **Arsitektur dan keputusan teknologi**
   - Tiga node: stream, batch, core.
   - Garage, Redpanda, dbt/DuckDB, Feast, MLflow, FastAPI, Postgres.
2. **Data contract**
   - Buka `/catalog` dan `/lineage`.
   - Tunjukkan empat tabel Gold, termasuk `risk_prediction_daily`.
3. **Alur batch dan stream**
   - Producer FIRMS dan consumer di Redpanda Console.
   - Prefect run dan MLflow.
4. **Quality gate**
   - `pytest -q tests/unit`.
   - `python -m batch.gold.publish --check`.
5. **Prediksi**
   - Buka `/dashboard#tren`.
   - Tunjukkan panel “Risiko hari ini”: 1.192 sel, 207 tinggi.
6. **Observability**
   - Prometheus `http://localhost:9090/targets`.
   - Grafana dashboard **Karhutla Overview**.
   - Alertmanager `http://localhost:9093`.
7. **Security**
   - Buka `/admin` sebagai viewer → 403.
   - Buka sebagai admin → 200.
   - Tunjukkan `data/audit/access.jsonl`.
8. **Backup dan restore**
   - Tunjukkan `backups/<timestamp>/manifest.json`.
   - Tunjukkan `restore-report.json`.
9. **Benchmark**
   - Tunjukkan `docs/benchmark-results.csv` dan grafik.

## Pembagian penjelasan

- Data engineering: ingestion, Silver, Gold.
- ML: fitur, training, MLflow, inference.
- Serving/ops: API, dashboard, observability, auth, backup.
