export const nf = new Intl.NumberFormat("id-ID");
export const decimal = new Intl.NumberFormat("id-ID", {
  maximumFractionDigits: 1,
});
export const compact = new Intl.NumberFormat("id-ID", {
  notation: "compact",
  maximumFractionDigits: 1,
});

export async function getJson(url) {
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

export function dateLong(value) {
  if (!value) return "—";
  const d = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString("id-ID", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function monthLong(value) {
  if (!value) return "—";
  const d = new Date(`${value}-01T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString("id-ID", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function monthSpan(values) {
  const months = [...new Set((values || []).filter(Boolean))].sort();
  if (!months.length) return "";
  if (months.length === 1) return monthLong(months[0]);
  return `${monthLong(months[0])} \u2013 ${monthLong(months[months.length - 1])}`;
}

export function sum(rows, key) {
  return (rows || []).reduce((acc, row) => acc + (Number(row[key]) || 0), 0);
}

export function dateRange(start, end) {
  const out = [];
  if (!start || !end) return out;
  const cursor = new Date(`${start}T00:00:00Z`);
  const last = new Date(`${end}T00:00:00Z`);
  while (cursor <= last) {
    out.push(cursor.toISOString().slice(0, 10));
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  return out;
}

export function shiftDays(value, days) {
  const d = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return value;
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export function niceStep(value) {
  if (!Number.isFinite(value) || value <= 0) return 1;
  const exponent = Math.floor(Math.log10(value));
  const fraction = value / 10 ** exponent;
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10;
  return nice * 10 ** exponent;
}

export function shortProvince(name) {
  const map = {
    "Kalimantan Barat": "Kalbar",
    "Kalimantan Tengah": "Kalteng",
    "Kalimantan Selatan": "Kalsel",
    "Kalimantan Timur": "Kaltim",
    "Kalimantan Utara": "Kaltara",
    "Sumatera Barat": "Sumbar",
    "Sumatera Selatan": "Sumsel",
    "Sumatera Utara": "Sumut",
    "Nusa Tenggara Barat": "NTB",
    "Nusa Tenggara Timur": "NTT",
    "Kepulauan Bangka Belitung": "Babel",
    "Kepulauan Riau": "Kepri",
    "DI Yogyakarta": "DIY",
    "DKI Jakarta": "DKI",
    "Papua Barat Daya": "PBD",
    "Papua Pegunungan": "Pegunungan",
    "Papua Selatan": "Papua Sel.",
  };
  return map[name] || name;
}
