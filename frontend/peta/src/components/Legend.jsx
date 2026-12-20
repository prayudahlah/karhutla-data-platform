import { AIR_LEVELS, WEATHER_LEVELS } from "../categories";
import WeatherIcon from "./WeatherIcon";

function TierLegend({ overlay = false, showCells = true }) {
  return (
    <div
      className={`peta-legend${overlay ? " peta-legend-overlay" : ""}`}
      aria-label={overlay ? "Legenda overlay sel hotspot" : "Legenda tier"}
    >
      {(overlay || showCells) ? (
        <>
          <span>
            <i className="t-kuat" />
            Kuat
          </span>
          <span>
            <i className="t-sedang" />
            Sedang
          </span>
          <span>
            <i className="t-lemah" />
            Lemah
          </span>
          <span>
            <i className="t-kandidat" />
            Kandidat
          </span>
        </>
      ) : null}
      <em>
        {overlay
          ? "Warna sel 0,25° = tier bukti scar"
          : "Marker angka = total hotspot provinsi"}
      </em>
      {!overlay && showCells ? (
        <em>Warna sel 0,25° = tier bukti scar</em>
      ) : null}
    </div>
  );
}

function CategoryLegend({ title, note, levels, ariaLabel, extra }) {
  return (
    <div className="peta-legend peta-legend-categories" aria-label={ariaLabel}>
      <strong>{title}</strong>
      <em className="peta-legend-note">{note}</em>
      {levels.map((level) => (
        <span className="peta-category" key={level.key}>
          <i style={{ background: level.color }} />
          <b>{level.label}</b>
          <small>{level.range}</small>
        </span>
      ))}
      {extra}
    </div>
  );
}

function WeatherKey() {
  return (
    <div className="peta-weather-key" aria-label="Keterangan ikon cuaca ilustratif">
      <span><WeatherIcon condition="sun" size={12} />Cerah</span>
      <span><WeatherIcon condition="cloud" size={12} />Berawan</span>
      <span><WeatherIcon condition="rain" size={12} />Hujan</span>
      <em>Ikon indikatif dari curah hujan</em>
    </div>
  );
}

export default function Legend({ metric, showCells }) {
  let main;
  if (metric === "air") {
    main = (
      <CategoryLegend
        title="Kualitas udara — PM2.5 (µg/m³)"
        note="Angka marker = rata-rata"
        levels={AIR_LEVELS}
        ariaLabel="Legenda kategori PM2.5"
      />
    );
  } else if (metric === "weather") {
    main = (
      <CategoryLegend
        title="Cuaca — suhu maksimum (°C)"
        note="Angka marker = rata-rata"
        levels={WEATHER_LEVELS}
        ariaLabel="Legenda kategori suhu"
        extra={<WeatherKey />}
      />
    );
  } else {
    main = <TierLegend showCells={showCells} />;
  }

  return (
    <div className="peta-legend-wrap">
      {main}
      {showCells && metric !== "hotspot" ? <TierLegend overlay /> : null}
    </div>
  );
}
