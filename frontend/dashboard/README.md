# Dashboard React

Versi React untuk `/dashboard`. Portal lain tetap memakai Jinja.

## Build

```bash
npm install
npm run build
```

Hasil build ditulis ke `src/serving/static/dashboard-react/` dan ikut
di-commit. Setelah build, naikkan query `?v=` di
`src/serving/templates/dashboard_react.html`.

## Dev

```bash
npm run dev
```

Vite mem-proxy endpoint API ke `http://127.0.0.1:8000`, jadi jalankan API
serving lebih dulu.

## Struktur

- `src/App.jsx` — filter, fetch, tab, tema
- `src/components/Kpis.jsx` — lima KPI + sparkline + bar tier
- Eksplorasi peta hotspot dan prediksi interaktif dipindahkan ke halaman `/peta` (mode Analitik & Prediksi)
- `src/components/TrendPanel.jsx` — tren harian + rata-rata 7 hari
- `src/components/RankPanel.jsx` — top provinsi (hotspot dan scar)
- `src/components/DonutPanel.jsx` — komposisi tier
- `src/components/TierWeeklyChart.jsx` — batang mingguan per tier
- `src/components/FrpChart.jsx` — luas/garis FRP harian
- `src/components/DayStrip.jsx` — kalender intensitas harian
- `src/components/DetailTab.jsx` — prediksi D-D+2 dan kesiapan model

Halaman lama tetap tersedia di `/dashboard/klasik`.
