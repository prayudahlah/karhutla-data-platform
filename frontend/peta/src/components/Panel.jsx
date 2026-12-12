import { compact, nf } from "../api";

export default function Panel({
  draft,
  onDraft,
  onApply,
  provinces,
  layers,
  onLayer,
  base,
  onBase,
  onCollapse,
  onFit,
  stats,
  coverage,
  loading,
}) {
  return (
    <aside className="peta-panel" aria-label="Filter peta">
      <div className="peta-panel-head">
        <div>
          <div className="kicker">Peta sebaran</div>
          <h1 className="serif">Peta pemantauan</h1>
        </div>
        <div className="peta-head-actions">
          <button
            className="peta-icon-btn"
            type="button"
            title="Tampilkan seluruh Indonesia"
            aria-label="Tampilkan seluruh Indonesia"
            onClick={onFit}
          >
            ⤢
          </button>
          <button
            className="peta-icon-btn"
            type="button"
            title="Sembunyikan panel"
            aria-label="Sembunyikan panel"
            onClick={onCollapse}
          >
            −
          </button>
        </div>
      </div>

      <a className="peta-back" href="/dashboard">
        ← Kembali ke dashboard
      </a>

      <div className="peta-stats">
        <div>
          <span>Hotspot</span>
          <b>{nf.format(stats.total)}</b>
        </div>
        <div>
          <span>FRP</span>
          <b>{compact.format(stats.frp)}</b>
        </div>
        <div>
          <span>Provinsi</span>
          <b>{nf.format(stats.provinces)}</b>
        </div>
      </div>
      <p className="peta-cover">{coverage}</p>

      <form
        className="peta-form"
        onSubmit={(event) => {
          event.preventDefault();
          onApply();
        }}
      >
        <label className="peta-field">
          <span>Wilayah</span>
          <select
            id="peta-province"
            value={draft.province}
            onChange={(event) =>
              onDraft({ ...draft, province: event.target.value })
            }
          >
            <option value="">Semua provinsi</option>
            {provinces.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>

        <div className="peta-dates">
          <label className="peta-field">
            <span>Mulai</span>
            <input
              type="date"
              value={draft.start}
              onChange={(event) =>
                onDraft({ ...draft, start: event.target.value })
              }
            />
          </label>
          <label className="peta-field">
            <span>Selesai</span>
            <input
              type="date"
              value={draft.end}
              onChange={(event) =>
                onDraft({ ...draft, end: event.target.value })
              }
            />
          </label>
        </div>

        <div className="peta-field">
          <span>Layer</span>
          <div className="peta-toggles">
            <label>
              <input
                type="checkbox"
                checked={layers.cells}
                onChange={(event) => onLayer({ ...layers, cells: event.target.checked })}
              />
              Sel hotspot
            </label>
            <label>
              <input
                type="checkbox"
                checked={layers.provinces}
                onChange={(event) =>
                  onLayer({ ...layers, provinces: event.target.checked })
                }
              />
              Koroplet provinsi
            </label>
            <label>
              <input
                type="checkbox"
                checked={layers.borders}
                onChange={(event) =>
                  onLayer({ ...layers, borders: event.target.checked })
                }
              />
              Batas provinsi
            </label>
          </div>
        </div>

        <div className="peta-field">
          <span>Basemap</span>
          <div className="peta-seg" role="group" aria-label="Pilih basemap">
            {["dark", "satellite", "light"].map((name) => (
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

        <button className="peta-apply" type="submit" disabled={loading}>
          {loading ? "Memuat…" : "Terapkan"}
        </button>
      </form>

      <p className="peta-note">
        Sel grid 0,25°, bukan titik api. Warna mengikuti tier bukti scar.
        Klik provinsi atau sel untuk memfilter; klik area kosong untuk reset.
      </p>
    </aside>
  );
}
