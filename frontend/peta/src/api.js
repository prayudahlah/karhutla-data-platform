export const DEFAULT_RANGE = { start: "2026-09-01", end: "2026-09-30" };

export const nf = new Intl.NumberFormat("id-ID");
export const compact = new Intl.NumberFormat("id-ID", {
  notation: "compact",
  maximumFractionDigits: 1,
});

export async function getJson(url) {
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

export function fmtDate(value) {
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

export function readInitialState() {
  const query = new URLSearchParams(window.location.search);
  return {
    start: query.get("start") || DEFAULT_RANGE.start,
    end: query.get("end") || DEFAULT_RANGE.end,
    province: query.get("province") || "",
  };
}

export function writeState({ start, end, province }) {
  const query = new URLSearchParams();
  query.set("start", start);
  query.set("end", end);
  if (province) query.set("province", province);
  window.history.replaceState(null, "", `?${query.toString()}`);
}
