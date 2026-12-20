import { useEffect } from "react";
import { fmtDate, nf, nf1 } from "../api";
import {
  AIR_ADVICE,
  airCategory,
  weatherCategory,
  weatherCondition,
} from "../categories";
import WeatherIcon from "./WeatherIcon";

const nf2 = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 });

function num(value) {
  if (value === null || value === undefined || value === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function fmt(value, digits = 1, suffix = "") {
  const parsed = num(value);
  if (parsed === null) return "\u2014";
  const formatter = digits === 2 ? nf2 : digits === 0 ? nf : nf1;
  return `${formatter.format(parsed)}${suffix}`;
}

function Row({ label, value }) {
  return (
    <div className="peta-detail-row">
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );
}

export default function ProvinceDetailCard({
  province,
  range,
  hotspot,
  air,
  weather,
  filterActive,
  onFilter,
  onClose,
}) {
  useEffect(() => {
    const onKey = (event) => {
      if (event.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  if (!province) return null;

  const period =
    range?.start && range?.end
      ? range.start === range.end
        ? fmtDate(range.end)
        : `${fmtDate(range.start)} – ${fmtDate(range.end)}`
      : "Periode terbaru";

  const airValue = num(air?.value);
  const airCat = airValue === null ? null : airCategory(airValue);
  const tempValue = num(weather?.value);
  const tempCat = tempValue === null ? null : weatherCategory(tempValue);
  const tempCondition = tempValue === null ? null : weatherCondition(weather);

  return (
    <aside
      className="peta-detail-card"
      role="dialog"
      aria-label={`Detail provinsi ${province}`}
    >
      <div className="peta-detail-head">
        <div>
          <div className="peta-detail-kicker">Detail provinsi</div>
          <h2>{province}</h2>
          <p>{period}</p>
        </div>
        <button
          className="peta-detail-close"
          type="button"
          aria-label="Tutup detail"
          onClick={onClose}
        >
          &times;
        </button>
      </div>

      <div className="peta-detail-body">
        <section className="peta-detail-section">
          <div className="peta-detail-section-head">
            <h3>Kualitas udara</h3>
            {airCat ? (
              <span
                className="peta-detail-pill"
                style={{ background: airCat.color, color: airCat.text }}
              >
                {airCat.label}
              </span>
            ) : null}
          </div>
          {airValue !== null ? (
            <>
              <div className="peta-detail-main">
                {nf1.format(airValue)} <small>µg/m³</small>
                <span>PM2.5 rata-rata</span>
              </div>
              <p className="peta-detail-advice">
                {AIR_ADVICE[airCat?.key] || "Kategori indikatif berdasarkan PM2.5."}
              </p>
              <div className="peta-detail-grid">
                <Row label="PM2.5 maksimum" value={fmt(air.max, 1, " µg/m³")} />
                <Row label="Hari berdata" value={fmt(air.days, 0)} />
              </div>
              <p className="peta-detail-advice">
                Ringkasan provinsi saat ini memuat PM2.5; polutan lain (PM10,
                CO, NO₂, SO₂, O₃, AOD) tersedia pada data grid sel 0,25°.
              </p>
            </>
          ) : (
            <p className="peta-detail-empty">
              Data kualitas udara tidak tersedia untuk periode ini.
            </p>
          )}
        </section>

        <section className="peta-detail-section">
          <div className="peta-detail-section-head">
            <h3>Cuaca</h3>
            {tempCat ? (
              <span
                className="peta-detail-pill"
                style={{ background: tempCat.color, color: tempCat.text }}
              >
                {tempCat.label}
              </span>
            ) : null}
          </div>
          {tempValue !== null ? (
            <>
              <div className="peta-detail-main">
                {nf1.format(tempValue)} <small>°C</small>
                <span>Suhu maksimum rata-rata</span>
              </div>
              {tempCondition ? (
                <div className="peta-detail-condition">
                  <WeatherIcon condition={tempCondition} size={16} />
                  <span>{tempCondition.label} (indikatif)</span>
                  <em>ilustrasi dari curah hujan, bukan citra satelit</em>
                </div>
              ) : null}
              <div className="peta-detail-grid">
                <Row label="Suhu maks tertinggi" value={fmt(weather.max, 1, " °C")} />
                <Row label="RH minimum rata-rata" value={fmt(weather.rh, 1, " %")} />
                <Row label="Curah hujan total" value={fmt(weather.rainTotal, 1, " mm")} />
                <Row label="Rata-rata hujan/hari" value={fmt(weather.rain, 1, " mm")} />
                <Row label="Angin maksimum" value={fmt(weather.windMax, 1, " km/jam")} />
                <Row label="VPD maksimum" value={fmt(weather.vpdMax, 2)} />
                <Row
                  label="Hari cuaca lengkap"
                  value={
                    weather.days
                      ? `${fmt(weather.completeDays, 0)} / ${fmt(weather.days, 0)}`
                      : fmt(weather.completeDays, 0)
                  }
                />
              </div>
            </>
          ) : (
            <p className="peta-detail-empty">
              Data cuaca tidak tersedia untuk periode ini.
            </p>
          )}
        </section>

        <section className="peta-detail-section">
          <div className="peta-detail-section-head">
            <h3>Hotspot</h3>
            {hotspot ? (
              <span className="peta-detail-context">NASA FIRMS</span>
            ) : null}
          </div>
          {hotspot ? (
            <>
              <div className="peta-detail-main">
                {nf.format(num(hotspot.hotspot_count) || 0)} <small>titik</small>
                <span>Total hotspot provinsi</span>
              </div>
              <div className="peta-detail-grid">
                <Row label="Kuat" value={nf.format(num(hotspot.hotspot_kuat) || 0)} />
                <Row label="Sedang" value={nf.format(num(hotspot.hotspot_sedang) || 0)} />
                <Row label="Lemah" value={nf.format(num(hotspot.hotspot_lemah) || 0)} />
                <Row label="Kandidat" value={nf.format(num(hotspot.hotspot_kandidat) || 0)} />
                <Row label="FRP total" value={fmt(hotspot.frp_sum, 1, " MW")} />
                <Row label="FRP maksimum" value={fmt(hotspot.frp_max, 1, " MW")} />
                <Row label="Sel aktif / hari" value={fmt(hotspot.active_cell_days, 0)} />
              </div>
            </>
          ) : (
            <p className="peta-detail-empty">
              Data hotspot tidak tersedia untuk periode ini.
            </p>
          )}
        </section>
      </div>

      <div className="peta-detail-foot">
        <button
          className="peta-detail-action"
          type="button"
          onClick={() => onFilter?.(province)}
          disabled={filterActive}
        >
          {filterActive ? "Filter provinsi aktif" : "Filter peta ke provinsi ini"}
        </button>
        <p className="peta-detail-note">
          Kategori PM2.5 bersifat indikatif (bukan ISPU/AQI resmi). Sumber:
          NASA FIRMS · Open-Meteo/CAMS · MCD64A1. Agregat provinsi, bukan
          peringatan resmi.
        </p>
      </div>
    </aside>
  );
}
