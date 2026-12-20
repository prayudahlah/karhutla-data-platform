// Kategori indikatif untuk marker peta. Ambang PM2.5 mengikuti batas kategori
// ISPU 24 jam yang lazim dipakai; UI tetap melabelinya indikatif, bukan ISPU/AQI
// resmi karena belum menghitung sub-indeks seluruh polutan.
export const AIR_LEVELS = [
  { key: "baik", label: "Baik", range: "≤ 15,5", max: 15.5, color: "#2f8f6a", text: "#ffffff" },
  { key: "sedang", label: "Sedang", range: "15,6–55,4", max: 55.4, color: "#f4c542", text: "#2a1c00" },
  { key: "tidak_sehat", label: "Tidak Sehat", range: "55,5–150,4", max: 150.4, color: "#f28c28", text: "#2a1400" },
  { key: "sangat_tidak_sehat", label: "Sangat Tidak Sehat", range: "150,5–250,4", max: 250.4, color: "#d93a2b", text: "#ffffff" },
  { key: "berbahaya", label: "Berbahaya", range: "> 250,4", max: Infinity, color: "#7b3fa0", text: "#ffffff" },
];

export const AIR_ADVICE = {
  baik: "Kualitas udara baik; nyaman untuk aktivitas luar ruangan.",
  sedang: "Kualitas udara masih dapat diterima bagi sebagian besar orang.",
  tidak_sehat: "Kelompok sensitif sebaiknya mengurangi aktivitas luar ruangan yang panjang.",
  sangat_tidak_sehat: "Hindari aktivitas luar ruangan berkepanjangan; pertimbangkan masker.",
  berbahaya: "Kualitas udara berbahaya; tetap di dalam ruangan dan ikuti arahan kesehatan setempat.",
};

export function airCategory(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return null;
  return AIR_LEVELS.find((level) => n <= level.max) || AIR_LEVELS[AIR_LEVELS.length - 1];
}

export const WEATHER_LEVELS = [
  { key: "sejuk", label: "Sejuk", range: "< 28°C", max: 27.999, color: "#3b82c4", text: "#ffffff" },
  { key: "hangat", label: "Hangat", range: "28–32°C", max: 32, color: "#4fb3a5", text: "#ffffff" },
  { key: "panas", label: "Panas", range: "> 32–35°C", max: 35, color: "#ff8a3d", text: "#2a1400" },
  { key: "sangat_panas", label: "Sangat Panas", range: "> 35°C", max: Infinity, color: "#d93a2b", text: "#ffffff" },
];

export function weatherCategory(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return null;
  return WEATHER_LEVELS.find((level) => n <= level.max) || WEATHER_LEVELS[WEATHER_LEVELS.length - 1];
}

// Kondisi cuaca ilustratif dari curah hujan harian + suhu. Pipeline saat ini
// belum menyimpan cloud cover, jadi ikon/efek tidak boleh diklaim sebagai citra
// satelit atau data awan observasi.
export const WEATHER_CONDITIONS = {
  hujan_lebat: { key: "hujan_lebat", label: "Hujan lebat", icon: "rain-heavy" },
  hujan: { key: "hujan", label: "Hujan ringan", icon: "rain" },
  cerah: { key: "cerah", label: "Cerah", icon: "sun" },
  berawan: { key: "berawan", label: "Berawan", icon: "cloud" },
};

export function weatherCondition(weather) {
  if (!weather) return null;
  const rain = Number(weather.rain);
  if (Number.isFinite(rain)) {
    if (rain >= 5) return WEATHER_CONDITIONS.hujan_lebat;
    if (rain >= 1) return WEATHER_CONDITIONS.hujan;
  }
  const temp = Number(weather.value);
  if (Number.isFinite(temp) && temp >= 32) return WEATHER_CONDITIONS.cerah;
  return WEATHER_CONDITIONS.berawan;
}

export function weatherIconSvg(icon, size = 14) {
  const key = typeof icon === "object" && icon ? icon.icon : icon;
  const common =
    `width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" ` +
    'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"';
  if (key === "sun") {
    return `<svg ${common} aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2.2M12 19.8V22M2 12h2.2M19.8 12H22M4.9 4.9l1.6 1.6M17.5 17.5l1.6 1.6M19.1 4.9l-1.6 1.6M6.5 17.5l-1.6 1.6"/></svg>`;
  }
  if (key === "rain" || key === "rain-heavy") {
    const extra = key === "rain-heavy" ? '<path d="M8.2 20.8l-1 1.7M12 20.8l-1 1.7M15.8 20.6l-1 1.7"/>' : "";
    return `<svg ${common} aria-hidden="true"><path d="M7 15.5h10a4 4 0 0 0 .6-7.95A5.6 5.6 0 0 0 6.9 9.2 3.2 3.2 0 0 0 7 15.5z"/><path d="M9.4 18.2l-1 2M13.4 18.2l-1 2"/><path d="M17 18.1l-.8 1.6"/>${extra}</svg>`;
  }
  if (key === "cloud") {
    return `<svg ${common} aria-hidden="true"><path d="M7 16h10.2a4.2 4.2 0 0 0 .5-8.35A5.8 5.8 0 0 0 6.4 9.4 3.4 3.4 0 0 0 7 16z"/></svg>`;
  }
  return weatherIconSvg("cloud", size);
}
