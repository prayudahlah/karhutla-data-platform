# Handoff — Aulia

Tanggal: 30 November 2026
Branch aktif: `feat/p1-hardening`
Commit terakhir: `69b7dd3` — `feat: selesaikan P1 hardening`

## 1. Tujuan handoff

Dokumen ini merangkum:

1. pekerjaan yang sudah selesai;
2. pekerjaan Aulia sebelumnya;
3. pekerjaan yang harus dilanjutkan Aulia;
4. batasan dan aturan review/merge.

## 2. Status singkat

| Item | Status |
|---|---|
| Evidence F-01–F-20 | 20/20 selesai, 6 punya catatan |
| P0 | API Postgres, F-03, F-20, PR dibuka |
| P1 | operator, SQL, MLflow, DQ, Garage backup, Metabase |
| Container Karhutla | 19 service aktif |
| PR terbuka | #26, #27, #28, #29 |
| Merge | **Belum ada yang di-merge** |

PR:

- #26 — `feat/rambat-verse1` → `dev`
- #27 — `feat/cell-risk-3d` → `feat/rambat-verse1`
- #28 — `feat/centralized-log` → `feat/cell-risk-3d`
- #29 — `feat/p1-hardening` → `feat/centralized-log`

Jangan merge tanpa persetujuan pemilik PR/pengguna.

## 3. Yang sudah dikerjakan Yuda

### Data dan Gold

- Audit repo, branch, arsitektur, dan frontend.
- Menjalankan stack Compose penuh.
- M3–M7:
  - inference same-day;
  - kontrak dan tabel prediksi;
  - endpoint `/predictions/daily`;
  - panel dashboard;
  - metrics, alert, auth, audit;
  - backup/restore;
  - benchmark.
- Backfill September–November:
  - FIRMS Oktober 509.011 event;
  - FIRMS November 71.898 event;
  - Open-Meteo Oktober 56.544 record;
  - Open-Meteo air quality November 27.094 baris;
  - MCD64A1 Oktober/November 0 granule;
  - rebuild Silver/Gold.
- Gold:
  - `cell_daily` 317.160 baris / 90 tanggal;
  - `province_daily` 3.420;
  - `burn_scar_monthly` 68;
  - `risk_prediction_daily` 4.716.
- Iceberg v2, katalog, lineage, parity, dan sync Postgres.

### Model dan serving

- Model same-day: 1.192 prediksi.
- Model D–D+2 `cell-risk-3d`: 3.524 prediksi.
- Model D–D+2 test PR-AUC 0,8154; status `candidate`.
- MLflow run 30 November:
  `1d4de84b91b34012ad411b212ad11d5b`.
- API lokal membaca Postgres, bukan Parquet fallback.
- Dashboard HTML menampilkan same-day dan D–D+2.
- Metabase **Karhutla Overview** dengan 4 card dari Postgres.

### Observability dan keamanan

- Prometheus, Grafana, 3 alert, Alertmanager.
- Telegram aktif; 1 notifikasi uji, 0 gagal.
- Loki 3.7.11 + Alloy v1.22.0:
  - retensi 7 hari;
  - redaksi token/Authorization/password.
- Auth admin/viewer/operator; `/ops/status`; audit log.
- Backup Postgres, Iceberg, dan objek Garage.

### Dokumen

- `docs/final-report.md`
- `docs/slides-karhutla.pptx`
- `docs/demo.md`
- `evidence/F-03-backfill.md`
- `evidence/F-08-dq.md`
- Runbook deploy, alert, recovery, security, logs.

## 4. Yang sudah dikerjakan Aulia

Berdasarkan `docs/roadmap-silver.md`:

- `chore/silver-foundation` — merged.
- `feat/silver-openmeteo` — merged.
- `docs/contracts-silver` — commit `626909e` sudah masuk `dev` lewat PR #16.

Catatan penting: roadmap Silver masih menulis `docs/contracts-silver` sebagai
“lokal selesai, belum PR”. Status itu sudah stale dan harus diperbarui.

## 5. Pekerjaan Aulia berikutnya

### P0 — Review data dan kontrak

1. Review PR #27, #28, dan #29 dari sisi data/kontrak.
2. Review PR #26 bila sempat.
3. Cek apakah perubahan berikut masih sesuai:
   - `docs/data-contracts/open_meteo_weather.yml`
   - `docs/data-contracts/open_meteo_air_quality.yml`
   - `docs/data-contracts/firms_hotspot.yml`
   - `docs/data-contracts/hotspot_scar_label.yml`
4. Beri komentar di PR. Jangan merge.
5. Perbarui `docs/roadmap-silver.md`:
   - tandai `docs/contracts-silver` sudah merged;
   - hapus status “belum PR” yang tidak berlaku.

### P1 — Open-Meteo November

Weather November sebelumnya gagal HTTP 400; air quality November sudah masuk.

Langkah:

1. Cek ketersediaan tanggal archive Open-Meteo.
2. Retry backfill weather November dengan rentang yang valid.
3. Jalankan normalisasi Open-Meteo.
4. Rebuild Silver/Gold.
5. Pastikan `weather_complete=true` untuk tanggal yang diperbaiki.
6. Cek DQ dan quarantine.
7. Update `evidence/F-03-backfill.md` dan `evidence/F-08-dq.md`.

Perintah awal:

```powershell
python -m flows.openmeteo_backfill --month 2026-11
python -m batch.silver.openmeteo normalize
dbt build --project-dir dbt --profiles-dir dbt
```

### P1 — Full unit suite

`test_b20_primary_is_nearest_valid_candidate` memakai loop pada 112.940 grup
dan butuh sekitar 168 detik.

Langkah:

1. Ukur baseline:

   ```powershell
   .\.venv\Scripts\python.exe -m pytest `
     tests/unit/test_batch2b_event_evidence.py `
     --durations=20 -q
   ```

2. Vectorize b20:
   - ganti loop per `event_id`;
   - gunakan `groupby("event_id").sum()` dan `transform("min")`;
   - pertahankan assertion jumlah primary dan gap minimum.
3. Optimalkan b21/b22 bila masih lambat.
4. Tambah marker `slow`/`data` di `pyproject.toml`.
5. Tambah task:
   - `task test-unit` — `-m "not integration and not slow"`;
   - `task test-full` — `-m "not integration"`.
6. Perbarui CI agar default memakai fast suite dan full suite berjalan terpisah.
7. Jalankan full suite sampai selesai; catat durasi.
8. Update F-18 di `evidence/README.md`.

Target:

- b20 < 5 detik;
- `task test-unit` < 5 menit;
- `task test-full` < 15 menit.

### P2 — MCD64A1 dan retrain

Status terakhir: MCD64A1 Oktober/November 0 granule.

Langkah:

1. Cek ulang CMR.
2. Jika tersedia:
   - ingest MCD64A1;
   - rebuild label event;
   - rebuild Gold;
   - koordinasi retrain dengan Yuda.
3. Jangan retrain selama label scar masih `incomplete`.
4. Setelah retrain, buat prediksi tanggal terbaru, publish, sync, dan cek dashboard.

### P2 — Prediksi dan dashboard terbaru

Prediksi saat ini masih untuk 30 September 2026.

Langkah:

1. Setelah data/retrain siap, jalankan inference tanggal terbaru.
2. Publish Iceberg dan sync Postgres.
3. Uji:

   ```powershell
   curl.exe "http://127.0.0.1:8010/predictions/daily?horizon_days=2"
   ```

4. Cek dashboard HTML dan Metabase.
5. Update angka di laporan/evidence.

### P3 — Hardening

- Pastikan dashboard Metabase memakai tabel Postgres yang benar.
- Dokumentasikan query/card Metabase.
- Cek quarantine setelah backfill baru.
- Update benchmark bila perlu.
- Jangan deploy VM produksi sebelum PR data/serving di-merge.

## 6. Akses lokal

| Layanan | URL |
|---|---|
| API | `http://127.0.0.1:8010` |
| Dashboard | `http://127.0.0.1:8010/dashboard` |
| Grafana | lewat SSO `https://grafana.127.0.0.1.nip.io:18443` |
| Loki | `http://127.0.0.1:3100` |
| Alloy | `http://127.0.0.1:12345` |
| MLflow | `http://127.0.0.1:15000` |
| Metabase | `http://127.0.0.1:13000/dashboard/2` |
| Prometheus | `http://127.0.0.1:9090` |
| Alertmanager | `http://127.0.0.1:9093` |

Metabase memakai admin demo lokal. Ganti password sebelum dibagikan.

## 7. Perintah verifikasi

```powershell
.\.venv\Scripts\python.exe -m pytest `
  tests/unit/test_serving_auth.py `
  tests/unit/test_serving_api.py `
  tests/unit/test_serving_sync.py `
  tests/unit/test_ml_train_cell_risk.py -q

$env:DATABASE_DSN="dbname=karhutla user=karhutla password=karhutla host=127.0.0.1 port=15432"
.\.venv\Scripts\python.exe -m pytest tests/integration/test_serving_postgres.py -q

.\.venv\Scripts\python.exe -m ruff check .
docker compose --env-file .env `
  -f compose/base.yml -f compose/vps-stream.yml -f compose/vps-batch.yml `
  -f compose/vps-core.yml -f compose/vps-portal.yml `
  -f compose/observability.yml -f compose/local.override.yml `
  --profile full --profile sso config --quiet
```

## 8. Aturan penting

- Jangan merge PR sendiri.
- Jangan retrain sebelum label scar lengkap.
- Jangan commit `.env`, token, `alertmanager.yml`, data mentah, atau backup.
- Setiap perubahan requirement memperbarui `evidence/README.md`.
- Satu PR untuk satu tujuan.
- CI harus hijau sebelum minta review.
- Review silang: Yuda dan Aulia.

## 9. Checklist handoff

- [ ] PR #26–#29 direview dari sisi data/kontrak.
- [ ] `docs/roadmap-silver.md` diperbarui.
- [ ] Weather November selesai atau blocker terdokumentasi.
- [ ] Full unit suite dioptimalkan dan dijalankan penuh.
- [ ] MCD64A1 Oktober–November dicek ulang.
- [ ] Prediksi tanggal terbaru dibuat setelah data siap.
- [ ] Evidence F-03/F-08/F-18 diperbarui.
- [ ] Tidak ada merge otomatis.
- [ ] Tidak ada secret di commit.
