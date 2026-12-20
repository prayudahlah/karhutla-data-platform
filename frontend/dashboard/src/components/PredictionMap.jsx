import { useMemo, useState } from "react";
import { dateLong, decimal, nf } from "../lib";
import { tipData } from "../chartTooltip";
import { ISLAND_PATHS, project } from "./MapPanel";

const TIERS = [
  { key: "tinggi", label: "Tinggi", color: "var(--ember)" },
  { key: "sedang", label: "Sedang", color: "var(--gold)" },
  { key: "rendah", label: "Rendah", color: "var(--green)" },
];

const TIER_META = Object.fromEntries(TIERS.map((tier) => [tier.key, tier]));

export default function PredictionMap({ rows, horizon }) {
  const [focusId, setFocusId] = useState(null);

  const points = useMemo(
    () =>
      (rows || [])
        .map((row) => ({
          ...row,
          score: Number(row.risk_score) || 0,
          lat: Number(row.cell_lat),
          lon: Number(row.cell_lon),
        }))
        .filter(
          (row) =>
            TIER_META[row.risk_tier] &&
            Number.isFinite(row.lat) &&
            Number.isFinite(row.lon),
        ),
    [rows],
  );

  const topCell = useMemo(
    () =>
      points.reduce(
        (acc, row) => (!acc || row.score > acc.score ? row : acc),
        null,
      ),
    [points],
  );

  const active = points.find((row) => row.cell_id === focusId) || topCell;

  return (
    <article className="dash-panel span-7 pred-map-panel">
      <div className="dash-head">
        <h2 className="dash-title">Peta sebaran risiko prediksi</h2>
        <span className="dash-badge">
          {points.length ? `${nf.format(points.length)} sel · H+${horizon}` : "Tidak ada data"}
        </span>
      </div>

      <div className="map-frame pred-map-frame">
        <svg
          viewBox="-30 0 700 320"
          preserveAspectRatio="xMidYMid slice"
          role="img"
          aria-label="Peta sebaran sel dengan tingkat risiko prediksi"
        >
          <defs>
            <pattern id="predMapGrid" width="26" height="26" patternUnits="userSpaceOnUse">
              <path d="M 26 0 L 0 0 0 26" fill="none" stroke="var(--line-soft)" strokeWidth="1" />
            </pattern>
          </defs>
          <rect x="-30" width="700" height="320" fill="url(#predMapGrid)" />
          <g fill="var(--panel)" stroke="var(--line)" strokeWidth="1.3" strokeLinejoin="round">
            <path fillRule="evenodd" d={ISLAND_PATHS} />
          </g>
          <g
            fill="var(--label)"
            fontSize="9.5"
            fontWeight="600"
            letterSpacing="1.2"
            textAnchor="middle"
            opacity=".8"
          >
            <text x="95" y="223">SUMATERA</text>
            <text x="338" y="206">KALIMANTAN</text>
            <text x="440" y="218">SULAWESI</text>
            <text x="568" y="216">PAPUA</text>
          </g>

          {points.map((cell) => {
            const [x, y] = project(cell.lat, cell.lon);
            if (x < 8 || x > 632 || y < 8 || y > 312) return null;
            const meta = TIER_META[cell.risk_tier];
            const radius = 1.7 + cell.score * 4.6;
            const selected = active && active.cell_id === cell.cell_id;
            return (
              <circle
                key={`${cell.cell_id}-${cell.date || ""}-${cell.horizon_days ?? ""}`}
                className={`map-dot pred-map-dot${selected ? " is-focus" : ""}`}
                cx={x}
                cy={y}
                r={radius}
                fill={meta.color}
                fillOpacity={0.35 + cell.score * 0.55}
                stroke={selected ? "var(--text)" : meta.color}
                strokeWidth={selected ? 1.4 : 0.8}
                {...tipData({
                  kicker: `Peta risiko prediksi · H+${cell.horizon_days ?? horizon}`,
                  title: cell.province || "—",
                  value: `Risiko ${decimal.format(cell.score * 100)}% (${meta.label})`,
                  sub: `Sel ${cell.cell_id}${cell.date ? ` · ${dateLong(cell.date)}` : ""}`,
                })}
                onPointerEnter={() => setFocusId(cell.cell_id)}
                onPointerLeave={() => setFocusId(null)}
                onClick={() => setFocusId(cell.cell_id)}
              />
            );
          })}

          {!points.length && (
            <text x="320" y="168" textAnchor="middle" fill="var(--label)" fontSize="13">
              Koordinat sel prediksi belum tersedia.
            </text>
          )}
        </svg>

        <div className="map-focus">
          <div className="focus-kicker">Sel terpilih</div>
          <div className="focus-name">{active ? active.province || "—" : "—"}</div>
          <div className="focus-stats">
            <div>
              <b>{active ? `${decimal.format(active.score * 100)}%` : "—"}</b>
              <span>skor risiko</span>
            </div>
            <div>
              <b>{active ? TIER_META[active.risk_tier]?.label || "—" : "—"}</b>
              <span>{active ? active.cell_id : "sel"}</span>
            </div>
          </div>
        </div>

        <div className="map-legend">
          {TIERS.map((tier) => (
            <span key={tier.key}>
              <i style={{ background: tier.color }} />
              {tier.label}
            </span>
          ))}
        </div>
      </div>

      <p className="panel-note">
        {points.length
          ? "Titik = sel grid yang diprediksi model; warna mengikuti tingkat risiko dan ukuran mengikuti skor risiko. Arahkan kursor ke titik untuk melihat rincian."
          : "Belum ada sel dengan koordinat yang bisa digambarkan pada peta."}
      </p>
    </article>
  );
}
