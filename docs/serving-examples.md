# Contoh Request-Response Serving

Base URL lokal: `http://127.0.0.1:8010` (dengan `local.override.yml`, auth lokal nonaktif;
di produksi lewat Caddy/Authelia dan header `Remote-User`/`Remote-Groups`).

## 1. Health

```bash
curl -i "http://127.0.0.1:8010/health"
```

Respons `200` memuat `status`, `row_counts` (`province_daily`, `burn_scar_monthly`, `cell_daily`),
`latest_date`, `freshness_at`, `iceberg` (snapshot + `stale`), dan `predictions` (`status`, `stale`, `age_hours`).

## 2. Ringkasan hotspot

```bash
curl -i "http://127.0.0.1:8010/hotspots/summary?start=2026-09-01&end=2026-09-30&limit=1"
```

Respons `200`:

```json
{
  "count": 38,
  "rows": [
    {
      "province": "Kalimantan Tengah",
      "hotspot_count": 129250,
      "hotspot_kuat": 8882,
      "hotspot_sedang": 4197,
      "frp_sum": 1327991.84,
      "frp_max": 1329.51,
      "first_date": "2026-09-01",
      "last_date": "2026-09-30"
    }
  ]
}
```

## 3. Prediksi D-D+2

```bash
curl -i "http://127.0.0.1:8010/predictions/daily?date=2026-09-30&horizon_days=2&limit=1"
```

Respons `200` memuat `date`, `target_date`, `horizon_days`, `model_version`,
`total`, `tier_counts`, dan `rows` dengan kolom `cell_id`, `input_record_id`,
`risk_score`, `risk_tier`, `predicted_at`, `status`.

## 4. Parameter tanggal invalid

```bash
curl -i "http://127.0.0.1:8010/hotspots/summary?start=2026-99-99"
```

Respons `400` (bukan 422):

```json
{
  "detail": "Parameter tidak valid",
  "errors": [{"type": "date_from_datetime_parsing", "...": "..."}]
}
```

## 5. OpenAPI

```bash
curl -s "http://127.0.0.1:8010/openapi.json" | python -m json.tool | head
```

Dokumentasi interaktif: `http://127.0.0.1:8010/docs`.

## Freshness

- `GET /health` melaporkan umur snapshot Iceberg (`iceberg.age_hours`, `iceberg.stale` jika > 26 jam)
  dan umur prediksi (`predictions.age_hours`, `predictions.stale`).
- Respons API selalu membawa header `X-Run-ID` untuk korelasi log terstruktur.
