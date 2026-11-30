# Demo

## Tujuan

Alur demo 10–15 menit untuk menunjukkan pipeline data, Gold, model, serving,
observability, keamanan, dan batasan.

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
   - Sebutkan 202/202 uji dbt lulus.
5. **Prediksi**
   - Dashboard default memakai 30 hari terakhir dari data terbaru.
   - Tunjukkan toggle **Same-day / D–D+2**.
   - Tunjukkan panel same-day: 1.192 sel untuk 30 September 2026.
   - Tunjukkan panel D-D+2: 3.524 sel; 168 tinggi, 113 sedang, 3.243 rendah.
   - Jelaskan banner bahwa data hotspot terbaru 29 November, sedangkan prediksi masih 30 September.
   - API: `/predictions/daily?horizon_days=0` dan `horizon_days=2`.
6. **Observability**
   - Prometheus `http://localhost:9090/targets`.
   - Grafana dashboard **Karhutla Overview**.
   - Grafana dashboard **Karhutla Logs** (Loki + Alloy).
   - Metabase **Karhutla Overview**: `http://127.0.0.1:13000/dashboard/2`.
   - Alertmanager `http://localhost:9093`; tunjukkan notifikasi Telegram.
7. **Security**
   - Buka `/admin` sebagai viewer → 403.
   - Buka sebagai admin → 200.
   - Tunjukkan `data/audit/access.jsonl`.
8. **Backup dan restore**
   - Tunjukkan `backups/<timestamp>/manifest.json`.
   - Tunjukkan `restore-report.json`.
9. **Benchmark**
   - Tunjukkan `docs/benchmark-results.csv` dan grafik.
10. **Batasan dan next step**
    - Model D-D+2 dilatih dari data September; belum retrain.
    - MCD64A1 Oktober–November belum tersedia, label scar belum final.
    - Prediksi yang tersedia masih untuk 30 September 2026.
    - Weather November belum lengkap.

## Bukti yang dibuka

| Bagian | Bukti |
|---|---|
| Gold | `cell_daily` 317.160 baris; 90 tanggal |
| Prediksi | 4.716 baris; 1.192 same-day + 3.524 D-D+2 |
| Iceberg | `python -m batch.gold.publish --check` |
| Log | Grafana **Karhutla Logs**; Loki `:3100`, Alloy `:12345` |
| Metabase | `http://127.0.0.1:13000/dashboard/2`; screenshot `docs/screenshots/metabase-overview.jpg` |
| Telegram | pesan uji Alertmanager |
| Backup | `backups/<timestamp>/` dan `restore-report.json` |
| Benchmark | `docs/benchmark-results.csv`, `docs/screenshots/benchmark.png` |

## Pembagian penjelasan

- Data engineering: ingestion, Silver, Gold.
- ML: fitur, training, MLflow, inference.
- Serving/ops: API, dashboard, observability, auth, backup.

## Artefak presentasi

- Laporan: `docs/final-report.md`
- Slide: `docs/slides-karhutla.pptx`

## Catatan demo

- Jangan menjalankan retrain atau backfill saat demo.
- Jangan menampilkan `.env`, token Telegram, atau isi `alertmanager.yml`.
- Jika API gagal, cek `/health` dan log container sebelum mengganti skenario.
