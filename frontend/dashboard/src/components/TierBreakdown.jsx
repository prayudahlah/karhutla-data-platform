import { useState } from "react";
import { compact, decimal, nf, sum } from "../lib";
import { tipData } from "../chartTooltip";

const R = 70;
const CIRC = 2 * Math.PI * R;

const TIERS = [
  {
    key: "kuat",
    field: "hotspot_kuat",
    label: "Kuat",
    hint: "Berdekatan dengan bekas terbakar (selisih ≤ 3 hari)",
    color: "var(--tier-kuat)",
  },
  {
    key: "sedang",
    field: "hotspot_sedang",
    label: "Sedang",
    hint: "Selisih 4–7 hari dari bekas terbakar",
    color: "var(--tier-sedang)",
  },
  {
    key: "lemah",
    field: "hotspot_lemah",
    label: "Lemah",
    hint: "Selisih 8–14 hari dari bekas terbakar",
    color: "var(--tier-lemah)",
  },
  {
    key: "kandidat",
    field: "hotspot_kandidat",
    label: "Kandidat",
    hint: "Tanpa bekas terbakar atau selisih lebih dari 14 hari",
    color: "var(--tier-kandidat)",
  },
];

export default function TierBreakdown({ summary }) {
  const [active, setActive] = useState("");
  const values = TIERS.map((tier) => ({
    ...tier,
    value: sum(summary, tier.field),
  }));
  const total = values.reduce((acc, tier) => acc + tier.value, 0);

  const clearActive = (key, event) => {
    if (event?.pointerType === "touch") return;
    setActive((current) => (current === key ? "" : current));
  };

  let offset = 0;

  return (
    <article className="dash-panel span-4">
      <div className="dash-head">
        <h2 className="dash-title">Komposisi hotspot per tier</h2>
        <span className="dash-badge">
          {total ? `${compact.format(total)} hotspot` : "Tidak ada data"}
        </span>
      </div>

      {total ? (
        <>
          <div className={`donut-wrap tier-donut${active ? " has-active" : ""}`}>
            <svg
              className="donut-svg"
              viewBox="0 0 200 200"
              role="img"
              aria-label="Donut chart komposisi hotspot per tier"
            >
              <circle cx="100" cy="100" r={R} fill="none" stroke="var(--line-soft)" strokeWidth="22" />
              {values.map((tier) => {
                const share = (tier.value / total) * 100;
                const length = (tier.value / total) * CIRC;
                const dash = `${length} ${CIRC - length}`;
                const segment =
                  tier.value > 0 ? (
                    <circle
                      key={tier.key}
                      className={`donut-seg${active === tier.key ? " is-active" : ""}${
                        active && active !== tier.key ? " is-dim" : ""
                      }`}
                      cx="100"
                      cy="100"
                      r={R}
                      fill="none"
                      stroke={tier.color}
                      strokeWidth="22"
                      strokeDasharray={dash}
                      strokeDashoffset={-offset}
                      transform="rotate(-90 100 100)"
                      {...tipData({
                        kicker: "Komposisi hotspot per tier",
                        title: tier.label,
                        value: `${nf.format(tier.value)} hotspot (${decimal.format(share)}%)`,
                        sub: tier.hint,
                      })}
                      onPointerEnter={() => setActive(tier.key)}
                      onPointerLeave={(event) => clearActive(tier.key, event)}
                      onPointerDown={() => setActive(tier.key)}
                    />
                  ) : null;
                offset += length;
                return segment;
              })}
              <text
                x="100"
                y="97"
                textAnchor="middle"
                fontSize="18"
                fontWeight="700"
                fill="var(--text)"
              >
                {compact.format(total)}
              </text>
              <text x="100" y="114" textAnchor="middle" fontSize="10" fill="var(--label)">
                hotspot
              </text>
            </svg>

            <div className="donut-legend">
              {values.map((tier) => {
                const share = (tier.value / total) * 100;
                return (
                  <div
                    className={`donut-item${active === tier.key ? " is-active" : ""}`}
                    key={tier.key}
                    tabIndex={0}
                    {...tipData({
                      kicker: "Komposisi hotspot per tier",
                      title: tier.label,
                      value: `${nf.format(tier.value)} hotspot (${decimal.format(share)}%)`,
                      sub: tier.hint,
                    })}
                    onPointerEnter={() => setActive(tier.key)}
                    onPointerLeave={(event) => clearActive(tier.key, event)}
                    onPointerDown={() => setActive(tier.key)}
                    onFocus={() => setActive(tier.key)}
                    onBlur={() => setActive((current) => (current === tier.key ? "" : current))}
                  >
                    <i style={{ background: tier.color }} />
                    {tier.label}
                    <b>
                      {nf.format(tier.value)}
                      <small>({decimal.format(share)}%)</small>
                    </b>
                  </div>
                );
              })}
            </div>
          </div>

          <p className="panel-note">
            Kuat/sedang/lemah = jarak ke bekas terbakar ≤3/≤7/≤14 hari; kandidat = tanpa scar
            atau &gt;14 hari.
          </p>
        </>
      ) : (
        <p className="dash-empty">Belum ada data hotspot pada rentang ini.</p>
      )}
    </article>
  );
}
