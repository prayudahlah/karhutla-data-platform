export const nf = new Intl.NumberFormat("id-ID");
export const nf1 = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 });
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

export function shiftDays(value, days) {
  const d = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return value;
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export function readInitialState() {
  const query = new URLSearchParams(window.location.search);
  const mode = query.get("mode") === "prediksi" ? "prediksi" : "analitik";
  const horizonRaw = query.get("horizon");
  const horizon = horizonRaw === "0" ? 0 : 2;
  return {
    start: query.get("start") || "",
    end: query.get("end") || "",
    province: query.get("province") || "",
    mode,
    predDate: query.get("pred_date") || "",
    horizon,
    embed: query.get("embed") === "1",
  };
}

export function writeState({
  start,
  end,
  province,
  mode,
  predDate,
  horizon,
  embed,
}) {
  const query = new URLSearchParams();
  if (embed) query.set("embed", "1");
  if (start) query.set("start", start);
  if (end) query.set("end", end);
  if (province) query.set("province", province);
  if (mode) query.set("mode", mode);
  if (predDate) query.set("pred_date", predDate);
  if (mode === "prediksi") query.set("horizon", String(horizon ?? 0));
  const queryString = query.toString();
  window.history.replaceState(
    null,
    "",
    `${window.location.pathname}${queryString ? `?${queryString}` : ""}`,
  );
}
