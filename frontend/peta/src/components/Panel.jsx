import { compact, fmtDate, nf } from "../api";

function openPicker(event) {
  const input = event.currentTarget;
  if (input && typeof input.showPicker === "function") {
    try {
      input.showPicker();
    } catch {
      /* picker tidak tersedia */
    }
  }
}

function Glyph({ name }) {
  const common = {
    width: 15,
    height: 15,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round",
    strokeLinejoin: "round",
    "aria-hidden": "true",
  };
  if (name === "cells") {
    return (
      <svg {...common}>
        <circle cx="7.5" cy="8.5" r="2.4" />
        <circle cx="15.5" cy="14.5" r="3.2" />
        <circle cx="17" cy="6" r="1.4" />
      </svg>
    );
  }
  if (name === "air") {
    return (
      <svg {...common}>
        <path d="M4 9h9.5a2.6 2.6 0 1 0-2.6-2.6" />
        <path d="M4 14h13a2.8 2.8 0 1 1-2.8 2.8" />
        <path d="M4 19h6" />
      </svg>
    );
  }
  if (name === "weather") {
    return (
      <svg {...common}>
        <circle cx="8" cy="8" r="3" />
        <path d="M8 2v1.4M8 12.6V14M2 8h1.4M12.6 8H14M3.8 3.8l1 1M11.2 11.2l1 1" />
        <path d="M7 18h10a3 3 0 0 0 0-6 4.5 4.5 0 0 0-8.6 1.2A2.6 2.6 0 0 0 7 18z" />
      </svg>
    );
  }
  if (name === "border") {
    return (
      <svg {...common}>
        <path d="M4 6l6-2 4 3 6-2v8l-6 2-4-3-6 2V6z" />
      </svg>
    );
  }
  if (name === "volcano") {
    return (
      <svg {...common}>
        <path d="M3 19h18l-6-9h-2l-1.6 2.4L9 7 3 19z" />
        <path d="M9 7l1.5-2.5L13 6" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d="M3 8h11a3 3 0 1 0-3-3" />
      <path d="M3 13h15a3 3 0 1 1-3 3" />
      <path d="M3 18h7" />
    </svg>
  );
}

function LayerRow({ icon, label, hint, checked, onChange, disabled, radio = false }) {
  return (
    <button
      className="peta-layer"
      type="button"
      role={radio ? "radio" : "switch"}
      aria-checked={checked}
      disabled={disabled}
      onClick={onChange}
    >
      <span className="peta-layer-icon" data-icon={icon}>
        <Glyph name={icon} />
      </span>
      <span className="peta-layer-label">
        {label}
        <em>{hint}</em>
      </span>
      <span className={radio ? "peta-radio-mark" : "peta-switch"} aria-hidden="true" />
    </button>
  );
}

export default function Panel({
  applied,
  onFilters,
  rangeInvalid,
  onReset,
  provinces,
  layers,
  onLayer,
  metric,
  onMetric,
  base,
  onBase,
  onCollapse,
  onFit,
  stats,
  coverage,
  loading,
  note,
}) {
  const metricNote =
    metric === "air"
      ? "Warna poligon provinsi mengikuti rata-rata PM2.5."
      : metric === "weather"
        ? "Warna poligon provinsi mengikuti suhu maksimum rata-rata; hujan dan RH ada di tooltip."
        : "Warna poligon provinsi mengikuti jumlah hotspot; sel grid mengikuti tier bukti scar.";

  return (
    <aside className="peta-panel" aria-label="Filter peta">
      <div className="peta-panel-head">
        <div className="peta-panel-title">
          <div className="peta-kicker">
            <span className="peta-live" aria-hidden="true" />
            Pantauan karhutla
          </div>
          <h1 className="serif">Peta pemantauan</h1>
          <p className="peta-sub">{coverage}</p>
        </div>
        <div className="peta-head-actions">
          <button
            className="peta-icon-btn"
            type="button"
            title="Tampilkan seluruh Indonesia"
            aria-label="Tampilkan seluruh Indonesia"
            onClick={onFit}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
            </svg>
          </button>
          <button
            className="peta-icon-btn"
            type="button"
            title="Sembunyikan panel"
            aria-label="Sembunyikan panel"
            onClick={onCollapse}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M5 12h14" />
            </svg>
          </button>
        </div>
      </div>

      <div className="peta-stats">
        <div className="peta-stat">
          <span>
            <i className="dot dot-hot" aria-hidden="true" />
            Titik panas
          </span>
          <b>{nf.format(stats.total)}</b>
        </div>
        <div className="peta-stat">
          <span>
            <i className="dot dot-frp" aria-hidden="true" />
            FRP
          </span>
          <b>
            {compact.format(stats.frp)}
            <small>MW</small>
          </b>
        </div>
        <div className="peta-stat">
          <span>
            <i className="dot dot-prov" aria-hidden="true" />
            Provinsi
          </span>
          <b>{nf.format(stats.provinces)}</b>
        </div>
      </div>

      <form className="peta-form" onSubmit={(event) => event.preventDefault()}>
        <label className="peta-field">
          <span>Provinsi</span>
          <select
            id="peta-province"
            value={applied.province}
            onChange={(event) =>
              onFilters({ ...applied, province: event.target.value })
            }
          >
            <option value="">Seluruh Indonesia</option>
            {provinces.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>

        <div className="peta-dates">
          <label className="peta-field">
            <span>Dari</span>
            <input
              type="date"
              value={applied.start}
              onClick={openPicker}
              onChange={(event) =>
                onFilters({ ...applied, start: event.target.value })
              }
            />
          </label>
          <label className="peta-field">
            <span>Sampai</span>
            <input
              type="date"
              value={applied.end}
              onClick={openPicker}
              onChange={(event) =>
                onFilters({ ...applied, end: event.target.value })
              }
            />
          </label>
        </div>
        {rangeInvalid ? (
          <p className="peta-field-error" role="alert">
            Tanggal mulai harus sebelum tanggal selesai.
          </p>
        ) : null}

        <div className="peta-field">
          <span>
            Metrik provinsi <em className="peta-field-hint">(pilih satu)</em>
          </span>
          <div className="peta-layers" role="radiogroup" aria-label="Metrik provinsi">
            <LayerRow
              radio
              icon="cells"
              label="Hotspot provinsi"
              hint="Sebaran hotspot per provinsi"
              checked={metric === "hotspot"}
              onChange={() => onMetric("hotspot")}
            />
            <LayerRow
              radio
              icon="air"
              label="Kualitas udara"
              hint="PM2.5 rata-rata per provinsi"
              checked={metric === "air"}
              onChange={() => onMetric("air")}
            />
            <LayerRow
              radio
              icon="weather"
              label="Cuaca"
              hint="Suhu maksimum rata-rata per provinsi"
              checked={metric === "weather"}
              onChange={() => onMetric("weather")}
            />
          </div>
        </div>

        <div className="peta-field">
          <span>Overlay tambahan</span>
          <div className="peta-layers">
            <LayerRow
              icon="cells"
              label="Sel hotspot"
              hint="Grid 0,25° (overlay terpisah)"
              checked={layers.cells}
              onChange={() => onLayer({ cells: !layers.cells })}
            />
            <LayerRow
              icon="border"
              label="Batas provinsi"
              hint="Garis administrasi"
              checked={layers.borders}
              onChange={() => onLayer({ borders: !layers.borders })}
            />
            <LayerRow
              icon="volcano"
              label="Gunung api"
              hint="Belum ada data"
              disabled
            />
            <LayerRow
              icon="wind"
              label="Aliran angin"
              hint="Belum ada data"
              disabled
            />
          </div>
          {note ? <p className="peta-layer-note">{note}</p> : null}
        </div>

        <p className="peta-layer-note">
          Filter tanggal dan provinsi diterapkan otomatis.
        </p>
        <button className="peta-reset" type="button" onClick={onReset} disabled={loading}>
          {loading ? "Memuat data..." : "Reset filter"}
        </button>
      </form>

      <div className="peta-basemap">
        <span>Tampilan peta</span>
        <div className="peta-seg" role="group" aria-label="Pilih basemap">
          {["satellite", "dark", "light"].map((name) => (
            <button
              key={name}
              type="button"
              data-base={name}
              className={base === name ? "on" : ""}
              onClick={() => onBase(name)}
            >
              {name === "dark" ? "Gelap" : name === "light" ? "Terang" : "Satelit"}
            </button>
          ))}
        </div>
      </div>

      <p className="peta-note">
        {metricNote} Data{" "}
        {applied.start && applied.end ? (
          <strong>
            {applied.start === applied.end
              ? fmtDate(applied.end)
              : `${fmtDate(applied.start)} – ${fmtDate(applied.end)}`}
          </strong>
        ) : (
          "terbaru"
        )}{" "}
        bersifat indikatif, bukan peringatan resmi.
      </p>
    </aside>
  );
}
