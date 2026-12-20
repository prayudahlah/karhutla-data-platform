# Risk Register — Keamanan & Operasional

Diperbarui: 2026-12-19 (Paket C). Status: `terbuka`, `dimigasi`, atau
`diterima dengan catatan`.

| ID | Risiko | Dampak | Kemungkinan | Mitigasi | Owner | Status |
|---|---|---|---|---|---|---|
| R-01 | `AUTH_REQUIRED=false` opsional lewat `.env` membuka API tanpa header SSO di loopback | Akses data read-only oleh proses lokal | Rendah (lokal saja) | Default kode/VPS/lokal `AUTH_REQUIRED=true`; bypass hanya jika disadari set `false` di `.env`; semua port host loopback; dilarang dipakai di VPS | Admin | Dimigasi |
| R-02 | Riwayat Git lama pernah memuat hash password demo | Pemakaian ulang kredensial demo lama | Rendah setelah rotasi | Hash sudah dirotasi; `infra/authelia/users.yml` kini gitignored/tidak ter-track; prosedur `git filter-repo` + force-push hanya setelah persetujuan pemilik; CI memakai gitleaks | Pemilik repo | Diterima dengan catatan |
| R-03 | Secret di `.env` atau file render (Authelia/Alertmanager) bocor ke repo/artifact | Akses tidak sah ke layanan | Rendah | `.env`, `users.yml`, `alertmanager.yml`, `data/`, log gitignored; Compose mewajibkan `${VAR:?}`; CI gitleaks; audit lokal fallback scan bersih; jangan cetak secret ke log/evidence | Admin | Dimigasi |
| R-04 | Redpanda lokal tanpa TLS/auth pada jaringan internal Docker | Penyadapan/penulisan event di jaringan host | Rendah (single host) | Hanya bind loopback untuk klien host; jaringan internal Compose; untuk VPS gunakan jaringan privat/TLS di backlog | Operator | Diterima dengan catatan |
| R-05 | `docker-socket-proxy` masih membaca socket Docker (read-only) | Eskalasi bila container proxy diambil alih | Rendah | Hanya GET endpoint terbatas; `POST=0`; socket `:ro`; port proxy tidak dipublikasikan; Alloy tanpa izin tulis | Operator | Dimigasi |
| R-06 | Aplikasi berjalan single-node di laptop/Docker Desktop | Downtime bila laptop mati; RAM/disk baseline tinggi | Sedang | Backup harian + restore drill; resource limit + alert resource >93%; dokumentasi RPO/RTO; VM produksi di backlog | Kelompok 8 | Diterima dengan catatan |
| R-07 | Kredensial/DSN tidak sengaja tercetak di log aplikasi | Kebocoran secret | Rendah | Alloy redaksi token/Authorization/password/DSN; `request_log` redaksi error DSN; audit log hanya metadata akses | Operator | Dimigasi |
| R-08 | Port internal terbuka ke LAN/host publik saat demo | Akses langsung ke DB/broker/UI tanpa SSO | Rendah | Semua port internal & Caddy lokal bind `127.0.0.1`; Caddy VPS jadi edge; checklist port di config audit | Operator | Dimigasi |
| R-09 | Role operator belum memiliki job yang mengubah data | Kebutuhan operasi mutasi belum terpenuhi | Rendah (API read-only by design) | Scope operator didokumentasikan read-only `/ops/status`; semua aksi yang mengubah data dilakukan lewat flow/CLI admin dengan audit; backlog jika perlu API mutasi | Kelompok 8 | Diterima dengan catatan |
| R-10 | Image memakai tag `latest` untuk beberapa komponen pihak ketiga (Grafana/Console/Garage WebUI/Authelia) | Regresi saat pull ulang | Sedang | Pin versi pada deployment terkontrol di backlog; healthcheck dan backup sebelum update; dokumentasikan versi image di inventory | Operator | Terbuka |
| R-11 | Prefect worker lokal bergantung pada Task Scheduler Windows, bukan Compose | Job terjadwal berhenti bila task mati | Sedang | Task worker tiap 15 menit + Startup; healthcheck Prometheus `prefect_job_status`; alert job gagal; log worker via Alloy | Operator | Dimigasi |
| R-12 | Riwayat/tag image dan dependency pihak ketiga belum di-SBOM otomatis | Kerentanan supply chain tidak terpantau cepat | Sedang | CI lint/test + gitleaks; update rutin; backlog SBOM/scan image | Kelompok 8 | Terbuka |
| R-13 | Data MCD64A1 Oktober–November belum tersedia (F-06) | Label scar tidak lengkap; retrain tertunda | Tinggi (eksternal) | Retrain ditahan; cek ulang CMR berkala; dokumentasi blocker di audit/evidence | Batch | Diterima dengan catatan |
| R-14 | VM produksi terpisah belum diuji | Perbedaan perilaku di luar laptop belum terbukti | Sedang | Clean-clone deploy + restart persistence terbukti di lokal Docker Desktop; runbook VPS disiapkan; lanjutkan uji VM saat host tersedia | Kelompok 8 | Terbuka |

## Review

- Risk register ditinjau setiap penutupan paket (P0, A, B, C, dst.).
- Risiko baru harus mencatat mitigasi minimal dan bukti pengujian bila
  statusnya `dimigasi`.
- Terkait: `docs/threat-checklist.md`, `docs/security.md`,
  `docs/access-matrix.md`, `evidence/F-16-security.md`.
