import { compact, decimal, monthLong, monthSpan, nf, sum } from "../lib";
import { tipData } from "../chartTooltip";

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

function daysBetween(earlier, later) {
  const a = new Date(`${earlier}T00:00:00Z`);
  const b = new Date(`${later}T00:00:00Z`);
  if (Number.isNaN(a.getTime()) || Number.isNaN(b.getTime())) return null;
  return Math.round((b - a) / 86400000);
}

function dayOverDay(daily, field, decimals = 0) {
  if (!daily || daily.length < 2) return null;
  const last = daily[daily.length - 1];
  const prev = daily[daily.length - 2];
  const diff = (Number(last[field]) || 0) - (Number(prev[field]) || 0);
  const gap = daysBetween(prev.date, last.date);
  const when = gap === 1 ? "vs hari sebelumnya" : `vs ${prev.date || "data sebelumnya"}`;
  const shortWhen = gap === 1 ? "vs kemarin" : `vs ${prev.date || "sebelumnya"}`;
  const arrow = diff > 0 ? "▲" : diff < 0 ? "▼" : "▬";
  const tone = diff > 0 ? "up" : diff < 0 ? "down" : "flat";
  const magnitude =
    decimals > 0
      ? decimal.format(Math.abs(diff))
      : Math.abs(diff) >= 10
        ? nf.format(Math.round(Math.abs(diff)))
        : decimal.format(Math.abs(diff));
  return {
    tone,
    arrow,
    when,
    shortWhen,
    signed:
      diff === 0
        ? "0"
        : `${diff > 0 ? "+" : "−"}${magnitude}`,
  };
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
  const hasScar = scarRows.length > 0;
  const scarMonths = [...new Set(scarRows.map((row) => row.burn_month).filter(Boolean))];
  const availableScarMonths = [
    ...new Set(monthly.map((row) => row.burn_month).filter(Boolean)),
  ];
  const scarPeriodLabel = monthSpan(scarMonths);
  const availableScarLabel = monthSpan(availableScarMonths);
  const latestScarMonth = availableScarMonths.reduce(
    (acc, month) => (month > acc ? month : acc),
    "",
  );

  const tierTotal = kuat + sedang + lemah + kandidat;

  const hotspotDelta = dayOverDay(daily, "hotspot_count");
  const frpDelta = dayOverDay(daily, "frp_sum", 1);

  const totalTip = tipData({
    kicker: "Ringkasan periode",
    title: monthLong(end.slice(0, 7)),
    value: `${nf.format(total)} hotspot`,
    sub: [
      hotspotDelta
        ? `Perubahan ${hotspotDelta.arrow} ${hotspotDelta.signed} ${hotspotDelta.when}`
        : null,
      tierTotal > 0
        ? `Kuat ${nf.format(kuat)} · Sedang ${nf.format(sedang)} · Lemah ${nf.format(lemah)} · Kandidat ${nf.format(kandidat)}`
        : null,
    ]
      .filter(Boolean)
      .join(" · "),
  });

  const kuatTip = tipData({
    kicker: "Tingkat bukti",
    title: "Hotspot kuat",
    value: total ? `${decimal.format((kuat / total) * 100)}% dari total` : `${nf.format(kuat)} hotspot`,
    sub: total
      ? `${nf.format(kuat)} dari ${nf.format(total)} hotspot pada rentang ini`
      : "Belum ada hotspot pada rentang ini",
  });

  const frpTip = tipData({
    kicker: "Intensitas api",
    title: "FRP total",
    value: `${decimal.format(frp)} MW`,
    sub: [
      frpMax > 0 ? `Maks provinsi ${decimal.format(frpMax)} MW` : null,
      frpDelta ? `${frpDelta.arrow} ${frpDelta.signed} MW ${frpDelta.when}` : null,
    ]
      .filter(Boolean)
      .join(" · "),
  });

  const scarTip = tipData({
    kicker: "Bekas terbakar · MCD64A1 bulanan",
    title: "Luas terbakar MCD64A1",
    value: hasScar ? `${nf.format(Math.round(scar))} km²` : "Belum tersedia",
    sub: hasScar
      ? `${nf.format(Math.round(scarPixels))} piksel · ${scarPeriodLabel} · data bulanan (bulan penuh)`
      : `Belum ada data MCD64A1 untuk bulan dalam rentang ini. Tersedia: ${
          availableScarLabel || "belum ada"
        }.`,
  });

  const activeTip = tipData({
    kicker: "Aktivitas grid",
    title: "Sel aktif",
    value: `${nf.format(active)} sel-hari`,
    sub: "Jumlah sel-hari aktif pada grid 0,25° dalam rentang ini",
  });

  return (
    <div className="tab-kpis">
      <div className="tab-kpi accent" tabIndex={0} {...totalTip}>
        <span className="kicker">Total hotspot</span>
        <b>{nf.format(total)}</b>
        <span className="kpi-sub">
          {monthLong(end.slice(0, 7))}
          {hotspotDelta && (
            <>
              {" · "}
              <em className={`kpi-delta ${hotspotDelta.tone}`}>
                {hotspotDelta.arrow} {hotspotDelta.signed}
              </em>{" "}
              {hotspotDelta.when}
            </>
          )}
        </span>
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

      <div className="tab-kpi simple" tabIndex={0} {...kuatTip}>
        <span className="kicker">Hotspot kuat</span>
        <b>{nf.format(kuat)}</b>
      </div>

      <div className="tab-kpi simple" tabIndex={0} {...frpTip}>
        <span className="kicker">FRP total</span>
        <b>{compact.format(frp)}</b>
      </div>

      <div
        className={`tab-kpi simple scar-kpi${hasScar ? "" : " is-empty"}`}
        tabIndex={0}
        {...scarTip}
      >
        <span className="kicker">Luas terbakar (MCD64A1)</span>
        <b className={hasScar ? "" : "kpi-unavailable"}>
          {hasScar ? nf.format(Math.round(scar)) : "Belum tersedia"}
        </b>
        <span className="kpi-sub scar-kpi-sub">
          {hasScar
            ? `${scarPeriodLabel} · ${nf.format(Math.round(scarPixels))} piksel`
            : `Tersedia: ${availableScarLabel || "belum ada"}`}
        </span>
      </div>

      <div className="tab-kpi simple" tabIndex={0} {...activeTip}>
        <span className="kicker">Sel aktif</span>
        <b>{nf.format(active)}</b>
      </div>
    </div>
  );
}
