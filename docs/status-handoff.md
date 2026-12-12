# Status Handoff — Audit Karhutla

Per 2026-12-12 · branch `fix/md-completion` (sudah di-push).
PR: `https://github.com/prayudahlah/karhutla-data-platform/pull/new/fix/md-completion`

## Status

| Item | Status | Catatan |
|---|---|---|
| P0-1 Auth | selesai | default `true`, loopback, audit identitas; 401/403/200 terverifikasi |
| P0-2 Kredensial | selesai kecuali riwayat | `users.yml` keluar dari Git, wajib-env, gitleaks; token & sandi dirotasi |
| P0-3 Backup/restore | selesai lokal | drill 189.344 / 2.318 / 34 / 3.401, parity 4/4, RTO 12,39 dtk, RPO 10,46 dtk |
| P0-4 Prediksi | sebagian | 3.104 baris D-D+2 (2026-12-11) + 297 same-day (2026-11-30) |
| P0-5 Dokumen | selesai | `evidence/numbers.json` kanonik + cek CI |
| P1-1 backfill | selesai | `flows/backfill.py`, `task backfill` diperbaiki |
| P1-2 stub | selesai | 12 modul 0 byte dihapus, flow diisi |
| P1-3 jadwal | sebagian | Gold daily, maintenance, backup, worker aktif; maintenance belum diuji |
| P1-4 November | sebagian | cuaca/FIRMS Nov lengkap; scar Okt–Nov belum |
| P1-5 s.d. P1-12 | selesai | DQ, secret, port, CORS, Alloy proxy, healthcheck, paginasi, ADR-009 |
| P2-1 s.d. P2-5 | selesai | run_id, benchmark SLA, angka, evidence, penamaan |
| P3 | sebagian | expire/retensi terpasang, deploy bersih valid; runtime host belum |
| Deploy host | belum | kode belum di-push; batch/core belum menerima perubahan |

## Selesai (bukti)

- Data lokal: Bronze+Silver 340 MB dari `batch`; backfill Nov (Open-Meteo 76 objek/54.720 record, FIRMS 73.298 event); `dbt build` 202 PASS.
- Gold lokal: 189.344 `cell_daily`, 2.318 `province_daily`, 34 scar, 3.401 prediksi; publish Iceberg + sync Postgres.
- API: `127.0.0.1:8000` (auth) dan `:8010` (UI tanpa auth); `/health.predictions.stale = false`.
- Jadwal Windows: Backup 04.30 (diuji), Gold Daily 03.00 (COMPLETED), Maintenance Minggu 05.00, Worker tiap 15 menit + Startup.
- Prefect: server `:14200`, 6 deployment, `prefect-services` untuk scheduler.
- Verifikasi: 578 unit test lulus (3 skip), ruff bersih, cek angka 9/9, Compose valid, clean clone valid.

## Belum (butuh data/host/keputusan)

1. **Riwayat Git** — hash demo masih di history; butuh `git filter-repo` + force-push.
2. **Angka 317.160 / 3.420 / 68 / 4.716** — snapshot tidak ada di mesin ini; drill harus di host audit.
3. **Prediksi 2026-12-12** — Gold terakhir 12-11; konteks cuaca Desember belum tersedia (Open-Meteo HTTP 400).
4. **Scar Oktober–November** — MCD64A1 belum dirilis.
5. **Uji maintenance mingguan** — task terpasang, belum dijalankan end-to-end.
6. **Deploy ke batch/core** — push branch, pull di host, deploy flow, pasang jadwal.
7. **Operasional host** — restart Alertmanager dengan token baru, cek Authelia/audit, isi bind IP privat.

## Commit

`b41bc1a` · `99eeb3e` · `3e394d0` · `11edeb1` · `4be1e34`
