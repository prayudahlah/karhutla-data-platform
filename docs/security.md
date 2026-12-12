# Security

## Role

| Role | Akses |
|---|---|
| viewer | portal, dashboard, endpoint read-only |
| operator | disiapkan untuk job operasional; belum dipakai di API |
| admin | `/admin`, Prefect, Grafana, pengelolaan layanan |

## Checklist

- [x] Secret di luar Git: `.env` dan file hasil render di `.gitignore`
- [x] TLS: Caddy memakai sertifikat internal untuk domain `*.127.0.0.1.nip.io`
- [x] Network isolation: Authelia/Caddy di depan API; port API langsung hanya untuk pengembangan
- [x] Audit log: `data/audit/access.jsonl` untuk `/admin` dan `/predictions`
- [x] Uji 401 dan 403: `tests/unit/test_serving_auth.py`
- [x] Klasifikasi data: Gold public; kredensial hanya di `.env`

## Batasan

- API langsung di `127.0.0.1:8010` tidak mewajibkan header SSO saat `AUTH_REQUIRED=false`.
- Role `operator` belum diimplementasikan di API.
- Kebijakan network antar-container masih mengandalkan Compose network, belum NetworkPolicy.
- Telegram Alertmanager membutuhkan `TELEGRAM_BOT_TOKEN` dan `TELEGRAM_CHAT_ID`; tanpa itu alert hanya terlihat di UI.
