# ADR-005: Recovery dan Failure Mode

## Status

Accepted — 19 Desember 2026 (diperbarui dari draft TBD setelah Paket A–E).

## Context

State proyek tersebar di beberapa sistem: object data Garage, mart Postgres,
Iceberg canonical + katalog, MLflow registry/artifacts, state Prefect, topik/
offset Redpanda, state host (spool/watermark/heartbeat), serta konfigurasi/
secret. Kegagalan dapat berupa container restart, job gagal, consumer backlog,
data terlambat/rusak, alert, atau kehilangan host/data. Lingkungan demo adalah
single-host Docker Desktop; VM produksi terpisah belum diuji.

## Decision

- **State yang dipertahankan (prioritas):**
  1. **Wajib durable:** Garage (`bronze/`, `silver/`, `gold/`), Postgres
     `gold_*`, Iceberg canonical + katalog, MLflow `mlflow.db` + artifacts;
     backup lewat `scripts/backup.py` (retensi 7 harian + 4 mingguan).
  2. **Dapat dibangun ulang:** state Prefect (daftarkan ulang deployment via
     `prefect.yaml`), topik/offset Redpanda (`redpanda-init` + replay spool/
     Bronze), watermark/heartbeat, tabel Silver/Gold dari Bronze.
  3. **Konfigurasi/secret:** `.env`, `infra/authelia/users.yml`,
     `infra/garage/garage.toml`, rendered config — tidak di-commit; disimpan di
     secret store/backup terpisah dan diprovisikan saat deploy.
- **RPO target ≤ 24 jam** (task Windows **Karhutla Backup** harian 04.30;
  `backup.age_seconds` di laporan restore sebagai proxy RPO).
- **RTO target ≤ 15 menit** untuk restore lokal; drill 19 Des 2026: restore
  Postgres + Iceberg **RTO 33,64 detik** (`ok=true`, parity `check_exit=0`),
  restore Garage ±85 detik (2.704 objek), restore/validasi MLflow 40 file,
  failure→recovery API **12,73 detik**.
- **Failure yang dapat ditoleransi:**
  - consumer/broker restart → at-least-once replay, dedup di Silver;
  - job batch gagal → retry Prefect/status gagal + alert, data lama tetap
    dipakai serving;
  - event late/out-of-order → policy watermark 6 jam, event late di-drop dan
    dicatat metrik, out-of-order dalam batas diproses;
  - payload rusak → DLQ + replay setelah diperbaiki;
  - container stateless/presentasi restart → healthcheck + service kembali;
    data stateful tetap di volume persisten.
- **Failure yang tidak dapat ditoleransi tanpa pemulihan:**
  - kehilangan Bronze/Objects atau katalog Iceberg/Postgres/MLflow tanpa
    backup; kehilangan secret tanpa secret store; kehilangan katalog tanpa
    backup causes snapshot Iceberg tidak terbaca.
- **Prosedur & bukti:** `docs/runbooks/recovery.md`; backup manifest + checksum;
  restore Postgres ke DB uji `karhutla_restore`, Iceberg ke `_iceberg_restore`;
  restore Garage ke bucket terisolasi + checksum sampel; restore MLflow ke
  target isolasi (`scripts/restore_mlflow.py`); cleanup setelah drill.
- **Alert & deteksi:** Alert A job Prefect gagal, B lag/polling freshness >30
  menit, C resource RAM/disk >93%; alert diuji end-to-end trigger→Alertmanager→
  Telegram→resolved; healthcheck seluruh service + `scripts/verify_deploy.py`.

## Alternatives

- **Backup full volume Docker tiap saat**: berat dan tidak portabel; dipilih
  backup logis per komponen (pg_dump, Iceberg catalog/warehouse, objek Garage,
  SQLite+artifacts MLflow).
- **Hanya mengandalkan rebuild dari sumber eksternal**: tidak cukup untuk
  audit/serving saat API sumber/limit tidak tersedia, dan tidak memulihkan ML
  registry; backup durable tetap diperlukan.
- **Exactly-once recovery broker**: tidak dipilih; at-least-once + dedup
  Silver + replay lebih sederhana dan teruji.
- **Cluster HA multi-node**: di luar cakupan hardware/lokal; residual dicatat.

## Consequences

- Backup berada di disk lokal yang sama (belum off-site); perlu disalin ke
  penyimpanan eksternal saat serah terima/produksi.
- Drill restore harus rutin dan artefaknya disimpan di `evidence/artifacts/`;
  data mentah backup tetap gitignored (`backups/`).
- Beberapa komponen tidak di-backup penuh (Prefect/Redpanda): prosedur rebuild/
  replay wajib dipahami operator.
- VM produksi terpisah belum diuji; bukti clean-clone/restore berlaku untuk
  Docker Desktop lokal.

## Bukti

- `docs/runbooks/recovery.md`, `evidence/F-17-recovery.md`,
  `evidence/artifacts/f17-*` (backup manifest 20261219T022547Z, restore
  Postgres/Iceberg, Garage restore, MLflow restore, failure/recovery timeline).
- `evidence/artifacts/f01-restart-persistence-20261219.json` (restart 7
  container stateful, data identik), `evidence/F-15-alerts.md` (timeline alert
  A/B/C end-to-end).
