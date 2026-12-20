# Panduan Memahami Proyek Karhutla Data Platform untuk UAS

> **Status final 19 Desember 2026 (setelah Paket A-E/F):** Seluruh requirement F-01-F-20 telah diimplementasikan dan memiliki bukti di `evidence/`, kecuali **F-06 sebagian/blocker eksternal** (scar MCD64A1 Oktober-November belum tersedia; retrain model ditahan). Catatan audit historis di beberapa bagian dokumen ini dipertahankan sebagai konteks; status final ada di bagian 10 dan `docs/pemetaan-spesifikasi.md`.

Dokumen ini merangkum **apa yang sudah dikerjakan, bagaimana alurnya dari awal sampai akhir, dan bagaimana menjelaskannya saat UAS**. Ditulis berdasarkan kondisi repositori dan audit tanggal 15 Desember 2026.

---

## 1. Identitas Proyek

**Nama:** Karhutla Data Platform (JAGAHUTAN)  
**Mata kuliah:** Desain Aplikasi Big Data (DABD), Sains Data, Universitas Sebelas Maret  
**Tujuan:** Membangun platform data end-to-end untuk **peringatan dini dan analisis risiko kebakaran hutan dan lahan (karhutla)** di Indonesia.

### Masalah yang diselesaikan

1. Hotspot satelit FIRMS banyak yang berupa salah deteksi.
2. Satelit polar hanya melintas 2–4 kali sehari dan data NRT baru tersedia 1–4 jam setelah observasi.
3. Data hotspot, cuaca, kualitas udara, dan area terbakar berasal dari sumber dengan format dan frekuensi berbeda.
4. Data mentah perlu diolah bertahap agar bisa dipakai untuk ML, API, dan dashboard tanpa kehilangan jejak audit.
5. Prediksi risiko perlu disajikan dekat-real-time, tetapi cukup berupa **batch inference harian**, bukan API inferensi online.

### Jawaban singkat jika dosen bertanya: "Proyek ini apa?"

> "Proyek ini adalah platform data end-to-end untuk karhutla. Kami mengumpulkan hotspot FIRMS secara streaming lewat Redpanda, cuaca dan kualitas udara Open-Meteo secara batch, serta area terbakar MCD64A1. Data masuk ke arsitektur medallion Bronze–Silver–Gold di Garage dan Parquet. Gold disimpan sebagai Iceberg v2, lalu disalin ke PostgreSQL untuk serving. Di atasnya ada FastAPI read-only, dashboard React, model ML dengan MLflow dan Feast, serta observability dan backup."

---

## 2. Arsitektur Besar

### Tiga node / VM logis

| Node | Peran | Komponen utama |
|---|---|---|
| `stream` | Ingestion near-stream | Redpanda, Redpanda Console, producer FIRMS |
| `batch` | Batch, lakehouse, ML | Garage, consumer, Prefect worker, DuckDB + dbt, MLflow, Feast |
| `core` | Serving, portal, observability | PostgreSQL, Prefect Server, FastAPI, portal/dashboard, Prometheus, Alertmanager, Grafana, Loki, Alloy, Caddy, Authelia |

Di laptop pengembangan, ketiga node ini dijalankan bersamaan memakai Docker Compose dengan network `karhutla`.

### Diagram alur

```mermaid
flowchart LR
    subgraph Sumber
        F[NASA FIRMS<br/>hotspot NRT]
        O[Open-Meteo<br/>cuaca & kualitas udara]
        M[MCD64A1<br/>burned area]
    end

    subgraph StreamNode["Node Stream"]
        P[Producer Python] --> R[(Redpanda)]
        R --> C[Consumer bronze-firms]
        R -. pesan rusak .-> DQ[Topik DLQ]
    end

    subgraph BatchNode["Node Batch"]
        B[(Bronze Garage<br/>JSON/JSONL/HDF + manifest)]
        S[Silver<br/>normalisasi + dedup + DQ]
        G[Gold dbt + DuckDB<br/>Parquet staging]
        I[(Iceberg v2<br/>canonical Gold)]
        ML[Training & inference ML<br/>Feast + MLflow + Prefect]
    end

    subgraph CoreNode["Node Core"]
        PG[(PostgreSQL<br/>serving cache)]
        API[FastAPI read-only]
        UI[Dashboard React / Portal]
        OBS[Prometheus + Grafana + Loki + Alloy]
        SSO[Caddy + Authelia]
    end

    F --> P
    O -->|Prefect flow| B
    M -->|Prefect flow| B
    C --> B
    DQ --> B
    B --> S --> G --> I
    I --> PG --> API --> UI
    PG --> MB
    I --> ML --> I
    ML --> PG
    SSO --> API
    OBS -. scrape & logs .-> P
    OBS -. scrape & logs .-> C
    OBS -. scrape & logs .-> API
```

### Prinsip utama

- **Bronze tidak boleh hilang.** Silver dan Gold bisa dibangun ulang dari Bronze.
- **Medallion architecture:** raw → validated → curated.
- **Idempotent & bisa di-backfill.** Rerun dan backfill dirancang tidak menggandakan data.
- **At-least-once** untuk stream; duplikat diselesaikan di Silver lewat deduplikasi `event_id`.
- **Pemisahan batch dan stream** tetapi tetap bermuara di Silver/Gold yang sama.
- **Gold canonical ada di Iceberg v2**, Parquet hanya staging dbt, PostgreSQL hanya serving cache.
- **ML inference dijalankan batch harian**, bukan endpoint online publik.

---

## 3. Sumber Data

| Sumber | Jenis | Format | Frekuensi | Prefix Bronze |
|---|---|---|---|---|
| NASA FIRMS | Stream hotspot | JSON event via Redpanda | Polling 10 menit | `bronze/firms` |
| Open-Meteo | Batch terstruktur | JSON per kota | Harian | `bronze/open_meteo` |
| MCD64A1 | Batch biner | HDF per tile | Bulanan | `bronze/mcd64a1` |

### Kontrak event stream FIRMS (schema v1)

- `event_id`: `sha1(lat, lon, acq_date, acq_time, satelit)` → juga dipakai sebagai partition key.
- `event_time`: `acq_ts_utc` (waktu observasi satelit).
- `ingest_time`: `ingested_at` (waktu proses), dipisahkan dari `event_time`.
- `schema_version = 1`.

**Kenapa event time dipisah dari ingest time?**  
Karena keterlambatan data bukan berarti waktu kejadiannya berubah. Dengan pemisahan ini, event terlambat tetap bisa dianalisis berdasarkan waktu kejadian sebenarnya.

---

## 4. Alur Data End-to-End (Jelaskan Ini Saat UAS)

### Langkah 1 — Ingestion ke Bronze

#### A. Jalur streaming FIRMS

1. **Producer Python** (`stream/src/firms_stream.py`) menarik hotspot FIRMS setiap 10 menit.
2. Event divalidasi terhadap schema v1, lalu dikirim ke topik Redpanda `firms.hotspot.raw`.
3. Producer memakai `acks=all` dan idempotence; event ditulis ke spool JSONL lokal dulu sebagai WAL.
4. **Redpanda** menyimpan topik raw dengan partisi 3, retensi 7 hari; topik DLQ 1 partisi, retensi 14 hari.
5. **Consumer** (`stream/src/consumer.py`) membaca dengan group `bronze-firms`, memvalidasi pesan:
   - pesan valid dikumpulkan lalu ditulis ke Garage sebagai objek JSONL;
   - pesan rusak dikirim ke topik DLQ `firms.hotspot.dlq`;
   - offset baru di-commit **setelah** objek Bronze berhasil ditulis → at-least-once.
6. Consumer juga memperbarui watermark freshness (`acq_ts_utc` terbaru) dan metrik lag.

**Bukti/metrik stream:** `produced`, `publish_errors`, `freshness`, `consumed`, `bronze_batches`, `dlq`, `consumer_lag` diekspor lewat port metrik producer 9101 dan consumer 9102.

#### B. Jalur batch Open-Meteo

1. Prefect deployment `open-meteo-bronze-daily` terjadwal harian pukul 02.00 WIB.
2. Flow menarik cuaca dan kualitas udara per kota/provinsi.
3. Setiap objek JSON disimpan ke Garage `bronze/open_meteo` dengan metadata `run_id`.
4. Setiap run menulis **manifest** berisi `run_id`, jumlah objek, `sha256` per objek, dan status/kegagalan.
5. Checksum dibaca ulang setelah objek ditulis untuk verifikasi.

#### C. Jalur batch MCD64A1

1. Prefect deployment `mcd64a1-bronze-monthly` terjadwal bulanan tanggal 5 pukul 06.00 WIB.
2. Flow mencari granule MCD64A1 di CMR NASA, mengunduh file HDF per tile.
3. File HDF disimpan ke Garage `bronze/mcd64a1` beserta manifest dan checksum.
4. Jika granule belum dirilis, run berstatus gagal/tercatat di manifest — ini pernah terjadi untuk Oktober–November 2026.

**Konsep penting untuk UAS:** Bronze tidak hanya menyimpan data mentah, tetapi juga metadata ingestion, manifest run, checksum, dan key objek. Ini yang membuat data bisa diaudit, direplay, dan dibangun ulang.

---

### Langkah 2 — Silver: normalisasi, deduplikasi, quality gate

Silver dibangun dengan dua tahap:

1. **Normalizer Python** (`src/batch/silver/`) mengubah format sumber menjadi Parquet terstruktur di `silver/_normalized/...`:
   - FIRMS JSONL → Parquet dengan tipe kolom jelas, timestamp UTC dan lokal, koordinat, `in_bbox`.
   - Open-Meteo JSON → unnest variabel cuaca/AQ menjadi baris per provinsi/kota/jam UTC.
   - MCD64A1 HDF → piksel terbakar, proyeksi sinusoidal, metadata tile.
2. **dbt + DuckDB** (`dbt/models/silver`) melakukan:
   - deduplikasi berdasarkan business key:
     - FIRMS: `event_id` (ambil `ingested_at` terbaru/lalu `source_file` terbesar);
     - Open-Meteo: `province, city, ts_utc` (ambil `ingestion_timestamp`/`run_id` terbaru);
     - MCD64A1: `tile, burn_date, pixel_row, pixel_col`;
   - uji kualitas (`unique`, `not null`, relasi antar tabel);
   - menulis Parquet final ke `silver/...` dengan kompresi zstd, partisi `date=` (atau `burn_date=` untuk scar).

#### Data quality (DQ)

Setiap normalizer menulis **laporan DQ JSON** ke `silver/_dq/<source>/dataset=<dataset>/run_id=<run_id>.json` berisi:
- jumlah input, accepted, rejected, duplicate;
- daftar check dan pass/fail (not-null, range, rasio duplikat, `in_bbox`, kelengkapan 24 jam cuaca, dll.);
- status `passed` / `failed`.

Baris yang ditolak tidak dibuang diam-diam, tetapi masuk **karantina** `silver/_quarantine/...` beserta alasan dan nomor baris.

**Catatan jujur untuk UAS:** Saat audit, normalizer sudah mencatat status DQ dan menulis karantina, tetapi **gerbang yang memblokir publish Silver saat DQ gagal belum diimplementasikan penuh**. `dbt build` berfungsi sebagai gerbang uji tabel Gold, tetapi blokir otomatis di level normalizer masih menjadi pekerjaan lanjutan.

---

### Langkah 3 — Gold: tabel analitik siap pakai

Gold dibangun oleh dbt dari Silver, bukan dari Bronze:

```bash
task gold-build   # bersihkan Gold dbt -> dbt build --select tag:gold -> katalog
task gold-test    # uji model Gold
task gold-catalog # catalog.json + lineage.json
task gold-publish # publish Parquet ke Iceberg v2 + parity + current.json
task gold-refresh # gold-build lalu gold-publish
```

Empat tabel Gold:

| Tabel | Grain | Isi |
|---|---|---|
| `cell_daily` | `cell_id` × `date` (grid 0,25°) | fitur hotspot, scar, cuaca, AQ, label risiko per sel-hari |
| `province_daily` | `province` × `date` | agregat hotspot tier, FRP, scar kumulatif, cuaca, AQ per provinsi |
| `burn_scar_monthly` | `burn_month` × `province` | luas area terbakar bulanan per provinsi |
| `risk_prediction_daily` | `date` × `target_date` × `cell_id` | hasil inference model: `risk_score`, `risk_tier`, `model_version`, `predicted_at` |

Fakta angka yang saat ini cocok dengan `evidence/numbers.json` dan data lokal:
- `cell_daily`: 317.160 baris (90 tanggal, 1 Sep–29 Nov 2026).
- `province_daily`: 3.420 baris.
- `burn_scar_monthly`: 68 baris.
- `risk_prediction_daily`: 4.716 baris (1.192 same-day + 3.524 D–D+2 untuk 30 September 2026).
- Silver FIRMS final: 1.064.494 baris setelah dedup (3.010 duplikat dibuang).
- Scar: 36.924 piksel ≈ 7.923,89 km².

**Konsep Gold yang penting:**
- Gold adalah curated layer: sudah berbentuk fact/agregat/fitur dengan grain dan business key jelas.
- Grid spasial 0,25° (70 × 186 sel), `cell_id` berupa indeks baris/kolom.
- Semua uji rekonsiliasi (hotspot, tier, scar, label) dijalankan otomatis di `dbt/tests/`.

---

### Langkah 4 — Gold canonical: Iceberg v2

Setelah dbt selesai menulis Parquet staging, `python -m batch.gold.publish` melakukan:

1. Menulis Parquet Gold ke **Apache Iceberg v2** (canonical Gold):
   - `cell_daily` dan `province_daily` dipartisi per `date`;
   - `burn_scar_monthly` dipartisi per `burn_month`;
   - `risk_prediction_daily` per tanggal prediksi.
2. Menjalankan **parity check** Parquet vs Iceberg (jumlah baris dan checksum agregat).
3. Menulis pointer `current.json` yang menunjuk snapshot aktif; pointer hanya berubah jika semua tabel lolos parity.

Yang sudah didukung dan diuji:
- **snapshot/versioning** (setiap publish menghasilkan snapshot; disimpan 30 hari dengan minimal 2 snapshot);
- **upsert per partisi tanggal** (delete + append partisi);
- **schema evolution** (demo menambah kolom);
- **expire snapshot**;
- **backup dan restore katalog + warehouse Iceberg**;
- `--check`, `--verify` untuk audit.

**Kenapa Iceberg?** Karena Gold dipakai bersama oleh ML, API, dan dashboard. Dibutuhkan versi tabel yang bisa ditunjukkan, update/upsert yang aman, dan schema evolution. Parquet saja tidak punya metadata snapshot/transaksi setara.

**Catatan batasan:** ADR-002 menyebut warehouse Iceberg yang dipakai adalah lokal; jalur Garage S3 untuk Iceberg sudah ada integration test-nya tetapi belum menjadi jalur utama yang terbukti penuh. Baseline ML same-day juga masih membaca Parquet `hotspot_cell_day` sebagai pengecualian transisi.

---

### Langkah 5 — Serving: PostgreSQL → FastAPI → Dashboard

1. `python -m serving.sync_marts` membaca snapshot Iceberg aktif (`current.json`), lalu menyalin empat mart ke PostgreSQL dengan `CREATE OR REPLACE TABLE`:
   - `gold_cell_daily`
   - `gold_province_daily`
   - `gold_burn_scar_monthly`
   - `gold_risk_prediction_daily`
2. **FastAPI read-only** (`src/serving/`) membaca PostgreSQL lewat DuckDB attach bila `DATABASE_DSN` diisi; tanpa DSN ia bisa membaca Parquet untuk lokal/tes.
3. Endpoint utama yang tersedia:
   - `/health` — jumlah baris, freshness, snapshot Iceberg, status `stale`, status prediksi;
   - `/livez` — liveness container;
   - `/meta/provinces`;
   - `/hotspots/daily`, `/hotspots/daily/total`, `/hotspots/summary`;
   - `/frp/daily`;
   - `/burn-scar/monthly`, `/burn-scar/cumulative`;
   - `/weather/daily`, `/air-quality/daily`;
   - `/cells/hotspots` — peta sel 0,25°;
   - `/predictions/daily` — prediksi `horizon_days=0` (same-day) atau `2` (D–D+2), mendukung `province`, `limit`, `offset`;
   - `/catalog`, `/catalog/{name}`, `/lineage`;
   - `/dashboard`, `/portal`, `/admin`, `/ops/status`.
4. Parameter tanggal tidak valid menghasilkan **HTTP 400** (bukan 422) dengan pesan error.
5. OpenAPI otomatis tersedia di `/docs` dan `/openapi.json`.
6. **Dashboard React** ada di `/dashboard` (sumber di `frontend/dashboard`, di-build ke `src/serving/static/dashboard-react/`), memanggil API yang sama:
   - filter provinsi dan rentang tanggal;
   - panel sebaran & dampak: peta hotspot, tier, FRP, scar, sel aktif;
   - panel tren & prediksi: tren hotspot, FRP, kalender harian, horizon prediksi, kesiapan model;
   - informasi freshness dari `/health`.
8. Portal React menyediakan halaman `/catalog` dan `/lineage`.

**Alur penjelasan serving:**  
`dbt → Parquet staging → Iceberg canonical → sync_marts → PostgreSQL → FastAPI → Dashboard React/Portal`

---

## 5. Machine Learning

### Tujuan model

Memprediksi **risiko hotspot kuat/sedang per sel 0,25° per hari**. Ini klasifikasi biner (bukan regresi), dengan proporsi positif sekitar 13%, sehingga metrik utama yang dipakai adalah **PR-AUC**, bukan akurasi.

### Data dan label

- Dataset latih berasal dari Gold `hotspot_cell_day` (fitur) dan label berdasarkan tier hotspot:
  - positif = hotspot `kuat` atau `sedang`;
  - negatif = hanya `lemah`/`kandidat`;
  - `kandidat` bukan langsung dijadikan negatif tanpa alasan — kontrak label diatur hati-hati.
- Untuk label berbasis scar: burn scar harus tersedia pada jendela -7 sampai +7 hari. Karena scar Oktober belum tersedia, label scar Oktober–November berstatus `incomplete` (62.834 dari 79.111 sel-hari) dan **tidak boleh dipakai retrain sembarangan**.
- Split berbasis **waktu** (bukan acak) untuk menghindari data leakage:
  - train / valid / test dipisah menurut tanggal;
  - ada `purge_days` untuk mencegah kebocoran antar jendela;
  - seed tetap (`ML_RANDOM_STATE=42`).
- Test window yang sudah pernah dievaluasi ditandai `seen` di `experiments/registry.yaml` agar tidak dipakai tuning berulang.

### Model dan eksperimen

- **Baseline:** Logistic Regression (29 fitur setelah seleksi VIF, C=10, dengan proteksi `n_hotspot`), pipeline lengkap disimpan (imputer + log1p + scaler + one-hot + model).
- **Kandidat:** LightGBM dengan fitur yang sama.
- **Eksperimen spasial (spatial holdout)** pernah dijalankan untuk menguji generalisasi wilayah; hasilnya model penuh belum mengalahkan baseline `n_hotspot` di wilayah baru, sehingga menjadi catatan kejujuran di laporan.
- **Pipeline temporal:** fitur siap-model ditulis ke Gold, didaftarkan ke **Feast** (entity + feature view + feature service), lalu diambil dengan **point-in-time join** sebelum training.
- **Tracking:** **MLflow** mencatat parent run + nested run, parameter, metrik, artifact, `git_commit`, dan registered model dengan alias `candidate`/`champion`.
- **Konfigurasi beku:** file di `experiments/` (mis. `lr-baseline.yaml`, `lgbm-baseline.yaml`, `pipeline.yaml`) disertai hash; perubahan konfigurasi harus disengaja.

### Dua jalur inference

1. **Same-day** (`horizon_days=0`): model temporal LR/LightGBM memprediksi risiko hari D.
2. **D–D+2** (`horizon_days=2`): model `cell-risk-3d` (LightGBM) memprediksi risiko 3 hari ke depan; fitur label dan tier hotspot langsung dikeluarkan untuk mengurangi leakage. Catatan: target D–D+2 masih mencakup hari D, jadi ini "risiko tiga hari termasuk hari ini", bukan early warning murni.

### Alur inference harian

```bash
python -m flows.ml_inference --date 2026-09-30
```

Flow Prefect `ml-inference-daily` (jadwal 04.00 WIB) menjalankan:
1. bangun fitur dari Gold;
2. pilih model dari direktori run terbaru yang dipatok;
3. prediksi same-day dan D–D+2;
4. tulis `risk_prediction_daily` ke Parquet → publish Iceberg + parity;
5. sync ke PostgreSQL bila DSN tersedia.

Kolom penting tabel prediksi: `date`, `target_date`, `horizon_days`, `cell_id`, `province`, `risk_score`, `risk_tier`, `model_version`, `predicted_at`.

**Catatan final:** kolom `input_record_id`, `model_version`, `predicted_at`, `risk_score`, `risk_tier`, `status` sudah ada dan diverifikasi pada prediksi 2026-11-29 (190 same-day + 3.524 D-D+2); lihat `evidence/F-12-predictions.md`.

### Freshness prediksi

`/health` menghitung umur prediksi dari `max(predicted_at)`. Jika lebih dari `PREDICTION_STALE_HOURS` (default 26 jam), status prediksi ditandai `stale`. Dashboard wajib menampilkan `predicted_at` agar pengguna tahu prediksi bukan real-time.

---

## 6. Orkestrasi dengan Prefect

File `prefect.yaml` mendefinisikan 6 deployment:

| Deployment | Jadwal | Fungsi |
|---|---|---|
| `open-meteo-bronze-daily` | Harian 02.00 WIB | Ingest cuaca + AQ ke Bronze |
| `mcd64a1-bronze-monthly` | Bulanan tgl 5 06.00 WIB | Ingest burned area ke Bronze |
| `gold-daily` | Harian 03.00 WIB | Katalog + publish Gold + sync Postgres |
| `ml-inference-daily` | Harian 04.00 WIB | Inferensi risiko harian |
| `gold-maintenance-weekly` | Minggu 05.00 WIB | Expire snapshot + backup katalog + verify |
| `ml-temporal-training` | Manual | Training LR + LightGBM via Feast + MLflow |

Cara kerja:
- **Prefect Server** menyimpan state, deployment, jadwal, dan UI.
- **Prefect Services** menjalankan scheduler dan services (agar jadwal benar-benar dieksekusi).
- **Prefect Worker** mengeksekusi flow di work pool `default`.
- Flow bisa dijalankan manual via CLI (`python -m flows...`) atau lewat UI/CLI Prefect.

**Status saat ini:** 6 deployment sudah terdaftar di Prefect Server dan worker berjalan. Namun container worker berbasis image lama `karhutla/python:local`; import `lightgbm` di dalamnya gagal karena `libgomp.so.1` belum ada di image. Untuk flow ML di container, `docker/Dockerfile.python` perlu menambahkan `libgomp1` lalu rebuild. Flow non-ML dan eksekusi manual dari host tetap bisa berjalan.

---

## 7. Observability & Alerting

### Metrik

- Producer dan consumer mengekspor **metrik Prometheus** lewat port 9101/9102.
- API mengekspor `/metrics`: counter request dan histogram latency.
- Prometheus men-scrape tiga target: `karhutla-api`, `firms-producer`, `firms-consumer`.
- Grafana menyediakan dashboard **Karhutla Overview** dan **Karhutla Logs**.

### Log terpusat

- **Loki** menyimpan log container dengan retensi 7 hari (`168h`).
- **Alloy** mengumpulkan log container lewat `docker-socket-proxy` read-only, lalu mengirim ke Loki.
- Alloy juga meredaksi token Telegram, header Authorization, password, dan secret umum.
**Catatan final:** Alloy proxy sudah memakai `NETWORKS=1`, structured log JSON `timestamp/severity/service/run_id` aktif untuk API/producer/consumer/flow/worker host, dan tracing error + alert tervalidasi; lihat `evidence/F-14-observability.md` dan `F-15-alerts.md`.

### Tiga alert Prometheus

Rule ada di `infra/prometheus/rules/karhutla.yml`:

1. `KarhutlaProducerDown` — producer tidak bisa di-scrape 2 menit.
2. `KarhutlaConsumerLagOrFreshnessHigh` — lag > 5000 atau freshness > 3 jam selama 10 menit.
3. `KarhutlaApiErrorRateHigh` — rasio 5xx API > 5% selama 5 menit.

Alertmanager sudah aktif dan dikonfigurasi mengirim notifikasi ke **Telegram** (token/chat id di `.env`, config dirender lewat `scripts/render_alertmanager.py`).

**Catatan final:** Alert A `KarhutlaPrefectJobFailed`, B `KarhutlaConsumerLagOrFreshnessHigh` (polling >30 menit), dan C `KarhutlaNodeResourceHigh` (RAM/disk >93%) sudah terpasang dan diuji end-to-end trigger?Alertmanager?Telegram?clear/resolved; lihat `evidence/F-15-alerts.md` dan `docs/runbooks/alert.md`.

---

## 8. Keamanan & Governance

### Autentikasi dan otorisasi

- **Authelia + Caddy `forward_auth`** melindungi portal, API, Grafana dan Prefect.
- Tiga role:
  - `viewer`: portal, dashboard, endpoint read-only;
  - `operator`: `/ops/status` (read-only operasional);
  - `admin`: `/admin`, Prefect, Grafana, pengelolaan layanan.
- FastAPI juga memeriksa header `Remote-User`/`Remote-Groups` saat `AUTH_REQUIRED=true` (default aman).
- Tanpa login → **401**; viewer mencoba akses admin → **403**; admin/operator → **200**.
- Audit log akses sensitif (`/admin`, `/ops`, `/predictions`) ditulis JSONL ke `data/audit/access.jsonl`.
- CORS memakai allowlist `CORS_ORIGINS`; default kosong.

### Secrets

- `.env` tidak di-commit (gitignored), `.env.example` hanya placeholder.
- File hasil render (`infra/authelia/configuration.yml`, `users.yml`, `infra/alertmanager/alertmanager.yml`) gitignored.
- CI menjalankan gitleaks untuk working tree.
**Catatan final:** hash demo lama di riwayat Git sudah dirotasi; file users.yml tidak lagi ter-track; riwayat tidak ditulis ulang tanpa persetujuan pemilik (risk register R-02, prosedur `git filter-repo` di `docs/security.md`).

### Governance data

- **Data contract** untuk 5 dataset Silver dan 4 tabel Gold di `docs/data-contracts/*.yml`: owner, layer, status, location, grain, schema, freshness, retention, classification, quality_rules, consumers.
- **Catalog & lineage**: `python -m batch.gold.catalog` menghasilkan `catalog.json` (4 tabel Gold implemented) dan `lineage.json` (13 node, 13 edge Bronze → Silver → Gold).
- **Keterbatasan:** lineage masih statis dari kontrak dan belum mencatat `run_id` per eksekusi; `metadata/datasets` baru berisi 1 entri katalog raw (`firms_hotspot_raw.yaml`).

---

## 9. Backup, Recovery, dan Reproducibility

### Backup & restore

- `scripts/backup.py` / `task backup`: dump PostgreSQL (`pg_dump`) + backup katalog & warehouse Iceberg (`batch.gold.publish --backup`).
- `scripts/restore.py` / `task restore`: restore ke database uji `karhutla_restore` dan folder Iceberg uji, lalu hitung baris serta parity `--check`.
- `scripts/backup_garage.py`: backup/restore objek bucket Garage per prefix (terpisah dari `task backup` utama).
- Output backup: `backups/<stamp>/` berisi `postgres.dump`, `iceberg/`, `manifest.json` (memuat `created_at`, `git_commit`, path, ukuran).
- `docs/runbooks/recovery.md` mendokumentasikan RPO 24 jam dan RTO 1 jam layanan / 2 jam Gold, jadwal backup Windows, serta langkah uji restart.
**Catatan final:** `scripts/backup.py` sudah mencakup Postgres, Iceberg, Garage (sha256 per objek), dan MLflow; restore Postgres/Iceberg/Garage/MLflow dan failure timeline 19 Des 2026 terverifikasi di `evidence/F-17-recovery.md` dan `docs/runbooks/recovery.md`.

### Testing & CI

- Unit test: ratusan test (`tests/unit/`), fixture tersedia, `pytest`, `ruff`, dan `dbt build` dijalankan di CI GitHub Actions.
- CI juga menjalankan `scripts/check_docs_numbers.py` untuk memastikan angka dokumen cocok dengan `evidence/numbers.json`.
- Ada 4 berkas integration test (Garage Bronze, Iceberg Garage, Postgres serving, Feast PIT), tetapi test tersebut di-skip bila env/DSN tidak tersedia.
**Catatan final:** 590 unit test/66 berkas lulus exit 0, coverage **76,19%** (ambang 40% via `fail_under=40`); integration test 4/4 PASS per berkas (catatan: satu invocation gabungan timeout lokal 280 dtk); `docs/TESTING.md`, `evidence/F-18-tests.md`; CI menjalankan lint/cov/dbt/gitleaks.
- Reproducibility: seed ML tetap, konfigurasi beku ber-hash, `git_commit` dicatat di MLflow dan backup manifest, `evidence/numbers.json` sebagai angka kanonik.

---

## 10. Status Implementasi Requirement F-01 - F-20 (final 19 Desember 2026)

| Req | Topik | Status final | Bukti/inti |
|---|---|---|---|
| F-01 | Deployment & isolasi | Selesai | Clean-clone deploy `f6a1b98` + restart 7 container data identik; healthcheck/resource limit/loopback/topologi (`evidence/F-01-deployment.md`) |
| F-02 | Batch & schedule | Selesai | 3 deployment Prefect auto-scheduled Completed; idempotensi raw 5 objek; retry gagal -> sukses (`F-02`) |
| F-03 | Transformasi, retry, backfill | Selesai | Policy merge FIRMS SP > non-NRT > NRT; Silver incremental setara dbt; backfill dua kali 18/18 skip (`F-03`, `docs/transform-policy.md`) |
| F-04 | Stream processing | Selesai | Consumer otomatis; restart backlog lag 3 -> 0; topik 3 partisi/retensi 7 hari; CSV/SVG lag-throughput (`F-04`) |
| F-05 | Event-time, late, dedup, DLQ | Selesai | Late drop `firms_late_dropped_total=1`; out-of-order accepted; malformed -> DLQ; repair replay + `replay_dlq.py`; dedup 1.067.504 -> 1.064.494 (`F-05`, `docs/streaming-policy.md`) |
| F-06 | Medallion | **Sebagian (blocker eksternal)** | Bronze/Silver/Gold + metadata/lineage lengkap; **MCD64A1 Okt-Nov 0 granule** -> label scar belum final & retrain ditahan (`F-07/08/09`, `docs/data-dictionary.md`) |
| F-07 | Penyimpanan analitik | Selesai | Parquet zstd + Iceberg v2 canonical; snapshot 4 tabel, parity, upsert, schema evolution, expire, backup/restore; integration Garage PASS (`F-07`, `ADR-002`) |
| F-08 | DQ gate | Selesai | DQ Open-Meteo terbaru passed 0 rejected; FIRMS 1.067.504 -> 1.064.494 unik (3.010 duplikat), 0 quarantine; threshold gate (`F-08`) |
| F-09 | Metadata & lineage | Selesai | Katalog 4 Gold + 4 raw lengkap (owner/schema/classification/retention/refresh/location/consumers); lineage nyata Bronze -> Silver -> Gold -> Consumer dengan `run_id` (`F-09`) |
| F-10 | Serving SQL & API | Selesai | 4 mart Postgres, 17 endpoint serving (14 data + `/health` + `/livez` + `/readyz`), kontrak liveness/readiness dipisah, OpenAPI, contoh seluruh endpoint + validasi parameter 400 (`F-10`, `docs/serving.md`) |
| F-11 | ML dataset & eksperimen | Selesai | MLflow 2 run test set sama (5.302/635): PR-AUC LR 0,6311 vs LGBM 0,7156; tags code/dataset/model version + Model Registry v1 READY (`F-11`, `docs/ml-experiment-log.md`) |
| F-12 | Integrasi inference | Selesai | Prediksi 2026-11-29: 190 same-day + 3.524 D-D+2; total 8.430 (termasuk 4.716 historis); `input_record_id`/`status`/`model_version`; stale=false (`F-12`) |
| F-13 | Dashboard | Selesai | Walkthrough 5 halaman 200; rekonsiliasi API vs SQL 2 rentang hotspot/FRP & 2 horizon prediksi cocok sempurna (`F-13`) |
| F-14 | Metrics & structured logs | Selesai | Prometheus, structured log JSON + `run_id`, tracing error inference/API, Grafana/Loki/Alloy (`F-14`) |
| F-15 | Tiga alert | Selesai | Alert A job gagal, B lag/polling freshness, C resource >93%; timeline trigger -> Telegram -> resolved; runbook (`F-15`) |
| F-16 | Keamanan | Selesai | Access matrix, 401/403 tests 35 passed, audit log `run_id`, config/secret audit 0 temuan tracked, risk register + threat checklist; `AUTH_REQUIRED=true` default termasuk lokal, bypass `false` hanya opsional via `.env`; SSO lokal `:18443` (`F-16`) |
| F-17 | Recovery/backup | Selesai | Backup segar 20261219T022547Z + checksum; restore Postgres/Iceberg RTO 33,64 dtk ok, Garage 2.704 objek verified, MLflow 40 file verified; failure timeline API 12,73 dtk (`F-17`) |
| F-18 | Tests & reproducibility | Selesai | Coverage 76,19% >= 40%; 590 unit test/66 berkas lulus; integration 4/4 PASS per berkas; `docs/TESTING.md`; CI lint/cov/dbt/gitleaks (`F-18`) |
| F-19 | Profiling & trade-off | Selesai | Benchmark serving before/after, batch 5 sampel ~10,6 dtk/31-40rb baris/dt, stream freshness event+poll, resource/disk, config diff, bottleneck; CSV/grafik (`F-19`, `docs/benchmark.md`) - bukan SLA |
| F-20 | Demo & laporan | Selesai | Laporan final, PPTX 13 slide, demo script + video visual walkthrough senyap 82 dtk, evidence table, daftar kontribusi template, spreadsheet checklist diperbarui, pemetaan spesifikasi (`F-20-demo-report.md`, `docs/pemetaan-spesifikasi.md`) |


**Cara menjawab jika ditanya "sudah sampai mana?"**

> "Secara implementasi inti sudah berjalan end-to-end dan seluruh requirement F-01-F-20 sudah dibuktikan, kecuali F-06 yang sebagian karena blocker eksternal: granule MCD64A1 Oktober-November 2026 belum tersedia sehingga label scar belum final dan retrain model ditahan. Pipeline Bronze/Silver/Gold, Iceberg, serving, dashboard, ML/MLflow, inference, observability, alert, security, backup/restore, testing, benchmark, dan dokumen/demo sudah selesai; residual teknis dicatat jujur di laporan akhir."

---

## 11. Batasan dan Catatan Jujur yang Perlu Disampaikan

1. **MCD64A1 Oktober-November 2026 belum tersedia (0 granule)**; label scar Oktober-November belum final. Jangan retrain model sebelum label lengkap. Prediksi terakhir adalah snapshot 2026-11-29 (190 same-day + 3.524 D-D+2; total tabel 8.430 = 4.716 historis 30 Sep + 3.714 terkini) dan retrain model scar ditahan (F-06 blocker).
2. **Open-Meteo weather November** gagal HTTP 400 saat backfill archive; forecast harian tetap berjalan. Data cuaca November historis tidak lengkap dan dicatat di `docs/data-sources.md`/`evidence/F-03-backfill.md`.
3. **Snapshot kanonik lokal adalah 2026-11-29**; `/health` menunjukkan `latest_date=2026-11-29`, `iceberg.stale=false`, `predictions.rows=8430`, `predictions.stale=false`, snapshot Iceberg `published_at=2026-12-18T21:35:39Z`. Screenshot prediksi lama (`same-day-inference.jpg`, `prediction-table-end-to-end.jpg`) adalah bukti historis 30 Sep 2026.
4. **Status layanan:** seluruh service utama sehat (`scripts/verify_deploy.py` ok, `probe_failures=[]`); Alloy/structured log/tracing dan worker host Windows (Task Scheduler) sudah diperbaiki; resource uji sudah dibersihkan kecuali group kosong `pkgb-test-20261219` yang tercatat di coordinator Redpanda (offset committed, tidak dipakai produksi).
5. **ADR-001, ADR-004, ADR-005 sudah berstatus Accepted** dengan bukti; ADR-002/003 sudah ditambah update bukti final. Seluruh ADR ada di `docs/adr/`.
6. **Residual yang diakui:** VM produksi terpisah belum diuji; backup lokal single-host belum off-site; state Prefect/Redpanda dipulihkan via rebuild/replay; benchmark bukan SLA; integration test 4/4 PASS per berkas tetapi satu invocation gabungan timeout lokal 280 dtk; 3 commit lama hash demo dirotasi tanpa rewrite riwayat (butuh persetujuan pemilik); operator read-only; video demo saat ini visual walkthrough senyap (tanpa presenter/voice-over); nama anggota di `docs/contributions.md` masih placeholder untuk diisi.
7. **Tidak ada data sintetis untuk dataset.** Uji fault injection/DLQ memakai salinan event asli yang dimodifikasi di topik/prefix terisolasi dan terdokumentasi.

---

## 12. Naskah Singkat Menjelaskan Alur Saat Presentasi/UAS

Bisa dibacakan kurang lebih 3–5 menit:

1. **Latar belakang:** Karhutla butuh peringatan dini. Data hotspot satelit saja tidak cukup karena banyak salah deteksi dan keterlambatan 1–4 jam, sehingga kami menggabungkan cuaca, kualitas udara, dan riwayat area terbakar.
2. **Sumber data:** FIRMS (stream), Open-Meteo (batch JSON), MCD64A1 (batch HDF bulanan).
3. **Bronze:** Producer menarik FIRMS tiap 10 menit, mengirim ke Redpanda. Consumer menulis JSONL ke Garage setelah validasi, commit offset setelah tertulis, dan pesan rusak masuk DLQ. Open-Meteo dan MCD64A1 masuk lewat flow Prefect dengan manifest dan checksum.
4. **Silver:** Normalizer Python mengubah format menjadi Parquet. dbt + DuckDB melakukan deduplikasi berdasarkan business key, uji kualitas, dan menulis Parquet final. Laporan DQ JSON dan karantina tersedia.
5. **Gold:** dbt membangun empat tabel: `cell_daily`, `province_daily`, `burn_scar_monthly`, dan `risk_prediction_daily`. Setelah itu `gold-publish` menulis Iceberg v2 sebagai canonical Gold, dengan parity check, snapshot, upsert, schema evolution, dan expire.
6. **Serving:** `sync_marts` menyalin snapshot Iceberg ke PostgreSQL. FastAPI read-only menyajikan endpoint hotspot, FRP, scar, cuaca, AQ, peta sel, dan prediksi. Dashboard React membaca API.
7. **ML:** Fitur dari Gold didaftarkan ke Feast, diambil dengan point-in-time join, lalu training LR baseline dan LightGBM dicatat di MLflow. Split berbasis waktu, metrik PR-AUC, konfigurasi beku. Inference harian menulis prediksi same-day dan D–D+2 dengan `model_version` dan `predicted_at`.
8. **Operasional:** Prometheus/Grafana untuk metrik, Loki/Alloy untuk log, Alertmanager ke Telegram. Authelia/Caddy untuk SSO dan role viewer/operator/admin, audit log akses. Backup Postgres + Iceberg + Garage, drill restore diuji.
9. **Penutup jujur:** Inti pipeline berjalan end-to-end dengan bukti F-01-F-20; satu-satunya requirement yang belum penuh adalah F-06 karena granule scar MCD64A1 Oktober-November 2026 belum tersedia sehingga label scar belum final dan retrain ditahan. Residual teknis lain (VM produksi, backup off-site, benchmark bukan SLA, video walkthrough senyap, nama kontribusi) dicatat di laporan akhir.

---

## 13. Kemungkinan Pertanyaan Dosen & Jawaban Singkat

**Q: Kenapa memakai Redpanda, bukan Kafka?**  
A: Redpanda lebih ringan, satu binary, tanpa ZooKeeper, cocok untuk tiga laptop/VM dengan RAM terbatas. Kafka + ZooKeeper dianggap terlalu berat. Kita tetap memakai API Kafka lewat `confluent-kafka`.

**Q: Kenapa at-least-once, bukan exactly-once?**  
A: Sink-nya object storage (Garage), yang tidak bisa menjamin exactly-once transaksi. Kami memilih at-least-once dan menyelesaikan duplikat di Silver dengan deduplikasi `event_id`. Offset di-commit setelah objek Bronze tertulis.

**Q: Apa bedanya event time dan ingest time?**  
A: Event time adalah waktu observasi satelit (`acq_ts_utc`), ingest time adalah waktu data diproses (`ingested_at`). Pemisahan ini penting untuk menangani keterlambatan dan analisis berbasis waktu kejadian.

**Q: Kenapa perlu Bronze, tidak langsung Silver?**  
A: Bronze adalah raw immutable + manifest + checksum untuk replay dan audit. Kalau ada bug normalisasi atau perubahan aturan, Silver dan Gold bisa dibangun ulang dari Bronze tanpa kehilangan data.

**Q: Kenapa Parquet + Iceberg?**  
A: Parquet zstd efisien untuk analitik. Iceberg v2 memberi snapshot/versioning, upsert/transaction setara, dan schema evolution yang dibutuhkan Gold yang dipakai bersama ML, API, dan dashboard.

**Q: Kenapa DuckDB + dbt, bukan Spark?**  
A: Data relatif kecil (sekitar 100 MB/bulan) dan hardware terbatas. DuckDB satu proses, tanpa cluster, mudah diintegrasikan dengan dbt. Spark dianggap terlalu berat.

**Q: Kenapa serving pakai PostgreSQL?**  
A: PostgreSQL adalah serving cache yang mudah diakses FastAPI dan tool BI. Sumber kebenaran tetap Iceberg; `sync_marts` menyalin snapshot aktif ke Postgres.

**Q: Kenapa inference batch, bukan API online?**  
A: Prediksi dipakai untuk dashboard/peringatan, datanya harian, dan latensi sumber 1–4 jam. Batch inference harian lebih sederhana, mengurangi layanan dan permukaan serangan, serta tidak butuh endpoint inferensi publik.

**Q: Kenapa metrik PR-AUC?**  
A: Kelas positif hanya sekitar 13%, jadi akurasi menyesatkan. PR-AUC lebih informatif untuk ketidakseimbangan kelas.

**Q: Bagaimana mencegah data leakage?**  
A: Split berbasis waktu, purge days antar jendela, fitur hanya dari masa lalu (D-7..D-1), Feast point-in-time join, test window dibekukan/ditandai `seen`, dan fitur yang terlalu dekat dengan label dikeluarkan pada model D–D+2.

**Q: Bagaimana keamanan akses?**  
A: Caddy + Authelia forward_auth, tiga role, API memeriksa header identitas, 401/403 diuji, audit log JSONL, secret di `.env` gitignored, gitleaks di CI.

**Q: Bagaimana recovery?**  
A: Backup harian Postgres + katalog/warehouse Iceberg, ditambah script backup Garage. Restore diuji ke DB/folder sementara dan dibandingkan jumlah baris + checksum/parity. Target RPO 24 jam, RTO 1–2 jam.

**Q: Apa kelemahan proyek saat ini?**  
A: Sebutkan yang di bagian 10–11: scar Okt–Nov belum tersedia, idempotensi raw Open-Meteo, Silver full rebuild, late-data policy, DQ gate otomatis, lineage per run, structured log, penyesuaian alert, integration test bersih, benchmark 30 sampel, dan sinkronisasi dokumen/evidence. Menyebutkan batasan dengan jujur justru menunjukkan pemahaman.

---

## 14. Peta File Penting di Repo

| Kebutuhan | Lokasi |
|---|---|
| Ringkasan proyek | `README.md` |
| Arsitektur & keputusan | `docs/architecture.md`, `docs/adr/` |
| Kontrak data | `docs/data-contracts/*.yml` |
| Panduan serving | `docs/serving.md` |
| Pipeline ML | `docs/ml-temporal-pipeline.md`, `experiments/`, `src/ml/` |
| Stream | `stream/src/`, `compose/vps-stream.yml` |
| Bronze/Silver batch | `src/ingest/`, `src/batch/silver/`, `dbt/models/silver/` |
| Gold & Iceberg | `dbt/models/gold/`, `src/batch/gold/` |
| Serving API | `src/serving/`, `frontend/dashboard/`, `frontend/portal/` |
| Prefect flows | `flows/`, `prefect.yaml` |
| Observability | `compose/observability.yml`, `infra/prometheus/`, `infra/grafana/`, `infra/alloy/`, `infra/loki/` |
| Keamanan | `compose/vps-portal.yml`, `infra/authelia/`, `infra/caddy/`, `docs/security.md` |
| Backup/recovery | `scripts/backup.py`, `scripts/restore.py`, `scripts/backup_garage.py`, `docs/runbooks/recovery.md` |
| Bukti & angka | `evidence/README.md`, `evidence/numbers.json`, `evidence/artifacts/` |
| Jadwal & task | `Taskfile.yml`, `prefect.yaml` |
| Laporan/demo | `docs/final-report.md`, `docs/demo.md`, `docs/slides-karhutla.pptx` |

---

## 15. Perintah Penting untuk Demo

```bash
# Melihat semua task
task --list

# Menyalakan stack penuh (contoh file Compose yang dipakai di lokal)
docker compose --env-file .env \
  -f compose/base.yml -f compose/vps-stream.yml -f compose/dev.yml \
  -f compose/vps-batch.yml -f compose/vps-core.yml \
  -f compose/vps-portal.yml -f compose/observability.yml \
  -f compose/local.override.yml --profile full --profile sso up -d

# Batch & Gold
task dbt-build
task gold-build
task gold-test
task gold-publish
task gold-refresh
task gold-maintenance

# Serving
task serving-sync
task serving-dev

# ML
task ml-audit
task ml-dataset
task ml-train -- --model lr --features t3
task ml-features
task feast-apply
task feast-materialize
task ml-pipeline
python -m flows.ml_inference --date 2026-09-30

# Operasional
task backup
task restore-latest
task benchmark
task docs-check
```

URL lokal utama saat stack berjalan:
- API & dashboard: `http://127.0.0.1:8010` (`/docs`, `/dashboard`, `/portal`, `/catalog`, `/lineage`)
- Prometheus: `http://127.0.0.1:9090`
- Alertmanager: `http://127.0.0.1:9093`
- Grafana: `https://grafana.127.0.0.1.nip.io:18443`
- Prefect: `http://127.0.0.1:4200`
- MLflow: `http://127.0.0.1:15000`

- Garage WebUI: `http://127.0.0.1:3909`
- Redpanda Console: `http://127.0.0.1:18080`
- Loki: `http://127.0.0.1:3100`
- Alloy: `http://127.0.0.1:12345`
