import { useMemo, useState } from "react";
import { dateLong, decimal, nf, shortProvince, sum } from "../lib";
import { tipData } from "../chartTooltip";

// Batas kepulauan: Natural Earth 1:110m (domain publik), viewBox 640x320.
export const ISLAND_PATHS =
  "M365.5 284.0 L360.4 284.3 L344.6 273.3 L355.7 270.2 L362.0 275.0 L366.2 279.8 L365.5 284.0 Z" +
  "M410.0 282.4 L399.7 285.9 L398.3 284.0 L399.4 278.7 L404.5 269.0 L416.3 262.8 L417.5 265.9 L417.8 270.7 L410.0 282.4 Z" +
  "M331.8 250.2 L336.1 254.4 L343.5 253.1 L346.5 259.8 L332.6 263.0 L324.4 265.1 L317.9 265.0 L322.0 255.9 L328.6 255.8 L331.8 250.2 Z" +
  "M391.6 250.2 L389.9 258.9 L371.9 263.4 L356.0 261.5 L356.0 255.7 L365.5 252.4 L373.0 257.2 L380.9 256.0 L391.6 250.2 Z" +
  "M220.9 229.4 L243.8 231.0 L246.4 224.5 L268.6 232.1 L273.0 242.3 L290.9 245.2 L305.6 254.6 L291.9 260.6 L278.8 254.2 L267.9 254.6 L255.5 253.5 L244.3 250.6 L230.5 244.6 L221.7 243.1 L216.7 245.0 L194.9 238.5 L192.9 231.8 L181.9 230.6 L190.1 215.5 L204.6 216.5 L214.3 222.6 L219.2 223.8 L220.9 229.4 Z" +
  "M533.0 220.6 L526.8 231.3 L525.7 219.4 L527.8 213.8 L530.3 208.4 L533.0 213.0 L533.0 220.6 Z" +
  "M443.6 177.1 L439.1 182.4 L430.9 179.5 L428.5 172.7 L440.6 171.9 L443.6 177.1 Z" +
  "M482.1 171.4 L486.5 183.4 L476.4 176.9 L466.4 175.6 L459.6 176.6 L451.4 176.1 L454.2 167.4 L469.0 166.8 L482.1 171.4 Z" +
  "M526.0 140.7 L529.4 166.2 L541.8 175.7 L551.8 159.0 L565.5 149.4 L576.1 149.4 L586.3 154.9 L595.2 160.6 L608.0 163.6 L608.2 215.0 L608.4 266.3 L597.8 253.4 L585.7 250.2 L582.7 254.7 L567.6 255.2 L572.6 242.4 L580.2 238.0 L577.0 220.8 L571.3 207.6 L548.1 194.3 L538.3 192.9 L520.3 178.4 L516.8 186.0 L512.2 187.4 L509.5 181.6 L509.4 174.8 L500.3 167.1 L513.2 161.4 L521.7 161.7 L520.7 157.5 L503.2 157.5 L498.5 148.1 L487.8 145.2 L482.7 137.4 L498.8 133.6 L505.0 128.4 L524.2 134.9 L526.0 140.7 Z" +
  "M419.6 100.2 L410.0 115.8 L401.0 118.9 L389.5 115.8 L369.6 116.6 L359.1 118.8 L357.4 130.8 L368.1 144.8 L374.6 137.7 L396.9 132.3 L395.9 139.6 L390.7 137.3 L385.5 146.5 L375.0 152.6 L386.3 172.8 L384.1 178.2 L394.8 196.4 L394.7 206.8 L388.3 211.4 L383.7 205.9 L389.4 193.0 L377.7 199.1 L374.7 194.7 L376.3 188.6 L367.7 179.4 L368.5 164.0 L360.6 168.8 L361.6 187.2 L362.1 209.7 L354.5 212.0 L349.3 207.4 L352.8 192.9 L350.9 177.7 L345.9 177.6 L342.2 166.8 L347.1 156.4 L348.8 143.9 L354.8 120.2 L357.3 113.7 L367.5 101.9 L376.8 106.6 L391.9 108.8 L405.7 108.1 L417.5 96.7 L419.6 100.2 Z" +
  "M460.8 104.7 L460.2 118.5 L454.0 117.0 L452.2 126.6 L457.1 134.9 L453.8 136.8 L449.0 126.8 L445.4 106.6 L447.8 94.0 L451.8 88.3 L452.6 96.9 L459.7 98.3 L460.8 104.7 Z" +
  "M331.5 93.8 L344.9 108.4 L330.8 110.2 L326.8 121.0 L327.3 135.3 L315.8 146.0 L315.5 161.7 L310.9 185.8 L309.1 180.2 L295.5 187.3 L290.8 177.7 L282.2 176.8 L276.3 171.8 L262.1 177.4 L257.7 169.8 L249.9 170.7 L240.0 168.8 L238.2 147.7 L232.2 143.3 L226.5 129.8 L224.8 116.0 L226.2 101.4 L233.3 91.0 L235.3 101.5 L243.5 110.4 L251.2 107.2 L258.8 108.3 L265.8 100.4 L271.5 99.0 L282.8 103.4 L292.6 100.0 L298.7 78.1 L303.3 72.6 L307.5 54.7 L321.2 54.7 L331.6 57.4 L324.8 71.6 L333.6 86.5 L331.5 93.8 Z" +
  "M187.3 214.8 L174.1 215.2 L164.0 202.0 L148.7 189.1 L143.5 179.6 L134.5 166.7 L128.5 154.9 L119.4 132.8 L108.9 119.7 L105.4 106.1 L101.0 93.8 L90.2 83.9 L84.0 70.4 L75.0 61.6 L62.5 44.2 L61.5 36.2 L69.2 36.8 L87.7 39.9 L98.2 55.3 L107.5 66.0 L114.1 72.5 L125.4 89.5 L137.6 89.7 L147.6 100.5 L154.5 113.7 L163.7 120.9 L158.9 133.8 L165.7 139.3 L170.0 139.7 L172.0 150.7 L176.2 159.5 L185.0 160.9 L190.8 170.9 L187.8 190.5 L187.3 214.8 Z";

export function project(lat, lon) {
  return [46 + ((Number(lon) - 94) / 48) * 574, 28 + ((6 - Number(lat)) / 17) * 268];
}

function tierColor(cell) {
  if (Number(cell.hotspot_kuat) > 0) return "var(--tier-kuat)";
  if (Number(cell.hotspot_sedang) > 0) return "var(--tier-sedang)";
  if (Number(cell.hotspot_lemah) > 0) return "var(--tier-lemah)";
  return "var(--tier-kandidat)";
}

function rangeLabel(start, end) {
  if (!start || !end) return "—";
  return start === end ? dateLong(end) : `${dateLong(start)} – ${dateLong(end)}`;
}

export default function MapPanel({ cells, summary, start, end }) {
  const total = sum(summary, "hotspot_count");
  const top = useMemo(
    () => [...summary].sort((a, b) => b.hotspot_count - a.hotspot_count)[0],
    [summary],
  );
  const [focus, setFocus] = useState(null);

  const active = focus || top;
  const focusShare = active && total ? (active.hotspot_count / total) * 100 : 0;

  const maxCount = Math.max(1, ...cells.map((c) => Number(c.hotspot_count) || 0));
  const radius = (count) => Math.min(7, Math.max(1.6, 1.4 + Math.sqrt(count) * 0.42));

  const topCells = useMemo(
    () =>
      [...cells]
        .sort((a, b) => Number(b.hotspot_count) - Number(a.hotspot_count))
        .slice(0, 6),
    [cells],
  );

  return (
    <article className="dash-panel span-6 dash-map-panel">
      <div className="dash-head">
        <h2 className="dash-title">Peta sebaran hotspot</h2>
        <span className="dash-badge">{rangeLabel(start, end)}</span>
      </div>

      <div className="map-frame">
        <svg
          viewBox="-30 0 700 320"
          preserveAspectRatio="xMidYMid slice"
          role="img"
          aria-label="Peta sebaran sel hotspot"
        >
          <defs>
            <pattern id="mapGrid" width="26" height="26" patternUnits="userSpaceOnUse">
              <path d="M 26 0 L 0 0 0 26" fill="none" stroke="var(--line-soft)" strokeWidth="1" />
            </pattern>
          </defs>
          <rect x="-30" width="700" height="320" fill="url(#mapGrid)" />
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

          {topCells.map((cell) => {
            const [x, y] = project(cell.cell_lat, cell.cell_lon);
            return (
              <circle
                key={`glow-${cell.cell_id}`}
                cx={x}
                cy={y}
                r={radius(Number(cell.hotspot_count)) + 4}
                fill={tierColor(cell)}
                opacity=".13"
              />
            );
          })}

          {cells.map((cell) => {
            const count = Number(cell.hotspot_count) || 0;
            const [x, y] = project(cell.cell_lat, cell.cell_lon);
            if (x < 8 || x > 632 || y < 8 || y > 312) return null;
            const opacity = 0.3 + 0.55 * (count / maxCount);
            const share = total ? (count / total) * 100 : 0;
            const isFocus = active && active.cell_id === cell.cell_id;
            return (
              <circle
                key={cell.cell_id}
                className={`map-dot${isFocus ? " is-focus" : ""}`}
                cx={x}
                cy={y}
                r={radius(count)}
                fill={tierColor(cell)}
                opacity={opacity}
                {...tipData({
                  kicker: `Sel grid ${cell.cell_id}`,
                  title: cell.province || "—",
                  value: `${nf.format(count)} hotspot · ${decimal.format(share)}% dari total`,
                  sub: `Kuat ${nf.format(Number(cell.hotspot_kuat) || 0)} · Sedang ${nf.format(
                    Number(cell.hotspot_sedang) || 0,
                  )} · Lemah ${nf.format(Number(cell.hotspot_lemah) || 0)} · Kandidat ${nf.format(
                    Number(cell.hotspot_kandidat) || 0,
                  )}`,
                })}
                onPointerEnter={() => setFocus(cell)}
                onPointerLeave={() => setFocus(null)}
                onClick={() => setFocus(cell)}
              />
            );
          })}

          {!cells.length && (
            <text x="320" y="168" textAnchor="middle" fill="var(--label)" fontSize="13">
              Tidak ada sel pada tanggal ini.
            </text>
          )}
        </svg>

        <div className="map-chips">
          <span className="map-chip">
            <b>{summary.length}</b> provinsi
          </span>
          <span className="map-chip">
            <b>{nf.format(cells.length)}</b> sel
          </span>
          <span className="map-chip">
            <b>{top ? shortProvince(top.province) : "—"}</b>
            <span>{top && total ? `${decimal.format((top.hotspot_count / total) * 100)}%` : ""}</span>
          </span>
        </div>

        <div className="map-focus">
          <div className="focus-kicker">Fokus provinsi</div>
          <div className="focus-name">{active ? active.province : "—"}</div>
          <div className="focus-stats">
            <div>
              <b>{active ? nf.format(Math.round(active.hotspot_count)) : "—"}</b>
              <span>hotspot</span>
            </div>
            <div>
              <b>{active && total ? `${decimal.format(focusShare)}%` : "—"}</b>
              <span>dari total</span>
            </div>
          </div>
        </div>

        <div className="map-legend">
          <span><i style={{ background: "var(--tier-kuat)" }} />Kuat</span>
          <span><i style={{ background: "var(--tier-sedang)" }} />Sedang</span>
          <span><i style={{ background: "var(--tier-lemah)" }} />Lemah</span>
          <span><i style={{ background: "var(--tier-kandidat)" }} />Kandidat</span>
        </div>
      </div>

      <p className="panel-note">Natural Earth · {nf.format(cells.length)} sel pada rentang terpilih.</p>
    </article>
  );
}
