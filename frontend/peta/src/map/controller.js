import L from "leaflet";
import {
  airCategory,
  weatherCategory,
  weatherCondition,
  weatherIconSvg,
} from "../categories";
import { RISK_TIER_META, horizonMeta } from "../prediction";

export const TIER = {
  kuat: "#ff5a2b",
  sedang: "#ff8a3d",
  lemah: "#ffb02e",
  kandidat: "#4f9c75",
};

const BOUNDS = [
  [-11, 95],
  [6.5, 141],
];

const AIR_STOPS = [
  [5, "#3f9e6f"],
  [15, "#8bc34a"],
  [30, "#ffcf33"],
  [55, "#ff8a3d"],
  [85, "#ff4d2e"],
  [150, "#b44bd8"],
  [250, "#7d3ca8"],
];

const TEMP_STOPS = [
  [20, "#3b82c4"],
  [24, "#4fb3a5"],
  [28, "#8bc34a"],
  [32, "#ffcf33"],
  [35, "#ff8a3d"],
  [38, "#ff4d2e"],
  [42, "#b44bd8"],
];

function esc(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function hexToRgb(hex) {
  const value = hex.replace("#", "");
  return [
    parseInt(value.slice(0, 2), 16),
    parseInt(value.slice(2, 4), 16),
    parseInt(value.slice(4, 6), 16),
  ];
}

function mixColor(from, to, t) {
  const a = hexToRgb(from);
  const b = hexToRgb(to);
  const channel = (index) =>
    Math.round(a[index] + (b[index] - a[index]) * t)
      .toString(16)
      .padStart(2, "0");
  return `#${channel(0)}${channel(1)}${channel(2)}`;
}

function ramp(stops, value) {
  if (!Number.isFinite(value)) return "#54756a";
  if (value <= stops[0][0]) return stops[0][1];
  for (let index = 1; index < stops.length; index += 1) {
    if (value <= stops[index][0]) {
      const [v0, c0] = stops[index - 1];
      const [v1, c1] = stops[index];
      return mixColor(c0, c1, (value - v0) / (v1 - v0));
    }
  }
  return stops[stops.length - 1][1];
}

const nf = new Intl.NumberFormat("id-ID");
const compact = new Intl.NumberFormat("id-ID", {
  notation: "compact",
  maximumFractionDigits: 1,
});
const nf1 = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 });

function fmtDate(value) {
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

function evidenceTier(cell) {
  if ((Number(cell.hotspot_kuat) || 0) > 0) return "kuat";
  if ((Number(cell.hotspot_sedang) || 0) > 0) return "sedang";
  if ((Number(cell.hotspot_lemah) || 0) > 0) return "lemah";
  return "kandidat";
}

export class PetaMap {
  constructor(el, { onSelectProvince, onSelectPrediction, embed = false } = {}) {
    this.el = el;
    this.onSelectProvince = onSelectProvince || (() => {});
    this.onSelectPrediction = onSelectPrediction || (() => {});
    this.embed = Boolean(embed);
    this.base = "satellite";
    this.mode = "analitik";
    this.metric = "hotspot";
    this.province = "";
    this.layers = { cells: true, borders: true };
    this.stats = new Map();
    this.air = new Map();
    this.weather = new Map();
    this.max = 1;
    this.geojson = null;
    this.provinceLayer = null;
    this.cellMarkers = [];
    this.centroids = new Map();
    this.provinceMarkers = [];
    this.predictionRows = [];
    this.predictionMarkers = [];
    this.visibleTiers = { tinggi: true, sedang: true, rendah: true };
    this.selectedPredictionKey = "";
    this.summaryRange = { start: "", end: "" };

    this.map = L.map(el, {
      center: [-2.6, 118],
      zoom: 5,
      minZoom: 3,
      maxZoom: 12,
      zoomSnap: 0.25,
      zoomDelta: 0.5,
      zoomControl: false,
      preferCanvas: true,
      ...(this.embed
        ? {
            dragging: false,
            touchZoom: false,
            scrollWheelZoom: false,
            doubleClickZoom: false,
            boxZoom: false,
            keyboard: false,
          }
        : {}),
      maxBounds: [
        [-17, 88],
        [13, 148],
      ],
      maxBoundsViscosity: 0.6,
    });

    if (!this.embed) {
      L.control.zoom({ position: "topright" }).addTo(this.map);
    }

    if (!this.map.getPane("petaChoropleth")) {
      this.map.createPane("petaChoropleth").style.zIndex = "410";
    }
    if (!this.map.getPane("petaCells")) {
      this.map.createPane("petaCells").style.zIndex = "450";
    }
    if (!this.map.getPane("petaBadges")) {
      this.map.createPane("petaBadges").style.zIndex = "470";
    }
    if (!this.map.getPane("petaPrediction")) {
      this.map.createPane("petaPrediction").style.zIndex = "450";
    }

    const esri = "https://server.arcgisonline.com/ArcGIS/rest/services";
    this.bases = {
      dark: L.tileLayer(`${esri}/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}`, {
        attribution:
          "&copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors",
        maxZoom: 16,
      }),
      light: L.tileLayer(`${esri}/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}`, {
        attribution:
          "&copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors",
        maxZoom: 16,
      }),
      satellite: L.tileLayer(`${esri}/World_Imagery/MapServer/tile/{z}/{y}/{x}`, {
        attribution: "&copy; Esri World Imagery",
        maxZoom: 17,
      }),
    };
    this.labels = {
      dark: L.tileLayer(
        `${esri}/Reference/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}`,
        { attribution: "&copy; Esri", maxZoom: 16 },
      ),
      light: L.tileLayer(
        `${esri}/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}`,
        { attribution: "&copy; Esri", maxZoom: 16 },
      ),
    };

    this.bases.satellite.addTo(this.map);
    this.cellRenderer = L.canvas({ padding: 0.5, pane: "petaCells" });
    this.predictionRenderer = L.canvas({ padding: 0.5, pane: "petaPrediction" });
    this.cellLayer = L.layerGroup().addTo(this.map);
    this.markerLayer = L.layerGroup().addTo(this.map);
    this.predictionLayer = L.layerGroup();

    this.map.on("click", () => {
      this.onSelectProvince("");
      this.onSelectPrediction(null);
    });

    if (typeof ResizeObserver !== "undefined") {
      this.ro = new ResizeObserver(() => {
        this.map?.invalidateSize();
      });
      this.ro.observe(el);
    }

    this.fitIndonesia();
  }

  async loadProvinces(url = "/static/data/indonesia-provinces.geojson") {
    const response = await fetch(url, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`GeoJSON HTTP ${response.status}`);
    this.geojson = await response.json();
    this.buildProvinceLayer();
  }

  buildProvinceLayer() {
    if (this.provinceLayer) {
      this.map.removeLayer(this.provinceLayer);
      this.provinceLayer = null;
    }
    this.provinceLayer = L.geoJSON(this.geojson, {
      pane: "petaChoropleth",
      style: (feature) => this.provinceStyle(feature),
      onEachFeature: (feature, layer) => {
        const name = feature?.properties?.province || "";
        const bounds = layer.getBounds?.();
        if (name && bounds && bounds.isValid()) {
          this.centroids.set(name, bounds.getCenter());
        }
        layer.options.bubblingMouseEvents = false;
        layer.bindTooltip(
          () => this.provinceTooltip(name),
          { className: "peta-tip", sticky: true, direction: "top", opacity: 1 },
        );
        layer.on("click", (event) => {
          L.DomEvent.stopPropagation(event);
          if (name) this.onSelectProvince(name);
        });
      },
    });
    this.syncProvinceLayer();
    this.renderMarkers();
  }

  provinceStyle(feature) {
    const name = feature?.properties?.province || "";
    const showStroke = this.layers.borders;
    const satellite = this.base === "satellite";
    const isFiltered = this.province && this.province === name;
    const isDimmed = this.province && this.province !== name;
    return {
      color: showStroke
        ? satellite
          ? "rgba(226,244,232,0.62)"
          : "#5c8f73"
        : "transparent",
      weight: showStroke ? (satellite ? 0.7 : 1) : 0,
      opacity: showStroke ? (isDimmed ? 0.35 : 0.85) : 0,
      fillColor: isFiltered ? "#ffb02e" : "#0f2e22",
      fillOpacity: satellite
        ? isFiltered
          ? 0.16
          : 0.05
        : isFiltered
          ? 0.22
          : 0.08,
    };
  }

  provinceTooltip(name) {
    const parts = [`<b>${esc(name)}</b>`];
    const air = this.air.get(name);
    if (air && Number.isFinite(Number(air.value))) {
      parts.push(
        `<div class="tip-row"><span>PM2.5 rata-rata</span><i>${nf1.format(Number(air.value))} µg/m³</i></div>`,
      );
    }
    const weather = this.weather.get(name);
    if (weather && Number.isFinite(Number(weather.value))) {
      parts.push(
        `<div class="tip-row"><span>Suhu maks rata-rata</span><i>${nf1.format(Number(weather.value))} °C</i></div>`,
      );
    }
    const hot = this.stats.get(name);
    if (hot) {
      parts.push(
        `<div class="tip-row"><span>Hotspot</span><i>${nf.format(Number(hot.hotspot_count) || 0)}</i></div>`,
      );
      parts.push(
        `<div class="tip-row"><span>FRP total</span><i>${compact.format(Number(hot.frp_sum) || 0)} MW</i></div>`,
      );
    }
    if (parts.length === 1) {
      parts.push('<div class="tip-date">Belum ada data pada rentang ini</div>');
    }
    parts.push('<div class="tip-date">Klik untuk detail lengkap</div>');
    return parts.join("");
  }

  renderMarkers() {
    for (const marker of this.provinceMarkers) {
      this.markerLayer.removeLayer(marker);
    }
    this.provinceMarkers = [];
    if (!this.centroids.size) return;

    for (const [name, center] of this.centroids.entries()) {
      let label = "";
      let icon = "";
      let bg = "#143026";
      let fg = "#eaf3ec";
      if (this.metric === "air") {
        const stat = this.air.get(name);
        const value = Number(stat?.value);
        if (!stat || !Number.isFinite(value)) continue;
        const cat = airCategory(value) || { color: "#475b51", text: "#ffffff" };
        label = nf1.format(value);
        bg = cat.color;
        fg = cat.text;
      } else if (this.metric === "weather") {
        const stat = this.weather.get(name);
        const value = Number(stat?.value);
        if (!stat || !Number.isFinite(value)) continue;
        const cat = weatherCategory(value) || { color: "#475b51", text: "#ffffff" };
        const condition = weatherCondition(stat);
        label = nf1.format(value);
        icon = condition ? weatherIconSvg(condition.icon, 11) : "";
        bg = cat.color;
        fg = cat.text;
      } else {
        const stat = this.stats.get(name);
        if (!stat) continue;
        const value = Number(stat.hotspot_count) || 0;
        label = compact.format(value);
        bg = value > 0 ? "#c2410c" : "#475b51";
        fg = "#ffffff";
      }

      const inner = icon
        ? `<span class="peta-weather-glyph">${icon}</span><span>${esc(label)}</span>`
        : esc(label);
      const html = `<span class="peta-province-badge" style="background:${bg};color:${fg}">${inner}</span>`;
      const leafletIcon = L.divIcon({
        className: "peta-province-marker",
        html,
        iconSize: [0, 0],
        iconAnchor: [0, 0],
      });
      const marker = L.marker(center, {
        icon: leafletIcon,
        pane: "petaBadges",
        keyboard: true,
        title: name,
      });
      marker
        .bindTooltip(() => this.provinceTooltip(name), {
          className: "peta-tip",
          sticky: true,
          direction: "top",
          opacity: 1,
        })
        .on("click", (event) => {
          L.DomEvent.stopPropagation(event);
          this.onSelectProvince(name);
        })
        .addTo(this.markerLayer);
      this.provinceMarkers.push(marker);
    }
  }

  setSummary(rows, range) {
    if (range) this.summaryRange = range;
    this.stats = new Map();
    this.max = 1;
    for (const row of rows) {
      this.stats.set(row.province, row);
      this.max = Math.max(this.max, Number(row.hotspot_count) || 0);
    }
    this.syncProvinceLayer();
    this.renderMarkers();
  }

  setAir(map) {
    this.air = new Map(Object.entries(map || {}));
    this.renderMarkers();
  }

  setWeather(map) {
    this.weather = new Map(Object.entries(map || {}));
    this.renderMarkers();
  }

  setMetric(metric) {
    this.metric = metric || "hotspot";
    this.syncProvinceLayer();
    this.renderMarkers();
  }

  setMode(mode) {
    this.mode = mode === "prediksi" ? "prediksi" : "analitik";
    if (this.mode === "prediksi") {
      if (this.markerLayer && this.map.hasLayer(this.markerLayer)) {
        this.map.removeLayer(this.markerLayer);
      }
      if (this.cellLayer && this.map.hasLayer(this.cellLayer)) {
        this.map.removeLayer(this.cellLayer);
      }
      if (this.predictionLayer && !this.map.hasLayer(this.predictionLayer)) {
        this.predictionLayer.addTo(this.map);
      }
    } else {
      if (this.predictionLayer && this.map.hasLayer(this.predictionLayer)) {
        this.map.removeLayer(this.predictionLayer);
      }
      if (this.markerLayer && !this.map.hasLayer(this.markerLayer)) {
        this.markerLayer.addTo(this.map);
      }
      if (
        this.layers.cells &&
        this.cellLayer &&
        !this.map.hasLayer(this.cellLayer)
      ) {
        this.cellLayer.addTo(this.map);
      }
    }
    this.syncProvinceLayer();
    this.renderMarkers();
  }

  predictionTooltip(row) {
    const tier = RISK_TIER_META[row.risk_tier];
    const score = Number(row.risk_score);
    return (
      `<b>${esc(row.province || "Tanpa provinsi")}</b>` +
      `<div class="tip-date">Sel ${esc(row.cell_id || "-")} · ${esc(horizonMeta(row.horizon_days ?? 0).shortLabel)}</div>` +
      `<div class="tip-row"><span>Skor risiko</span><i>${nf1.format((Number.isFinite(score) ? score : 0) * 100)}%</i></div>` +
      `<div class="tip-row"><span>Tingkat</span><i>${esc(tier?.label || row.risk_tier || "-")}</i></div>` +
      `<div class="tip-date">Klik untuk detail sel</div>`
    );
  }

  setPredictions(rows) {
    this.predictionRows = Array.isArray(rows) ? rows : [];
    this.renderPredictionLayer();
  }

  setVisibleTiers(visibleTiers) {
    this.visibleTiers = {
      tinggi: true,
      sedang: true,
      rendah: true,
      ...(visibleTiers || {}),
    };
    this.renderPredictionLayer();
  }

  setSelectedPrediction(cell) {
    const key = cell
      ? `${cell.cell_id || ""}|${cell.date || ""}|${cell.horizon_days ?? ""}`
      : "";
    if (this.selectedPredictionKey === key) return;
    this.selectedPredictionKey = key;
    this.renderPredictionLayer();
  }

  focusPredictionCell(cell) {
    if (!cell) return;
    const lat = Number(cell.cell_lat);
    const lon = Number(cell.cell_lon);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;
    this.map?.setView([lat, lon], Math.max(this.map.getZoom(), 7), {
      animate: true,
    });
  }

  renderPredictionLayer() {
    if (!this.predictionLayer) return;
    this.predictionLayer.clearLayers();
    this.predictionMarkers = [];
    const rows = [...this.predictionRows].sort(
      (a, b) => (Number(a.risk_score) || 0) - (Number(b.risk_score) || 0),
    );
    for (const row of rows) {
      if (row.status && String(row.status).toLowerCase() !== "success") continue;
      if (this.visibleTiers?.[row.risk_tier] === false) continue;
      const tier = RISK_TIER_META[row.risk_tier];
      if (!tier) continue;
      const lat = Number(row.cell_lat);
      const lon = Number(row.cell_lon);
      const rawScore = Number(row.risk_score);
      if (!Number.isFinite(lat) || !Number.isFinite(lon) || !Number.isFinite(rawScore)) {
        continue;
      }
      const score = Math.max(0, Math.min(1, rawScore));
      const key = `${row.cell_id || ""}|${row.date || ""}|${row.horizon_days ?? ""}`;
      const selected = key === this.selectedPredictionKey;
      const marker = L.circleMarker([lat, lon], {
        renderer: this.predictionRenderer,
        radius: 4 + score * 8 + (selected ? 2 : 0),
        stroke: true,
        color: this.base === "light" ? "#08120d" : "#f4fbf6",
        weight: selected ? 2.6 : 1.1,
        opacity: selected ? 0.98 : 0.85,
        fillColor: tier.color,
        fillOpacity: selected ? 0.96 : Math.min(0.95, 0.68 + score * 0.25),
        bubblingMouseEvents: false,
      });
      marker
        .bindTooltip(this.predictionTooltip(row), {
          className: "peta-tip",
          sticky: true,
          direction: "top",
          opacity: 1,
        })
        .on("click", (event) => {
          L.DomEvent.stopPropagation(event);
          this.onSelectPrediction(row);
        })
        .addTo(this.predictionLayer);
      this.predictionMarkers.push(marker);
    }
  }

  syncProvinceLayer() {
    if (!this.provinceLayer) return;
    if (!this.map.hasLayer(this.provinceLayer)) {
      this.provinceLayer.addTo(this.map);
    }
    this.provinceLayer.setStyle((feature) => this.provinceStyle(feature));
  }

  setProvince(name) {
    this.province = name || "";
    this.syncProvinceLayer();
    if (this.province) this.fitProvince(this.province);
    else this.fitIndonesia();
  }

  setBase(name) {
    this.base = name;
    const next = this.bases[name] || this.bases.dark;
    const nextLabels = this.labels[name] || null;
    Object.values(this.bases).forEach((layer) => {
      if (this.map.hasLayer(layer) && layer !== next) this.map.removeLayer(layer);
    });
    Object.values(this.labels).forEach((layer) => {
      if (layer && this.map.hasLayer(layer) && layer !== nextLabels) {
        this.map.removeLayer(layer);
      }
    });
    if (!this.map.hasLayer(next)) next.addTo(this.map);
    if (nextLabels && !this.map.hasLayer(nextLabels)) nextLabels.addTo(this.map);
    this.applyCellStyle();
    this.syncProvinceLayer();
    if (this.mode === "prediksi") this.renderPredictionLayer();
  }

  setLayers(layers) {
    this.layers = { ...this.layers, ...layers };
    if (this.mode === "prediksi") {
      if (this.map.hasLayer(this.cellLayer)) this.map.removeLayer(this.cellLayer);
    } else if (this.layers.cells) {
      if (!this.map.hasLayer(this.cellLayer)) this.cellLayer.addTo(this.map);
    } else if (this.map.hasLayer(this.cellLayer)) {
      this.map.removeLayer(this.cellLayer);
    }
    this.syncProvinceLayer();
  }

  setCells(rows) {
    this.cellLayer.clearLayers();
    this.cellMarkers = [];
    if (!rows.length) return false;

    let max = 1;
    for (const cell of rows) {
      max = Math.max(max, Number(cell.hotspot_count) || 0);
    }

    for (const cell of rows) {
      const lat = Number(cell.cell_lat);
      const lon = Number(cell.cell_lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;

      const count = Number(cell.hotspot_count) || 0;
      if (count <= 0) continue;
      const tier = evidenceTier(cell);
      const color = TIER[tier] || TIER.kandidat;
      const radius = 4 + 9 * Math.sqrt(count / max);
      const opacity =
        tier === "kandidat" ? 0.38 : tier === "lemah" ? 0.6 : 0.86;

      const marker = L.circleMarker([lat, lon], {
        renderer: this.cellRenderer,
        radius,
        stroke: false,
        bubblingMouseEvents: false,
        fillColor: color,
        fillOpacity: opacity,
      });
      marker._tierColor = color;
      marker._baseOpacity = opacity;
      marker
        .bindTooltip(this.cellTooltip(cell), {
          className: "peta-tip",
          sticky: true,
          direction: "top",
          opacity: 1,
        })
        .on("click", () => {
          if (cell.province) this.onSelectProvince(cell.province);
        })
        .addTo(this.cellLayer);

      this.cellMarkers.push(marker);
    }

    this.applyCellStyle();
    return this.cellMarkers.length > 0;
  }

  cellTooltip(cell) {
    const scar = Number(cell.scar_area_km2_cum) || 0;
    const { start, end } = this.summaryRange;
    const when =
      start && end
        ? start === end
          ? fmtDate(end)
          : `${fmtDate(start)} – ${fmtDate(end)}`
        : fmtDate(cell.date);
    return (
      `<b>${esc(cell.province || "Tanpa provinsi")}</b>` +
      `<div class="tip-date">${when} · sel 0,25°</div>` +
      `<div class="tip-row"><span>Hotspot</span><i>${nf.format(cell.hotspot_count)}</i></div>` +
      `<div class="tip-row"><span>FRP</span><i>${compact.format(cell.frp_sum)} MW</i></div>` +
      (scar > 0
        ? `<div class="tip-row"><span>Scar</span><i>${nf1.format(scar)} km²</i></div>`
        : "") +
      `<div class="tip-tiers">` +
      `<span style="color:#ff5a2b">K ${nf.format(cell.hotspot_kuat)}</span>` +
      `<span style="color:#ff8a3d">S ${nf.format(cell.hotspot_sedang)}</span>` +
      `<span style="color:#ffb02e">L ${nf.format(cell.hotspot_lemah)}</span>` +
      `<span style="color:#4f9c75">Kand ${nf.format(cell.hotspot_kandidat)}</span>` +
      `</div>`
    );
  }

  applyCellStyle() {
    const satellite = this.base === "satellite";
    for (const marker of this.cellMarkers) {
      marker.setStyle({
        stroke: satellite,
        color: satellite ? "#f4fbf6" : "#08120d",
        weight: satellite ? 0.5 : 0,
        opacity: satellite ? 0.32 : 0,
        fillColor: marker._tierColor,
        fillOpacity: satellite
          ? Math.min(0.9, marker._baseOpacity + 0.22)
          : marker._baseOpacity,
      });
    }
  }

  fitIndonesia() {
    const left = this.embed ? 12 : window.innerWidth > 900 ? 372 : 12;
    const top = this.embed ? 12 : 84;
    const right = this.embed ? 12 : 24;
    this.map.fitBounds(BOUNDS, {
      paddingTopLeft: [left, top],
      paddingBottomRight: [right, right],
    });
  }

  fitProvince(name) {
    if (!this.geojson || !name) return this.fitIndonesia();
    const feature = this.geojson.features.find(
      (item) => item?.properties?.province === name,
    );
    if (!feature) return this.fitIndonesia();
    const bounds = L.geoJSON(feature).getBounds();
    if (!bounds.isValid()) return;
    const left = this.embed ? 12 : window.innerWidth > 900 ? 372 : 12;
    const top = this.embed ? 12 : 84;
    const right = this.embed ? 12 : 24;
    this.map.fitBounds(bounds, {
      paddingTopLeft: [left, top],
      paddingBottomRight: [right, right],
      maxZoom: 6,
    });
  }

  resize() {
    this.map?.invalidateSize();
    if (!this.province) this.fitIndonesia();
  }

  destroy() {
    this.ro?.disconnect();
    this.ro = null;
    this.map?.remove();
    this.map = null;
  }
}
