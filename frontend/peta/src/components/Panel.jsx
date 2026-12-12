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

function LayerRow({ icon, label, hint, checked, onChange, disabled }) {
  return (
    <button
      className="peta-layer"
      type="button"
      role="switch"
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
      <span className="peta-switch" aria-hidden="true" />
    </button>
  );
}

export default function Panel({
  applied,
  draft,
  onDraft,
  onApply,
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
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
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

      <form
        className="peta-form"
        onSubmit={(event) => {
          event.preventDefault();
          onApply();
        }}
      >
        <label className="peta-field">
          <span>Provinsi</span>
          <select
            id="peta-province"
            value={draft.province}
            onChange={(event) =>
              onDraft({ ...draft, province: event.target.value })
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
              value={draft.start}
              onClick={openPicker}
              onChange={(event) =>
                onDraft({ ...draft, start: event.target.value })
              }
            />
          </label>
          <label className="peta-field">
            <span>Sampai</span>
            <input
              type="date"
              value={draft.end}
              onClick={openPicker}
              onChange={(event) =>
                onDraft({ ...draft, end: event.target.value })
              }
            />
          </label>
        </div>

        <div className="peta-field">
          <span>Lapisan</span>
          <div className="peta-layers">
            <LayerRow
              icon="cells"
              label="Titik panas"
              hint="Sel grid 0,25°"
              checked={layers.cells}
              onChange={() => onLayer({ cells: !layers.cells })}
            />
            <LayerRow
              icon="air"
              label="Kualitas udara"
              hint="PM2.5 per provinsi"
              checked={metric === "air"}
              onChange={() => onMetric("air")}
            />
            <LayerRow
              icon="weather"
              label="Cuaca"
              hint="Suhu & hujan per provinsi"
              checked={metric === "weather"}
              onChange={() => onMetric("weather")}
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

        <button className="peta-apply" type="submit" disabled={loading}>
          {loading ? "Memuat data…" : "Terapkan filter"}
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
        Sel grid 0,25°, bukan titik api tunggal. Sebaran warna mengikuti tier
        bukti scar. Data{" "}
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
