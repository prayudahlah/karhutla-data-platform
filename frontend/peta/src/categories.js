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
