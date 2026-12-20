import { useMemo } from "react";
import { compact, decimal, nf } from "../lib";
import { tipData } from "../chartTooltip";

export default function FrpRanking({ summary }) {
  const model = useMemo(() => {
    const rows = (summary || [])
      .map((row) => ({
        province: row.province,
        value: Number(row.frp_sum) || 0,
      }))
      .filter((row) => row.province && row.value > 0);
    const total = rows.reduce((acc, row) => acc + row.value, 0);
    const sorted = [...rows]
      .sort((a, b) => b.value - a.value || a.province.localeCompare(b.province))
      .map((row) => ({
        ...row,
        share: total ? (row.value / total) * 100 : 0,
      }));
    return { top: sorted.slice(0, 8), totalCount: sorted.length, total };
  }, [summary]);

  const largest = Math.max(1, ...model.top.map((row) => row.value));

  return (
    <article className="dash-panel span-4">
      <div className="dash-head">
        <h2 className="dash-title">Provinsi dengan FRP tertinggi</h2>
        <span className="dash-badge">
          {model.totalCount ? `Top 8 dari ${model.totalCount} provinsi` : "Tidak ada data"}
        </span>
      </div>

      {model.top.length ? (
        <>
          <div className="rank-list">
            {model.top.map((row, index) => (
              <div
                className="rank-row"
                key={row.province}
                tabIndex={0}
                {...tipData({
                  kicker: "FRP provinsi",
                  title: row.province,
                  value: `${decimal.format(row.value)} MW`,
                  sub: `${decimal.format(row.share)}% dari total · peringkat ${index + 1} dari ${model.totalCount}`,
                })}
              >
                <span className="rank-no">{String(index + 1).padStart(2, "0")}</span>
                <span className="rank-name">{row.province}</span>
                <span className="rank-val">
                  {compact.format(row.value)}
                  <small>
                    MW · {decimal.format(row.share)}%
                  </small>
                </span>
                <span className="rank-track gold">
                  <i style={{ width: `${Math.max(1.5, (row.value / largest) * 100).toFixed(1)}%` }} />
                </span>
              </div>
            ))}
          </div>
          <p className="panel-note">
            FRP (Fire Radiative Power) = energi panas api dalam MW; makin tinggi makin intens.
            Persen = porsi dari total {compact.format(model.total)} MW.
          </p>
        </>
      ) : (
        <p className="dash-empty">Belum ada data FRP pada rentang ini.</p>
      )}
    </article>
  );
}
