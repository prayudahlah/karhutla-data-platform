# Security

## Role

| Role | Akses |
|---|---|
| viewer | portal, dashboard, endpoint read-only |
| operator | `/ops/status` dan job operasional read-only; bukan pengelolaan admin |
| admin | `/admin`, Prefect, Grafana, pengelolaan layanan |

## Checklist

- [x] Secret di luar Git: `.env` dan file hasil render di `.gitignore`
- [x] TLS: Caddy memakai sertifikat internal untuk domain `*.127.0.0.1.nip.io`
- [x] Network isolation: Authelia/Caddy di depan API; port API langsung hanya untuk pengembangan
- [x] Audit log: `data/audit/access.jsonl` untuk `/admin` dan `/predictions`
- [x] Uji 401 dan 403: `tests/unit/test_serving_auth.py`
- [x] Klasifikasi data: Gold public; kredensial hanya di `.env`
- [x] Log terpusat: Loki retensi 7 hari; Alloy meredaksi token Telegram, header Authorization, password, dan secret umum
- [x] Docker socket Alloy dipasang read-only; akses tetap setara root dan hanya untuk lokal/demo

## Batasan

- API langsung di `127.0.0.1:8010` tidak mewajibkan header SSO saat `AUTH_REQUIRED=false`.
- Role `operator` sudah dipakai di `/ops/status`; job operasional yang mengubah data belum tersedia.
- Kebijakan network antar-container masih mengandalkan Compose network, belum NetworkPolicy.
- Telegram Alertmanager aktif; token/chat id hanya di `.env` dan file hasil render yang gitignored.
- Alloy membaca Docker socket untuk log; jangan membuka port Docker socket ke host publik. Untuk produksi, gunakan socket proxy atau driver logging terbatas.
- Loki menyimpan log 7 hari; pastikan volume `karhutla-loki-data` tidak berisi data sensitif yang tidak boleh diproses ulang.
