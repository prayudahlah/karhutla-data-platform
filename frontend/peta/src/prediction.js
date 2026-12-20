export const HORIZONS = [
  { value: 0, label: "H+0", hint: "H+0 = hari yang sama dengan tanggal prediksi" },
  { value: 1, label: "H+1", hint: "H+1 = 1 hari setelah tanggal prediksi" },
  { value: 2, label: "H+2", hint: "H+2 = 2 hari setelah tanggal prediksi" },
];

export const RISK_TIERS = [
  { key: "tinggi", label: "Tinggi", color: "#ff5a2b", hint: "Prioritas utama model" },
  { key: "sedang", label: "Sedang", color: "#ffb02e", hint: "Perlu diwaspadai" },
  { key: "rendah", label: "Rendah", color: "#4f9c75", hint: "Prioritas bawah" },
];

export const RISK_TIER_META = Object.fromEntries(
  RISK_TIERS.map((tier) => [tier.key, tier]),
);
