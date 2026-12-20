import { compact, fmtDate, nf, nf1 } from "../api";
import { HORIZONS, RISK_TIERS, RISK_TIER_META, horizonMeta } from "../prediction";
import ModeSwitch from "./ModeSwitch";

function cellKey(cell) {
  if (!cell) return "";
  return `${cell.cell_id || ""}|${cell.date || ""}|${cell.horizon_days ?? ""}`;
}

export default function PredictionPanel({
  mode,
  onMode,
  applied,
  onFilters,
  provinces,
  base,
  onBase,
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
  visibleTiers,
  onToggleTier,
  onFocusPriority,
  onShowAllTiers,
  topCells,
  onSelectCell,
  selectedCell,
  layers,
  onLayer,
  onCollapse,
  onFit,
}) {
  const horizonInfo = horizonMeta(horizon);
  const total = Number(meta?.total) || rows.length;
  const tierCounts = meta?.tier_counts || {};
  const hasRows = rows.length > 0;
  const date = meta?.date || effectiveDate;
  const target = meta?.target_date;
  const windowLabel =
    horizon === 2 && date && target
      ? `${fmtDate(date)} – ${fmtDate(target)}`
      : date
        ? fmtDate(date)
        : "—";
  const model = meta?.model_version;
  const allVisible = RISK_TIERS.every(
    (tier) => visibleTiers?.[tier.key] !== false,
  );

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
                ? `${nf.format(total)} sel diprediksi · ${horizonInfo.shortLabel}`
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
          <span>Jenis prediksi</span>
          <div className="peta-horizon peta-horizon-2" role="group" aria-label="Pilih horizon prediksi">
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
          <p className="peta-layer-note">{horizonInfo.hint}</p>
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
              <small>
                {horizon === 2 ? `Jendela D?D+2: ${windowLabel}` : `Tanggal D: ${windowLabel}`}
              </small>
          </div>
          <div className="peta-pred-tiers">
            {RISK_TIERS.map((tier) => {
              const count = Number(tierCounts[tier.key]) || 0;
              const share = total ? (count / total) * 100 : 0;
              const active = visibleTiers?.[tier.key] !== false;
              return (
                <button
                  className={`peta-pred-tier${active ? " is-active" : ""}`}
                  key={tier.key}
                  type="button"
                  aria-pressed={active}
                  title={`Tampilkan atau sembunyikan sel risiko ${tier.label}`}
                  onClick={() => onToggleTier(tier.key)}
                >
                  <i style={{ background: tier.color }} aria-hidden="true" />
                  <span>{tier.label}</span>
                  <b>{nf.format(count)}</b>
                  <small>({share.toFixed(1).replace(".", ",")}%)</small>
                </button>
              );
            })}
          </div>
          <div className="peta-pred-tier-actions">
            <button
              className="peta-link-btn"
              type="button"
              onClick={onFocusPriority}
              disabled={
                visibleTiers?.tinggi !== false &&
                visibleTiers?.sedang !== false &&
                visibleTiers?.rendah === false
              }
            >
              Fokus Tinggi &amp; Sedang
            </button>
            <button
              className="peta-link-btn"
              type="button"
              onClick={onShowAllTiers}
              disabled={allVisible}
            >
              Tampilkan semua tingkat
            </button>
          </div>
          {model ? (
            <p className="peta-pred-model">
              Model <span className="mono">{model}</span>
              {date ? ` · Prediksi ${fmtDate(date)}` : ""}
            </p>
          ) : null}
        </div>

        <details className="peta-pred-help" open>
          <summary>Cara membaca prediksi ini</summary>
          <ul>
            <li>
              <b>Same-day (D):</b> model <span className="mono">lgbm-temporal-29</span>{" "}
              memprediksi risiko hotspot pada hari D.
            </li>
            <li>
              <b>Risiko 3 hari (D–D+2):</b> model{" "}
              <span className="mono">lgbm-cell-risk-3d</span> memprediksi hotspot
              kuat/sedang pada D, D+1, atau D+2 — <b>termasuk hari D</b>, bukan
              early warning murni.
            </li>
            <li>
              <b>Skor 0–100%</b> adalah prioritas relatif model, bukan peluang
              atau kepastian kejadian.
            </li>
            <li>
              Jumlah sel berbeda karena model dan horizon berbeda. Klik tingkat
              risiko untuk menyaring marker di peta.
            </li>
            <li>
              Retrain model scar tertunda (F-06); data bersifat indikatif, bukan
              peringatan resmi.
            </li>
          </ul>
        </details>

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
              Belum ada prediksi untuk {horizonInfo.label}
              {date ? ` pada ${fmtDate(date)}` : ""}. Coba tanggal lain atau jenis
              prediksi lain.
            </p>
          </div>
        ) : null}

        {!loading && !error && topCells?.length ? (
          <div className="peta-pred-top">
            <div className="peta-pred-subhead">
              <span>Sel risiko tertinggi</span>
              <small>klik untuk fokus ke peta</small>
            </div>
            <div className="peta-pred-top-list">
              {topCells.map((cell, index) => {
                const score = Number(cell.risk_score);
                const tier = RISK_TIER_META[cell.risk_tier];
                const selected = cellKey(selectedCell) === cellKey(cell);
                return (
                  <button
                    key={cellKey(cell)}
                    type="button"
                    className={`peta-pred-top-item${selected ? " is-selected" : ""}`}
                    onClick={() => onSelectCell(cell)}
                  >
                    <span className="peta-pred-top-rank">{index + 1}</span>
                    <span className="peta-pred-top-name">
                      <b className="mono">{cell.cell_id}</b>
                      <small>{cell.province || "-"}</small>
                    </span>
                    <span className="peta-pred-top-score">
                      {Number.isFinite(score) ? nf1.format(score * 100) : "—"}%
                      <small>{tier?.label || "-"}</small>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}

        <div className="peta-field">
          <span>Overlay &amp; tampilan peta</span>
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

        <p className="peta-layer-note">
          Klik sel di peta untuk melihat detail skor, model, dan status prediksi.
          Warna mengikuti tingkat risiko; ukuran mengikuti skor.
        </p>
      </div>

      <p className="peta-note">
        Skor risiko adalah penilaian relatif model pada sel grid 0,25°, bukan
        kepastian kejadian. {compact.format(total)} sel diprediksi pada{" "}
        {horizonInfo.label}.
      </p>
    </aside>
  );
}
