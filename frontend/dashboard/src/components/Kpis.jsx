import { compact, decimal, monthLong, nf, sum } from "../lib";

function Spark({ daily }) {
  if (!daily.length) return null;
  const max = Math.max(1, ...daily.map((row) => Number(row.hotspot_count) || 0));
  const path = daily
    .map((row, i) => {
      const x = (i / Math.max(1, daily.length - 1)) * 120;
      const y = 28 - ((Number(row.hotspot_count) || 0) / max) * 24;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg className="kpi-spark" viewBox="0 0 120 30" aria-hidden="true">
      <path d={path} fill="none" stroke="var(--amber)" strokeWidth="1.6" opacity=".8" />
    </svg>
  );
}

export default function Kpis({ summary, daily, monthly, start, end }) {
  const total = sum(summary, "hotspot_count");
  const kuat = sum(summary, "hotspot_kuat");
  const sedang = sum(summary, "hotspot_sedang");
  const lemah = sum(summary, "hotspot_lemah");
  const kandidat = sum(summary, "hotspot_kandidat");
  const frp = sum(summary, "frp_sum");
  const frpMax = Math.max(0, ...summary.map((row) => Number(row.frp_max) || 0));
  const active = sum(summary, "active_cell_days");

  const startMonth = start.slice(0, 7);
  const endMonth = end.slice(0, 7);
  const scarRows = monthly.filter(
    (row) => row.burn_month >= startMonth && row.burn_month <= endMonth,
  );
  const scar = sum(scarRows, "scar_area_km2");
  const scarPixels = sum(scarRows, "scar_pixels");

  const tierTotal = kuat + sedang + lemah + kandidat;

  return (
    <div className="tab-kpis">
      <div className="tab-kpi accent">
        <span className="kicker">Total hotspot</span>
        <b>{nf.format(total)}</b>
        <span>{monthLong(end.slice(0, 7))}</span>
        <Spark daily={daily} />
        <div className="kpi-tier" aria-hidden="true">
          {tierTotal > 0 && (
            <>
              <i style={{ width: `${(kuat / tierTotal) * 100}%`, background: "var(--tier-kuat)" }} />
              <i style={{ width: `${(sedang / tierTotal) * 100}%`, background: "var(--tier-sedang)" }} />
              <i style={{ width: `${(lemah / tierTotal) * 100}%`, background: "var(--tier-lemah)" }} />
              <i style={{ width: `${(kandidat / tierTotal) * 100}%`, background: "var(--tier-kandidat)" }} />
            </>
          )}
        </div>
      </div>

      <div className="tab-kpi">
        <span className="kicker">Hotspot kuat</span>
        <b>{nf.format(kuat)}</b>
        <span>{total ? `${decimal.format((kuat / total) * 100)}% dari total hotspot` : "—"}</span>
      </div>

      <div className="tab-kpi">
        <span className="kicker">FRP total</span>
        <b>{compact.format(frp)}</b>
        <span>Σ MW · maks provinsi {decimal.format(frpMax)} MW</span>
      </div>

      <div className="tab-kpi">
        <span className="kicker">Luas terbakar</span>
        <b>{nf.format(Math.round(scar))}</b>
        <span>km² · {nf.format(scarPixels)} piksel · {monthLong(endMonth)}</span>
      </div>

      <div className="tab-kpi">
        <span className="kicker">Sel aktif</span>
        <b>{nf.format(active)}</b>
        <span>sel-hari · grid 0,25°</span>
      </div>
    </div>
  );
}
