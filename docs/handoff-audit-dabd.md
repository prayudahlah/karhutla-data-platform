# Handoff Audit DABD — Karhutla Data Platform

**Tanggal audit:** 2026-12-12 · **Commit:** `c1c409a` (2026-11-30) · **Branch:** `feat/ui-polish` · **Working tree:** bersih
**Sifat audit:** statis, read-only. Test, pipeline, dan layanan **tidak dijalankan**. Tidak ada file yang diubah saat audit.

Dokumen ini ringkasan untuk melanjutkan pekerjaan. Laporan audit lengkap ada di riwayat chat; detail bukti per butir ada di `evidence/`.

---

## 1. Ringkasan satu paragraf

Platform sudah matang di lapisan data: Bronze/Silver/Gold berlapis, Iceberg dengan parity check, katalog + lineage, DQ, auth dependency, audit log, observability, backup/restore, dan ML temporal dengan PR-AUC terdokumentasi. Masalahnya ada di **ujung rantai dan di konfigurasi default**: inferensi berhenti 30 September 2026, cuaca November kosong, scar Oktober–November tidak ada, backup/restore masih snapshot lama, auth mati secara default dan tidak di-wire di Compose VPS, serta beberapa dokumen memuat angka yang tidak cocok dengan data. Pekerjaan lanjutan harus menutup 5 P0 dulu sebelum klaim "selesai" boleh dipertahankan.

---

## 2. Kondisi data saat ini (bukti artefak)

| Artefak | Nilai | Catatan |
|---|---|---|
| `gold.cell_daily` | 317.160 baris, 2026-09-01..11-29 | tanpa duplikat `(cell_id,date)`, tanpa null di kolom kunci |
| `gold.province_daily` | 3.420 baris | tanpa duplikat |
| `gold.burn_scar_monthly` | 68 baris | **maksimum 2026-09**; Okt–Nov kosong |
| `gold.risk_prediction_daily` | 4.716 baris | **hanya 2026-09-30** (h0 1.192 + h2 3.524) |
| Silver FIRMS hotspot / label | 1.064.494 / 1.064.494 | dokumen menulis 1.067.504 — salah |
| Silver burn scar | 59.466 | — |
| Silver cuaca / AQ | 82.992 (Mei–Okt) / 106.032 (Mei–Nov) | **November tanpa cuaca** |
| dbt | 202 hasil, 166 pass + 36 success, **0 failure** | `dbt/target/run_results.json` |
| Iceberg | parity 4/4, 13 snapshot, publish 2026-11-29T11:57Z | `data/gold/_iceberg/publish_state.json` |
| Backup/restore | 88.890 / 1.140 / 68 / 1.192, `max_date 2026-09-30` | **stale** vs data sekarang |
| Test | 483 fungsi / 47 file; 4 integration | klaim "500+" salah; belum dijalankan |

Positivitas label: Sep 6.493/105.720 · Okt 471/109.244 · Nov 0/95.148. November 0% adalah efek latensi label, bukan bug — tetapi kebijakan allowed-lateness belum didokumentasikan.

---

## 3. P0 — kerjakan lebih dulu

### P0-1 Auth mati secara default
- `src/serving/settings.py:39` → `AUTH_REQUIRED` default `"false"`.
- `compose/vps-core.yml` blok `api` (baris 78–87) hanya mengisi URL + `DATABASE_DSN`; `AUTH_REQUIRED` dan `AUDIT_LOG_PATH` tidak di-inject.
- `compose/vps-core.yml:89` → `8000:8000` terbuka ke host, sehingga Caddy/Authelia bisa dilewati.
- Bukti dampak: `data/audit/access.jsonl` mencatat `GET /predictions/daily` 200 dengan `"user": ""`, `"groups": ""`.

**Perbaikan:** set `AUTH_REQUIRED=true` di Compose, bind `127.0.0.1:8000:8000` atau hapus publish, pastikan audit memuat identitas.
**Selesai bila:** tanpa header → 401; viewer → 403; admin/operator → 200; entri audit berisi user/groups; test auth lulus di stack nyata.

### P0-2 Kredensial notifikasi plaintext
- `infra/alertmanager/alertmanager.yml` ada di disk (340 byte, gitignored `.gitignore:54`) dan memuat token bot + chat ID Telegram.
- `infra/authelia/users.yml` **tracked** dan memuat hash password akun demo.

**Perbaikan:** rotasi token, pindahkan ke env/secret file (pakai `alertmanager.yml.tpl`), ganti `users.yml` menjadi template + secret, scan riwayat git.
**Jangan** menyalin nilai token/hash ke dokumen, commit, atau chat.

### P0-3 Backup/restore stale
- `backups/restore-report.json`: 88.890 baris, `max_date 2026-09-30`; data aktif 317.160 s.d. 2026-11-29.
- Runbook recovery menuntut angka baru; bukti lama tidak memenuhi.

**Perbaikan:** backup baru dari snapshot aktif → restore ke DB/skema uji → parity 4/4 → catat commit + `published_at` + durasi.
**Selesai bila:** laporan restore menyebut angka 317.160/3.420/68/4.716 dan RPO/RTO terukur.

### P0-4 Inferensi berhenti 30 September
- Tidak ada flow `ml_inference`; `flows/` hanya Open-Meteo, MCD64A1, dan training manual.
- `prefect.yaml` hanya 3 deployment (Open-Meteo harian, MCD64A1 bulanan, training manual).

**Perbaikan:** buat flow inferensi + deployment harian, tulis ke `risk_prediction_daily`, publish + sync.
**Selesai bila:** prediksi untuk tanggal berjalan tersedia; `/health` menandai `stale` dengan benar.

### P0-5 Dokumen vs data
| Lokasi | Klaim | Aktual |
|---|---|---|
| `docs/architecture.md:121`, `README.md:185`, `evidence/README.md:14` | `/predictions/daily` 503 | endpoint sudah ada |
| `evidence/README.md:12`, `evidence/F-08-dq.md:55` | FIRMS 1.067.504 | 1.064.494 |
| `evidence/README.md:22` | 500+ unit test | 483 fungsi |
| `docs/final-report.md` | scar Sep 36.916 px / 7.922 km² | 36.924 px / 7.923,89 km² |
| `docs/architecture.md` | ML belum ada | ML + prediksi sudah ada |
| `stream/README.md` | object storage/metrics belum ada | sudah diimplementasikan |

**Perbaikan:** satu pass sinkronisasi; angka diambil dari artefak; tambahkan pengecekan angka kunci di CI.

---

## 4. P1 — risiko tinggi

1. **`task backfill` rusak** — `Taskfile.yml:437` memanggil `python -m src.batch.flows`, padahal `src/batch/flows.py` 0 byte. Backfill nyata: `flows/firms_backfill.py`, `flows/openmeteo_backfill.py`.
2. **Modul stub duplikat 0 byte** — `src/batch/{flows,quality,transforms}.py`, `src/common/{logging,metrics}.py`, `src/stream/{consumer,dlq,event_id,watermark}.py`, `src/ingest/firms/{producer,replay,schema}.py`. Implementasi asli ada di `stream/src/` dan `flows/`. Hapus atau beri `NotImplementedError` + komentar.
3. **Tidak ada jadwal** Gold publish, `sync_marts`, backup, expire — semua manual.
4. **November tidak lengkap** — cuaca 0 hari, scar maks Sep, fitur turunan tidak valid untuk Nov.
5. **DQ FIRMS tidak persisten** — hanya 4 laporan Open-Meteo; quarantine kosong; jalur reject belum terbukti.
6. **Secret fallback** — `compose/vps-portal.yml:43` (`AUTHELIA_SESSION_SECRET:-ganti-secret-ini-di-env`) dan `compose/vps-core.yml:48` (`POSTGRES_PASSWORD:-karhutla`). Ganti dengan wajib-env.
7. **Port terbuka** — 4200, 5432, 8000, 3000 (`vps-core.yml`); 3900–3903, 3909 (`vps-batch.yml`); 80/443 (`vps-portal.yml`).
8. **CORS `*`** — `src/serving/main.py:67`.
9. **Alloy memegang Docker socket** (read-only, tetap root-equivalent).
10. **Healthcheck tidak merata** — API, Caddy, Authelia, Grafana, Metabase belum; API tanpa `depends_on` Postgres.
11. **Paginasi minim** — hanya `limit`, `predictions` sampai 5000; tambah offset/cursor.
12. **Tanpa migrasi DB** — `sync_marts` create/replace; tidak ada versioning skema.

---

## 5. P2/P3 — cepat dan murah

- `data/gold/_catalog/catalog.json` → `run_id: null`; isi saat publish.
- Benchmark bukan SLA: 5 sampel; `/health` p95 5,6 detik; `batch_check` 1 run. Perjelas di laporan.
- Satukan sumber angka: README, `docs/serving.md`, `docs/architecture.md`, `evidence/README.md` saling duplikat.
- `evidence/README.md` mencampur "selesai" dengan "belum tersedia" — pisahkan kolom status dan catatan.
- Konsistenkan penamaan `batch.gold.publish` vs `serving.sync_marts`.

---

## 6. Urutan eksekusi yang disarankan

**Hari 1–2**
- [ ] Rotasi token Telegram; secret via env; scan git history.
- [ ] `AUTH_REQUIRED=true` + bind port 8000 ke localhost.
- [ ] Sinkronkan 4 dokumen dengan angka aktual.

**Minggu 1**
- [ ] Backup + restore drill snapshot 2026-11-29; simpan laporan baru.
- [ ] Flow + deployment inferensi harian.
- [ ] Jadwal Gold publish + `sync_marts`; artefak DQ FIRMS.
- [ ] Isi ulang cuaca November (Open-Meteo backfill).

**Minggu 2–4**
- [ ] Hapus modul stub; perbaiki `task backfill`.
- [ ] Migrasi DB berversi (Alembic) atau dokumentasikan create/replace.
- [ ] Healthcheck + `depends_on`; uji delivery alert; uji replay DLQ.
- [ ] Paginasi cursor; batasi limit prediksi.

**Setelah stabil**
- [ ] Expire snapshot + retensi; benchmark dengan ambang SLA.
- [ ] Deploy bersih dari clone; dokumentasi satu sumber angka.

---

## 7. Jebakan yang harus diketahui

- **Jangan percaya struktur `src/`.** `src/stream/*`, `src/ingest/firms/*`, `src/batch/{quality,transforms}.py`, `src/common/{logging,metrics}.py` kosong. Kode nyata: `stream/src/`, `flows/`, `src/batch/gold/`, `src/batch/silver/`, `src/serving/`.
- **Checklist A-01–A-19 tidak ada di repo.** Hanya F-01–F-20 yang punya judul (`evidence/README.md`). Jangan mengarang skor A; minta teks checklist ke pemilik tugas.
- **Dokumen usang** adalah sumber misinformasi utama — cek artefak, bukan narasi.
- **Jangan jalankan** `dbt build`, `sync_marts`, `gold-publish`, atau restore ke DB produksi tanpa izin; semuanya menulis.
- **Prediksi API** mengembalikan 200 dengan baris kosong bila tabel kosong; 503 hanya saat gagal baca.
- **Test belum pernah dijalankan saat audit** — jangan klaim PASS dari dokumen.

---

## 8. Perintah kerja

```bash
# orientasi (read-only)
task --list
git log --oneline -5

# test (menulis cache; jalankan di branch kerja)
pytest -q tests/unit
pytest -m integration tests/integration/test_serving_postgres.py   # butuh DATABASE_DSN

# pipeline (menulis data — hati-hati)
dbt build
python -m serving.sync_marts
python -m flows.openmeteo_backfill --month 2026-11
python -m flows.firms_backfill --month 2026-11
python -m ml.predict ...
python scripts/backup.py
```

---

## 9. Definisi selesai handoff ini

1. Tidak ada kredensial plaintext di disk/commit.
2. Request tanpa identitas ke API → 401; audit memuat user/groups.
3. Restore dari backup terbaru menghasilkan 317.160/3.420/68/4.716 dan parity 4/4.
4. Prediksi tersedia untuk tanggal berjalan dan ditandai stale bila tertinggal.
5. Dokumen dan artefak sepakat pada angka yang sama.
6. `task backfill` berfungsi; tidak ada modul stub yang menyesatkan.
7. Test dijalankan dan hasilnya dicatat (bukan diklaim).
