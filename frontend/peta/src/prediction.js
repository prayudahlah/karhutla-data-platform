export const HORIZONS = [
  {
    value: 0,
    label: "Same-day (D)",
    shortLabel: "Same-day (D)",
    hint: "Model lgbm-temporal-29: risiko hotspot pada hari D.",
  },
  {
    value: 2,
    label: "Risiko 3 hari",
    shortLabel: "D–D+2",
    hint: "D–D+2: risiko hotspot kuat/sedang pada D, D+1, atau D+2 — termasuk hari D, bukan early warning murni.",
  },
];

export function horizonMeta(value) {
  return HORIZONS.find((item) => item.value === Number(value)) || HORIZONS[0];
}

export const RISK_TIERS = [
  { key: "tinggi", label: "Tinggi", color: "#ff4d2e", hint: "Prioritas utama model" },
  { key: "sedang", label: "Sedang", color: "#ffb02e", hint: "Perlu diwaspadai" },
  { key: "rendah", label: "Rendah", color: "#34d399", hint: "Prioritas bawah" },
];

export const RISK_TIER_META = Object.fromEntries(
  RISK_TIERS.map((tier) => [tier.key, tier]),
);
