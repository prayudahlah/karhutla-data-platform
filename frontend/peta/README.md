# Peta React

Versi React untuk halaman `/peta`. Portal lain tetap memakai Jinja.

## Build

```bash
npm install
npm run build
```

Hasil build ditulis ke `src/serving/static/peta-react/` dan ikut di-commit,
supaya Docker tidak perlu Node saat deploy. Setelah build, naikkan query
`?v=` pada `src/serving/templates/peta_react.html` agar cache browser lepas.

## Dev

```bash
npm run dev
```

Vite mem-proxy `/hotspots`, `/cells`, `/meta`, dan `/static` ke
`http://127.0.0.1:8000`, jadi API serving harus jalan lebih dulu.

## Struktur

- `src/App.jsx` — state filter, fetch data, URL state
- `src/map/controller.js` — Leaflet imperatif (basemap, koroplet, sel)
- `src/components/Panel.jsx` — panel filter
- `src/components/Legend.jsx` — legenda tier

Halaman lama tetap tersedia di `/peta/klasik` sebagai cadangan.
