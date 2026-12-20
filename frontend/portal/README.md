# Portal React

Versi React untuk halaman portal: `/`, `/catalog`, `/catalog/{name}`, `/lineage`,
dan `/admin`. Data halaman dikirim server lewat
`<script id="portal-data" type="application/json">`, jadi tidak ada endpoint
katalog baru.

## Build

```bash
npm install
npm run build
```

Hasil build ditulis ke `src/serving/static/portal-react/` dan ikut di-commit.
Setelah build, naikkan query `?v=` di
`src/serving/templates/portal_react.html`.

## Fallback

Semua halaman portal bisa dibuka dalam versi Jinja lama dengan menambahkan
`?klasik=1`, misalnya `/catalog?klasik=1` atau `/lineage?klasik=1`.

## Struktur

- `src/main.jsx` — membaca `data-page` dan payload JSON
- `src/pages/HomePage.jsx` — ringkasan dan layanan
- `src/pages/CatalogPage.jsx` — daftar tabel Gold
- `src/pages/DatasetPage.jsx` — detail tabel, freshness, lokasi, skema
- `src/pages/LineagePage.jsx` — graf lineage dan tabel edge
- `src/pages/AdminPage.jsx` — identitas SSO dan layanan
