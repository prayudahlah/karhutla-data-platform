import { compact, fmtDate, nf } from "../api";
import { HORIZONS, RISK_TIERS } from "../prediction";
import ModeSwitch from "./ModeSwitch";

export default function PredictionPanel({
  mode,
  onMode,
  applied,
  onFilters,
  provinces,
  layers,
  onLayer,
  predDate,
  effectiveDate,
  onDate,
  onLatestDate,
  horizon,
  onHorizon,
  meta,
  rows,
  loading,
  error,
  onRetry,
  onCollapse,
  onFit,
}) {
  const total = Number(meta?.total) || rows.length;
  const tierCounts = meta?.tier_counts || {};
  const activeHorizon = HORIZONS.find((item) => item.value === horizon);
  const hasRows = rows.length > 0;
  const target = meta?.target_date;
  const model = meta?.model_version;

  return (
    <aside className="peta-panel peta-prediction-panel" aria-label="Filter peta prediksi">
      <ModeSwitch mode={mode} onMode={onMode} />

      <div className="peta-panel-head">
        <div className="peta-panel-title">
          <div className="peta-kicker">
            <span className="peta-live" aria-hidden="true" />
            Prediksi risiko ML
          </div>
          <h1 className="serif">Peta prediksi risiko</h1>
          <p className="peta-sub">
            {loading
              ? "Memuat data prediksi…"
              : hasRows
                ? `${nf.format(total)} sel diprediksi`
                : "Belum ada data pada pilihan ini"}
          </p>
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

      <div className="peta-pred-panel-body">
        <div className="peta-field">
          <span className="peta-pred-label-row">
            <span>Tanggal prediksi</span>
            <button className="peta-link-btn" type="button" onClick={onLatestDate}>
              Pakai terbaru
            </button>
          </span>
          <input
            type="date"
            value={effectiveDate || ""}
            onChange={(event) => onDate(event.target.value)}
            aria-label="Tanggal prediksi"
          />
        </div>

        <div className="peta-field">
          <span>Horizon prediksi</span>
          <div className="peta-horizon" role="group" aria-label="Pilih horizon prediksi">
            {HORIZONS.map((item) => (
              <button
                key={item.value}
                type="button"
                className={horizon === item.value ? "is-active" : ""}
                aria-pressed={horizon === item.value}
                title={item.hint}
                onClick={() => onHorizon(item.value)}
              >
                {item.label}
              </button>
            ))}
          </div>
          <p className="peta-layer-note">
            {activeHorizon ? activeHorizon.hint : "Pilih horizon prediksi."}
          </p>
        </div>

        <label className="peta-field">
          <span>Provinsi</span>
          <select
            value={applied.province}
            onChange={(event) =>
              onFilters({ ...applied, province: event.target.value })
            }
            aria-label="Filter provinsi prediksi"
          >
            <option value="">Seluruh Indonesia</option>
            {provinces.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>

        <div className="peta-pred-summary">
          <div className="peta-pred-total">
            <span>Sel diprediksi</span>
            <b>{loading ? "…" : nf.format(total)}</b>
            <small>{target ? `Target ${fmtDate(target)}` : `Horizon H+${horizon}`}</small>
          </div>
          <div className="peta-pred-tiers">
            {RISK_TIERS.map((tier) => {
              const count = Number(tierCounts[tier.key]) || 0;
              const share = total ? (count / total) * 100 : 0;
              return (
                <div className="peta-pred-tier" key={tier.key}>
                  <i style={{ background: tier.color }} aria-hidden="true" />
                  <span>{tier.label}</span>
                  <b>{nf.format(count)}</b>
                  <small>({share.toFixed(1).replace(".", ",")}%)</small>
                </div>
              );
            })}
          </div>
          {model ? (
            <p className="peta-pred-model">
              Model <span className="mono">{model}</span>
              {meta?.date ? ` · Prediksi ${fmtDate(meta.date)}` : ""}
            </p>
          ) : null}
        </div>

        {error ? (
          <div className="peta-pred-message is-error" role="alert">
            <p>Gagal memuat prediksi: {error}</p>
            {onRetry ? (
              <button className="peta-link-btn" type="button" onClick={onRetry}>
                Coba lagi
              </button>
            ) : null}
          </div>
        ) : null}

        {!loading && !error && !hasRows ? (
          <div className="peta-pred-message" role="status">
            <p>
              Belum ada prediksi untuk H+{horizon}
              {effectiveDate ? ` pada ${fmtDate(effectiveDate)}` : ""}. Coba
              tanggal lain atau horizon lain.
            </p>
          </div>
        ) : null}

        <div className="peta-field">
          <span>Overlay peta</span>
          <div className="peta-layers">
            <button
              className="peta-layer"
              type="button"
              role="switch"
              aria-checked={layers.borders !== false}
              onClick={() => onLayer({ borders: !(layers.borders !== false) })}
            >
              <span className="peta-layer-label">
                Batas provinsi
                <em>Garis administrasi</em>
              </span>
              <span className="peta-switch" aria-hidden="true" />
            </button>
          </div>
        </div>

        <p className="peta-layer-note">
          Klik sel di peta untuk melihat detail skor, model, dan status prediksi.
          Warna mengikuti tingkat risiko; ukuran mengikuti skor.
        </p>
      </div>

      <p className="peta-note">
        Skor risiko adalah penilaian relatif model pada sel grid 0,25°, bukan
        kepastian kejadian. {compact.format(total)} sel diprediksi pada horizon
        H+{horizon}.
      </p>
    </aside>
  );
}
