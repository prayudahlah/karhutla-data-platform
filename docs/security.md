# Security

## Role

| Role | Akses |
|---|---|
| viewer | portal, dashboard, endpoint read-only |
| operator | `/ops/status` dan job operasional read-only; bukan pengelolaan admin |
| admin | `/admin`, Prefect, Grafana, pengelolaan layanan |

## Checklist

- [x] Secret di luar Git: `.env` dan file hasil render (`.gitignore`), termasuk `infra/authelia/users.yml`
- [x] Authelia: `users.yml.tpl` + hash dari `.env`; hash asli tidak lagi di-commit
- [x] Compose mewajibkan `POSTGRES_PASSWORD` dan `AUTHELIA_SESSION_SECRET` (`${VAR:?}`), tanpa fallback
- [x] Scan secret working tree di CI (`gitleaks`), job `secrets`
- [x] TLS: Caddy memakai sertifikat internal untuk domain `*.127.0.0.1.nip.io`
- [x] Network isolation: Authelia/Caddy di depan API; API di `127.0.0.1:8000` (loopback) dan tidak lagi terbuka ke host publik
- [x] Port internal (Prefect, Postgres, Metabase, Garage, web UI) bind ke loopback; hanya 80/443 yang publik
- [x] CORS memakai allowlist `CORS_ORIGINS`; default kosong (same-origin tidak butuh CORS)
- [x] Audit log: `data/audit/access.jsonl` untuk `/admin` dan `/predictions`, memuat `user`/`groups`
- [x] Uji 401 dan 403: `tests/unit/test_serving_auth.py`; `AUTH_REQUIRED` default `true`
- [x] Klasifikasi data: Gold public; kredensial hanya di `.env`
- [x] Log terpusat: Loki retensi 7 hari; Alloy meredaksi token Telegram, header Authorization, password, dan secret umum
- [x] Alloy memakai `docker-socket-proxy` read-only (`CONTAINERS`, `EVENTS`, `INFO`, `VERSION`), bukan socket Docker langsung; tidak ada port proxy yang dipublikasikan

## Rotasi dan riwayat Git

Langkah setelah insiden kredensial (atau saat serah terima):

1. Rotasi token bot Telegram di BotFather, lalu perbarui `.env` dan jalankan `task render-alertmanager`.
2. Buat hash baru untuk akun demo:
   `python -c "import base64; from argon2 import PasswordHasher; print(base64.b64encode(PasswordHasher().hash('sandi-baru').encode()).decode())"`,
   isi `AUTHELIA_VIEWER_PASSWORD_HASH_B64` / `AUTHELIA_ADMIN_PASSWORD_HASH_B64`, lalu `task sso-config`.
3. Riwayat lama masih memuat hash demo yang pernah di-track. Kalau repo dibagikan, bersihkan dengan `git filter-repo --path infra/authelia/users.yml --invert-paths` lalu force-push **setelah** rotasi disetujui pemilik repo.
4. Jalankan `gitleaks detect --no-git --source .` sebelum push.

## Batasan

- API di `127.0.0.1:8000` mewajibkan header SSO secara default (`AUTH_REQUIRED=true`); pengembangan lokal mematikannya lewat `compose/local.override.yml`.
- Role `operator` sudah dipakai di `/ops/status`; job operasional yang mengubah data belum tersedia.
- Kebijakan network antar-container masih mengandalkan Compose network, belum NetworkPolicy.
- Telegram Alertmanager aktif; token/chat id hanya di `.env` dan file hasil render yang gitignored.
- Alloy membaca log lewat `docker-socket-proxy` read-only yang hanya mengizinkan endpoint GET; proxy tidak dipublikasikan ke host. Risiko socket mentah tetap ada di container proxy, jadi jangan menambah izin tulis (`POST=0`).
- Loki menyimpan log 7 hari; pastikan volume `karhutla-loki-data` tidak berisi data sensitif yang tidak boleh diproses ulang.
