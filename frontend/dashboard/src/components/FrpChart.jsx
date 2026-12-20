import { useState } from "react";
import { compact, dateLong, decimal, nf } from "../lib";
import { tipData } from "../chartTooltip";

const W = 440;
const H = 220;
const PAD = { l: 60, r: 20, t: 18, b: 30 };

export default function FrpChart({ daily }) {
  const [hoverIndex, setHoverIndex] = useState(null);
  const rows = daily.filter((row) => row.date);
  const max = Math.max(1, ...rows.map((row) => Number(row.frp_sum) || 0));
  const innerW = W - PAD.l - PAD.r;
  const innerH = H - PAD.t - PAD.b;
  const x = (i) => PAD.l + (rows.length === 1 ? innerW / 2 : (i / (rows.length - 1)) * innerW);
  const y = (value) => PAD.t + innerH - (value / max) * innerH;

  let peakIndex = 0;
  rows.forEach((row, i) => {
    if (Number(row.frp_sum) > Number(rows[peakIndex]?.frp_sum || 0)) peakIndex = i;
  });
  const peak = rows[peakIndex];

  const activeIndex = hoverIndex != null && rows[hoverIndex] ? hoverIndex : null;
  const activeRow = activeIndex != null ? rows[activeIndex] : null;

  const line = rows
    .map((row, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)} ${y(Number(row.frp_sum) || 0).toFixed(1)}`)
    .join(" ");
  const area = rows.length
    ? `${line} L${x(rows.length - 1).toFixed(1)} ${(PAD.t + innerH).toFixed(1)} L${x(0).toFixed(1)} ${(PAD.t + innerH).toFixed(1)} Z`
    : "";

  return (
    <article className="dash-panel span-4">
      <div className="dash-head">
        <h2 className="dash-title">FRP harian (MW)</h2>
        <span className="dash-badge">
          {peak ? `${compact.format(peak.frp_sum)} · ${dateLong(peak.date)}` : "—"}
        </span>
      </div>

      <div className="chart-frame frp">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Grafik tren FRP harian">
          <defs>
            <linearGradient id="frpFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--gold)" stopOpacity=".28" />
              <stop offset="100%" stopColor="var(--gold)" stopOpacity="0" />
            </linearGradient>
          </defs>

          {[0, 0.5, 1].map((fraction) => {
            const gy = PAD.t + innerH - fraction * innerH;
            return (
              <g key={fraction}>
                <line x1={PAD.l} x2={W - PAD.r} y1={gy} y2={gy} stroke="var(--line)" strokeWidth="1" opacity=".6" />
                <text x={PAD.l - 8} y={gy + 3.5} textAnchor="end" fontSize="11" fill="var(--label)">
                  {compact.format(max * fraction)}
                </text>
              </g>
            );
          })}

          {rows.length > 0 && (
            <>
              <path d={area} fill="url(#frpFill)" />
              <path d={line} fill="none" stroke="var(--gold)" strokeWidth="2" strokeLinejoin="round" />
              <circle
                cx={x(peakIndex)}
                cy={y(Number(peak.frp_sum) || 0)}
                r="3.4"
                fill="var(--gold)"
                stroke="var(--panel)"
                strokeWidth="1.5"
              />
              {activeIndex != null && activeRow && (
                <g pointerEvents="none" aria-hidden="true">
                  <line
                    x1={x(activeIndex)}
                    x2={x(activeIndex)}
                    y1={PAD.t}
                    y2={PAD.t + innerH}
                    stroke="var(--gold)"
                    strokeWidth="1"
                    strokeDasharray="3 4"
                    opacity=".75"
                  />
                  <circle
                    className="chart-hover-dot"
                    cx={x(activeIndex)}
                    cy={y(Number(activeRow.frp_sum) || 0)}
                    r="4.6"
                    fill="var(--gold)"
                    stroke="var(--panel)"
                    strokeWidth="2"
                  />
                </g>
              )}
            </>
          )}

          {rows.length > 0 &&
            [...new Set([0, Math.floor((rows.length - 1) / 2), rows.length - 1])].map((i) => (
              <text key={`x-${i}`} x={x(i)} y={H - 10} textAnchor="middle" fontSize="11" fill="var(--label)">
                {dateLong(rows[i].date).replace(/ \d{4}$/, "")}
              </text>
            ))}

          {rows.length > 0 &&
            rows.map((row, i) => (
              <circle
                key={`frp-hit-${row.date || i}`}
                cx={x(i)}
                cy={y(Number(row.frp_sum) || 0)}
                r="10"
                fill="transparent"
                pointerEvents="all"
                {...tipData({
                  kicker: "FRP harian",
                  title: dateLong(row.date),
                  value: `${decimal.format(Number(row.frp_sum) || 0)} MW`,
                  sub: `Hotspot harian ${nf.format(Number(row.hotspot_count) || 0)} · energi radiasi api`,
                })}
                onPointerEnter={() => setHoverIndex(i)}
                onPointerLeave={(event) => {
                  if (event.pointerType === "touch") return;
                  setHoverIndex((current) => (current === i ? null : current));
                }}
                onPointerDown={() => setHoverIndex(i)}
              />
            ))}

          {!rows.length && (
            <text x={W / 2} y={H / 2} textAnchor="middle" fill="var(--label)" fontSize="13">
              Tidak ada data.
            </text>
          )}
        </svg>
      </div>

      <div className="chart-legend">
        <span><i className="frp" />FRP</span>
        <span>MW · harian</span>
      </div>
    </article>
  );
}
