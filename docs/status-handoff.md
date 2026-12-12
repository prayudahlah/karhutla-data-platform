# Status Handoff — Audit Karhutla

Per 2026-12-12 · branch `fix/md-completion` (sudah di-push).
PR: `https://github.com/prayudahlah/karhutla-data-platform/pull/new/fix/md-completion`

## Status

| Item | Status | Catatan |
|---|---|---|
| P0-1 Auth | selesai | default `true`, loopback, audit identitas; 401/403/200 terverifikasi |
| P0-2 Kredensial | selesai kecuali riwayat | `users.yml` keluar dari Git, wajib-env, gitleaks; token & sandi dirotasi |
| P0-3 Backup/restore | selesai lokal | drill 225.648 / 2.736 / 34 / 6.716; parity 4/4; RTO 8,56 dtk; RPO 3,70 dtk. **317.160 tidak tersedia** di host yang bisa diakses |
| P0-4 Prediksi | selesai lokal | 2026-12-12: 181 same-day + 3.134 D-D+2; total 6.716 baris |
| P0-5 Dokumen | selesai | `evidence/numbers.json` kanonik + cek CI |
| P1-1 backfill | selesai | `flows/backfill.py`, `task backfill` diperbaiki |
| P1-2 stub | selesai | 12 modul 0 byte dihapus, flow diisi |
| P1-3 jadwal | selesai | Gold daily, maintenance (diuji), backup, worker aktif |
| P1-4 November | sebagian | cuaca/FIRMS Nov lengkap; scar Okt–Nov belum |
| P1-5 s.d. P1-12 | selesai | DQ, secret, port, CORS, Alloy proxy, healthcheck, paginasi, ADR-009 |
| P2-1 s.d. P2-5 | selesai | run_id, benchmark SLA, angka, evidence, penamaan |
| P3 | sebagian | expire/retensi diuji; deploy bersih valid; runtime host belum |
| Deploy host | tidak mungkin | teman tidak punya host/SSH/SMB; semua di laptopnya via Docker |

## Selesai (bukti)

- Data lokal: Bronze+Silver disalin dari `batch`; backfill Nov + FIRMS Desember + forecast cuaca 12-12..12-14; `dbt build` 202 PASS.
- Gold lokal: 225.648 `cell_daily`, 2.736 `province_daily`, 34 scar, 6.716 prediksi; publish Iceberg + sync Postgres.
- Prediksi 2026-12-12: 181 same-day (target 12-12) + 3.134 D-D+2 (target 12-14); `/health.predictions.stale = false`.
- API: `127.0.0.1:8000` (auth) dan `:8010` (UI tanpa auth).
- Jadwal Windows: Backup 04.30 (diuji), Gold Daily 03.00 (COMPLETED), Maintenance Minggu 05.00 (COMPLETED), Worker tiap 15 menit + Startup.
- Prefect: server `:14200`, 6 deployment, `prefect-services` untuk scheduler.
- Verifikasi: 540 unit test (588 item lulus, 3 skip), ruff bersih, cek angka 9/9, Compose valid, clean clone valid.

## Belum (butuh data/host/keputusan)

1. **Riwayat Git** — hash demo masih di history; force-push hanya di branch kerja kami (`fix/md-completion`), bukan `feat/ui-react`/dev/main.
2. **Angka 317.160 / 3.420 / 68 / 4.716** — tidak ada di host yang bisa diakses; data teman 95.360 dan lokal 225.648. Pakai baseline yang tersedia, jangan klaim 317k.
3. **Scar Oktober–November** — MCD64A1 belum dirilis.
4. **Deploy ke host** — tidak ada host bersama/SSH/SMB; teman menjalankan perintah di laptopnya dan mengirim log.
5. **Operasional host** — restart Alertmanager dilakukan teman di Docker lokalnya; tidak bisa kami akses.

## Commit

`b41bc1a` · `99eeb3e` · `3e394d0` · `11edeb1` · `4be1e34` · `3324e8c` · `64fd4af`
