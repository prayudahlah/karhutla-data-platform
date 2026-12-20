-- DDL mart serving Gold di PostgreSQL.
-- Tabel ini adalah cermin snapshot Iceberg yang dibuat oleh
-- `python -m serving.sync_marts` (CREATE OR REPLACE TABLE AS SELECT).
-- File ini mendokumentasikan skema minimal untuk audit dan query manual.

-- Mart 1: hotspot, FRP, scar, cuaca, AQ per provinsi per hari.
CREATE TABLE IF NOT EXISTS gold_province_daily (
    province VARCHAR,
    date DATE,
    island VARCHAR,
    hotspot_count INTEGER,
    hotspot_kuat INTEGER,
    hotspot_sedang INTEGER,
    hotspot_lemah INTEGER,
    hotspot_kandidat INTEGER,
    active_cells INTEGER,
    frp_sum DOUBLE PRECISION,
    frp_mean DOUBLE PRECISION,
    frp_max DOUBLE PRECISION,
    freshness_at TIMESTAMP,
    scar_pixels_cum BIGINT,
    scar_area_km2_cum DOUBLE PRECISION,
    temp_max DOUBLE PRECISION,
    rh_min DOUBLE PRECISION,
    precip_sum DOUBLE PRECISION,
    wind_speed_max DOUBLE PRECISION,
    vpd_max DOUBLE PRECISION,
    weather_hours INTEGER,
    weather_complete BOOLEAN,
    pm25_mean DOUBLE PRECISION,
    pm25_max DOUBLE PRECISION
);

-- Mart 2: luas area terbakar bulanan per provinsi.
CREATE TABLE IF NOT EXISTS gold_burn_scar_monthly (
    burn_month VARCHAR,
    province VARCHAR,
    island VARCHAR,
    scar_pixels BIGINT,
    scar_area_km2 DOUBLE PRECISION,
    tile_count INTEGER,
    qa_mean DOUBLE PRECISION,
    uncertainty_mean DOUBLE PRECISION,
    first_burn_date DATE,
    last_burn_date DATE
);

-- Mart 3: prediksi risiko harian per sel (same-day dan D-D+2).
CREATE TABLE IF NOT EXISTS gold_risk_prediction_daily (
    date DATE,
    target_date DATE,
    horizon_days INTEGER,
    cell_id VARCHAR,
    input_record_id VARCHAR,
    province VARCHAR,
    cell_lat DOUBLE PRECISION,
    cell_lon DOUBLE PRECISION,
    risk_score DOUBLE PRECISION,
    risk_tier VARCHAR,
    model_version VARCHAR,
    predicted_at TIMESTAMP,
    status VARCHAR
);

-- Tabel pendukung granular sel-hari (bukan mart agregat).
CREATE TABLE IF NOT EXISTS gold_cell_daily (
    cell_id VARCHAR,
    date DATE,
    cell_lat DOUBLE PRECISION,
    cell_lon DOUBLE PRECISION,
    province VARCHAR
);

-- Contoh query konsumen (lima query):
-- 1) total hotspot per tier per provinsi pada rentang tanggal
SELECT province,
       SUM(hotspot_kuat) AS kuat,
       SUM(hotspot_sedang) AS sedang,
       SUM(hotspot_lemah) AS lemah,
       SUM(hotspot_kandidat) AS kandidat
FROM gold_province_daily
WHERE date BETWEEN DATE '2026-09-01' AND DATE '2026-09-30'
GROUP BY province ORDER BY province;

-- 2) total FRP harian seluruh provinsi
SELECT date, SUM(frp_sum) AS frp_total, MAX(frp_max) AS frp_puncak
FROM gold_province_daily
WHERE date BETWEEN DATE '2026-09-01' AND DATE '2026-09-30'
GROUP BY date ORDER BY date;

-- 3) luas terbakar bulanan per provinsi
SELECT burn_month, province, scar_pixels, scar_area_km2
FROM gold_burn_scar_monthly
ORDER BY burn_month, scar_area_km2 DESC;

-- 4) jumlah sel berisiko tinggi/sedang per provinsi
SELECT province, risk_tier, COUNT(*) AS sel
FROM gold_risk_prediction_daily
WHERE date = DATE '2026-09-30' AND horizon_days = 2
  AND risk_tier IN ('tinggi', 'sedang')
GROUP BY province, risk_tier ORDER BY province, risk_tier;

-- 5) kelengkapan cuaca harian per tanggal
SELECT date, COUNT(*) AS provinsi, SUM(CASE WHEN weather_complete THEN 1 ELSE 0 END) AS lengkap
FROM gold_province_daily
WHERE date BETWEEN DATE '2026-09-01' AND DATE '2026-09-30'
GROUP BY date ORDER BY date;
