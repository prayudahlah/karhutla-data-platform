/* Peta penuh: koroplet provinsi + sel hotspot 0,25°.
   Data berasal dari API serving yang sama dengan dashboard. */

(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var nf = new Intl.NumberFormat("id-ID");
  var nf1 = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 });
  var compact = new Intl.NumberFormat("id-ID", {
    notation: "compact",
    maximumFractionDigits: 1,
  });

  var TIER = {
    kuat: "#ff5a2b",
    sedang: "#ff8a3d",
    lemah: "#ffb02e",
    kandidat: "#4f9c75",
  };

  var INDONESIA_BOUNDS = [[-11, 95], [6.5, 141]];
  var DEFAULT_RANGE = { start: "2026-09-01", end: "2026-09-30" };

  var params = new URLSearchParams(window.location.search);
  var state = {
    start: params.get("start") || DEFAULT_RANGE.start,
    end: params.get("end") || DEFAULT_RANGE.end,
    province: params.get("province") || "",
    base: "dark",
    layers: { cells: true, provinces: true, borders: true },
  };

  var map = null;
  var bases = {};
  var labels = {};
  var cellRenderer = null;
  var cellLayer = null;
  var provinceLayer = null;
  var geojson = null;
  var lastStats = new Map();
  var lastMax = 1;

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtDate(value) {
    if (!value) return "—";
    var d = new Date(String(value) + "T00:00:00Z");
    if (Number.isNaN(d.getTime())) return String(value);
    return d.toLocaleDateString("id-ID", {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    });
  }

  function setStatus(message) {
    var el = $("peta-status");
    if (!el) return;
    if (!message) {
      el.hidden = true;
      el.textContent = "";
      return;
    }
    el.hidden = false;
    el.textContent = message;
  }

  function getJson(url) {
    return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  function dominantTier(cell) {
    var tiers = [
      ["kuat", Number(cell.hotspot_kuat) || 0],
      ["sedang", Number(cell.hotspot_sedang) || 0],
      ["lemah", Number(cell.hotspot_lemah) || 0],
      ["kandidat", Number(cell.hotspot_kandidat) || 0],
    ];
    tiers.sort(function (a, b) { return b[1] - a[1]; });
    return tiers[0][1] > 0 ? tiers[0][0] : "kandidat";
  }

  // ---------------------------------------------------------------- map
  function initMap() {
    map = L.map("peta-map", {
      center: [-2.6, 118],
      zoom: 5,
      minZoom: 3,
      maxZoom: 12,
      zoomSnap: 0.25,
      zoomDelta: 0.5,
      zoomControl: false,
      preferCanvas: true,
      maxBounds: [[-17, 88], [13, 148]],
      maxBoundsViscosity: 0.6,
    });

    L.control.zoom({ position: "topright" }).addTo(map);

    if (!map.getPane("petaChoropleth")) {
      map.createPane("petaChoropleth").style.zIndex = "410";
    }
    if (!map.getPane("petaCells")) {
      map.createPane("petaCells").style.zIndex = "450";
    }

    // Basemap memakai Esri tanpa kunci API. CARTO kini menolak tile tanpa
    // kunci sehingga peta tampil kosong.
    bases.dark = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      {
        attribution: "&copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors",
        maxZoom: 16,
        pane: "tilePane",
      },
    );
    bases.light = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      {
        attribution: "&copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors",
        maxZoom: 16,
        pane: "tilePane",
      },
    );
    bases.satellite = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      {
        attribution: "&copy; Esri World Imagery",
        maxZoom: 17,
        pane: "tilePane",
      },
    );

    labels.dark = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
      { attribution: "&copy; Esri", maxZoom: 16, pane: "tilePane" },
    );
    labels.light = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
      { attribution: "&copy; Esri", maxZoom: 16, pane: "tilePane" },
    );

    bases.satellite.addTo(map);
    // Satelit jadi tampilan awal. Label gelap tidak dipakai karena citra
    // sudah membawa konteks visualnya sendiri.
    state.base = "satellite";
    var shell = $("peta-shell");
    if (shell) shell.setAttribute("data-base", "satellite");
    fitIndonesia();

    cellRenderer = L.canvas({ padding: 0.5, pane: "petaCells" });
    cellLayer = L.layerGroup().addTo(map);

    map.on("click", function () {
      if (state.province) {
        state.province = "";
        var select = $("peta-province");
        if (select) select.value = "";
        load();
        fitIndonesia();
      }
    });
  }

  function setBase(name) {
    var next = bases[name] || bases.dark;
    var nextLabels = labels[name] || null;
    Object.keys(bases).forEach(function (key) {
      if (map.hasLayer(bases[key]) && bases[key] !== next) {
        map.removeLayer(bases[key]);
      }
    });
    Object.keys(labels).forEach(function (key) {
      var layer = labels[key];
      if (layer && map.hasLayer(layer) && layer !== nextLabels) {
        map.removeLayer(layer);
      }
    });
    if (!map.hasLayer(next)) next.addTo(map);
    if (nextLabels && !map.hasLayer(nextLabels)) nextLabels.addTo(map);
    state.base = name;
    var shell = $("peta-shell");
    if (shell) shell.setAttribute("data-base", name);
    document.querySelectorAll("[data-base]").forEach(function (btn) {
      btn.classList.toggle("on", btn.getAttribute("data-base") === name);
    });
    applyCellStyle();
    syncProvinceLayer();
  }

  function fitIndonesia() {
    var left = window.innerWidth > 900 ? 344 : 12;
    map.fitBounds(INDONESIA_BOUNDS, {
      paddingTopLeft: [left, 12],
      paddingBottomRight: [12, 12],
    });
  }

  function selectProvince(name) {
    state.province = name || "";
    var select = $("peta-province");
    if (select) select.value = state.province;
    writeUrl();
    load();
    if (state.province) fitProvince(state.province);
    else fitIndonesia();
  }

  function fitProvince(name) {
    if (!geojson || !name) return fitIndonesia();
    var feature = geojson.features.find(function (item) {
      return item && item.properties && item.properties.province === name;
    });
    if (!feature) return fitIndonesia();
    var bounds = L.geoJSON(feature).getBounds();
    if (bounds.isValid()) {
      var left = window.innerWidth > 900 ? 344 : 12;
      map.fitBounds(bounds, {
        paddingTopLeft: [left, 12],
        paddingBottomRight: [12, 12],
        maxZoom: 6,
      });
    }
  }

  // ---------------------------------------------------------- provinces
  function provinceStyle(feature) {
    var name = feature && feature.properties ? feature.properties.province : "";
    var stat = lastStats.get(name);
    var showFill = state.layers.provinces;
    var showStroke = state.layers.borders;

    if (!stat) {
      return {
        color: showStroke ? "#4f7a63" : "transparent",
        weight: showStroke ? 1 : 0,
        opacity: showStroke ? 0.75 : 0,
        fillColor: "#143026",
        fillOpacity: showFill ? (state.base === "satellite" ? 0.3 : 0.5) : 0,
      };
    }

    var ratio = Math.sqrt((Number(stat.hotspot_count) || 0) / lastMax);
    var dim = state.province && state.province !== name;
    var satellite = state.base === "satellite";
    var baseOpacity = (0.06 + 0.34 * Math.min(1, ratio)) * (satellite ? 0.6 : 1);

    return {
      color: showStroke ? "#5c8f73" : "transparent",
      weight: showStroke ? 1.1 : 0,
      opacity: showStroke ? (dim ? 0.35 : 0.85) : 0,
      fillColor: "#ff7a2f",
      fillOpacity: showFill ? (dim ? baseOpacity * 0.22 : baseOpacity) : 0,
    };
  }

  function provinceTooltip(name, stat) {
    if (!stat) {
      return "<b>" + esc(name) + "</b>" +
        '<div class="tip-date">Tidak ada data pada rentang ini</div>';
    }
    return "<b>" + esc(name) + "</b>" +
      '<div class="tip-date">' + fmtDate(state.start) + " – " + fmtDate(state.end) + "</div>" +
      '<div class="tip-row"><span>Hotspot</span><i>' + nf.format(stat.hotspot_count) + "</i></div>" +
      '<div class="tip-row"><span>FRP</span><i>' + compact.format(stat.frp_sum) + " MW</i></div>" +
      '<div class="tip-row"><span>Sel-hari</span><i>' + nf.format(stat.active_cell_days) + "</i></div>" +
      '<div class="tip-tiers">' +
        '<span style="color:#ff5a2b">K ' + nf.format(stat.hotspot_kuat) + "</span>" +
        '<span style="color:#ff8a3d">S ' + nf.format(stat.hotspot_sedang) + "</span>" +
        '<span style="color:#ffb02e">L ' + nf.format(stat.hotspot_lemah) + "</span>" +
        '<span style="color:#4f9c75">Kand ' + nf.format(stat.hotspot_kandidat) + "</span>" +
      "</div>";
  }

  function buildProvinceLayer(data) {
    geojson = data;
    if (provinceLayer) {
      map.removeLayer(provinceLayer);
      provinceLayer = null;
    }
    provinceLayer = L.geoJSON(data, {
      pane: "petaChoropleth",
      style: provinceStyle,
      onEachFeature: function (feature, layer) {
        var name = feature.properties ? feature.properties.province : "";
        layer.options.bubblingMouseEvents = false;
        layer.bindTooltip(function () {
          return provinceTooltip(name, lastStats.get(name));
        }, { className: "peta-tip", sticky: true, direction: "top", opacity: 1 });
        layer.on("click", function (event) {
          if (event && event.originalEvent) L.DomEvent.stopPropagation(event);
          if (!name) return;
          selectProvince(name);
        });
      },
    });
    syncProvinceLayer();
  }

  function syncProvinceLayer() {
    if (!provinceLayer) return;
    var visible = state.layers.provinces || state.layers.borders;
    if (!visible) {
      if (map.hasLayer(provinceLayer)) map.removeLayer(provinceLayer);
      return;
    }
    if (!map.hasLayer(provinceLayer)) provinceLayer.addTo(map);
    provinceLayer.setStyle(provinceStyle);
  }

  // -------------------------------------------------------------- cells
  function cellTooltip(cell) {
    var scar = Number(cell.scar_area_km2_cum) || 0;
    return "<b>" + esc(cell.province || "Tanpa provinsi") + "</b>" +
      '<div class="tip-date">' + fmtDate(cell.date) + " · sel 0,25°</div>" +
      '<div class="tip-row"><span>Hotspot</span><i>' + nf.format(cell.hotspot_count) + "</i></div>" +
      '<div class="tip-row"><span>FRP</span><i>' + compact.format(cell.frp_sum) + " MW</i></div>" +
      (scar > 0
        ? '<div class="tip-row"><span>Scar</span><i>' + nf1.format(scar) + " km²</i></div>"
        : "") +
      '<div class="tip-tiers">' +
        '<span style="color:#ff5a2b">K ' + nf.format(cell.hotspot_kuat) + "</span>" +
        '<span style="color:#ff8a3d">S ' + nf.format(cell.hotspot_sedang) + "</span>" +
        '<span style="color:#ffb02e">L ' + nf.format(cell.hotspot_lemah) + "</span>" +
        '<span style="color:#4f9c75">Kand ' + nf.format(cell.hotspot_kandidat) + "</span>" +
      "</div>";
  }

  function renderCells(rows) {
    cellLayer.clearLayers();
    if (!rows.length) {
      setStatus("Tidak ada sel hotspot pada " + fmtDate(state.end) + ". Pilih tanggal lain.");
      return false;
    }

    var max = 1;
    rows.forEach(function (cell) {
      max = Math.max(max, Number(cell.hotspot_count) || 0);
    });

    rows.forEach(function (cell) {
      var lat = Number(cell.cell_lat);
      var lon = Number(cell.cell_lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;

      var count = Number(cell.hotspot_count) || 0;
      var tier = dominantTier(cell);
      var color = TIER[tier] || TIER.kandidat;
      var radius = 4 + 9 * Math.sqrt(count / max);
      var opacity = tier === "kandidat" ? 0.38 : tier === "lemah" ? 0.6 : 0.86;

      var marker = L.circleMarker([lat, lon], {
        renderer: cellRenderer,
        radius: radius,
        stroke: false,
        bubblingMouseEvents: false,
        fillColor: color,
        fillOpacity: opacity,
      });
      marker._tierColor = color;
      marker._baseOpacity = opacity;
      marker
        .bindTooltip(cellTooltip(cell), {
          className: "peta-tip",
          sticky: true,
          direction: "top",
          opacity: 1,
        })
        .on("click", function () {
          if (cell.province) selectProvince(cell.province);
        })
        .addTo(cellLayer);
    });

    applyCellStyle();
    return true;
  }

  // Sel di atas citra satelit butuh garis tepi terang supaya tidak menyatu
  // dengan hutan; di atas basemap gelap justru cukup isian saja.
  function cellStyle(layer) {
    var satellite = state.base === "satellite";
    return {
      stroke: satellite,
      color: satellite ? "#eaf3ec" : "#08120d",
      weight: satellite ? 0.6 : 0,
      opacity: satellite ? 0.75 : 0,
      fillColor: layer._tierColor,
      fillOpacity: satellite
        ? Math.min(0.96, layer._baseOpacity + 0.35)
        : layer._baseOpacity,
    };
  }

  function applyCellStyle() {
    if (!cellLayer) return;
    cellLayer.eachLayer(function (layer) {
      if (layer._tierColor) layer.setStyle(cellStyle(layer));
    });
  }

  // -------------------------------------------------------------- load
  function updateStats(rows) {
    var chosen = rows;
    if (state.province) {
      chosen = rows.filter(function (row) { return row.province === state.province; });
    }
    var total = 0;
    var frp = 0;
    chosen.forEach(function (row) {
      total += Number(row.hotspot_count) || 0;
      frp += Number(row.frp_sum) || 0;
    });
    $("peta-total").textContent = nf.format(total);
    $("peta-frp").textContent = compact.format(frp);
    $("peta-prov-count").textContent = nf.format(state.province ? chosen.length : rows.length);
  }

  function updateCoverage(rows, cells) {
    var cover = $("peta-cover");
    if (!cover) return;
    var parts = [fmtDate(state.start) + " – " + fmtDate(state.end)];
    if (state.province) parts.push(state.province);
    else parts.push(nf.format(rows.length) + " provinsi berdata");
    if (cells.length) parts.push(nf.format(cells.length) + " sel pada " + fmtDate(state.end));
    cover.textContent = parts.join(" · ");
  }

  function load() {
    var summaryUrl = "/hotspots/summary?start=" + encodeURIComponent(state.start) +
      "&end=" + encodeURIComponent(state.end);
    var cellQuery = "/cells/hotspots?date=" + encodeURIComponent(state.end) + "&limit=1000";
    if (state.province) cellQuery += "&province=" + encodeURIComponent(state.province);

    setStatus("");
    var btn = document.querySelector(".peta-apply");
    if (btn) btn.disabled = true;

    Promise.all([
      getJson(summaryUrl),
      getJson(cellQuery).catch(function () { return { rows: [] }; }),
    ])
      .then(function (results) {
        var rows = results[0].rows || [];
        var cells = results[1].rows || [];

        lastStats = new Map();
        lastMax = 1;
        rows.forEach(function (row) {
          lastStats.set(row.province, row);
          lastMax = Math.max(lastMax, Number(row.hotspot_count) || 0);
        });

        updateStats(rows);
        syncProvinceLayer();
        var hasCells = renderCells(cells);
        updateCoverage(rows, cells);

        if (!rows.length) {
          setStatus("Tidak ada data untuk rentang " + fmtDate(state.start) +
            " – " + fmtDate(state.end) + ".");
        } else if (hasCells) {
          setStatus("");
        }
      })
      .catch(function (error) {
        setStatus("Gagal memuat data: " + error.message);
      })
      .then(function () {
        if (btn) btn.disabled = false;
      });
  }

  // ------------------------------------------------------------ panel
  function writeUrl() {
    var q = new URLSearchParams();
    q.set("start", state.start);
    q.set("end", state.end);
    if (state.province) q.set("province", state.province);
    window.history.replaceState(null, "", "?" + q.toString());
  }

  function populateProvinces() {
    return getJson("/meta/provinces")
      .then(function (data) {
        var select = $("peta-province");
        if (!select) return;
        (data.provinces || []).forEach(function (name) {
          var option = document.createElement("option");
          option.value = name;
          option.textContent = name;
          select.appendChild(option);
        });
        select.value = state.province;
      })
      .catch(function () { /* filter tetap bisa dipakai tanpa daftar */ });
  }

  function bindControls() {
    var shell = $("peta-shell");
    $("peta-collapse").addEventListener("click", function () {
      shell.classList.add("is-collapsed");
    });
    $("peta-reopen").addEventListener("click", function () {
      shell.classList.remove("is-collapsed");
    });
    $("peta-fit").addEventListener("click", function () {
      fitIndonesia();
    });

    $("peta-filter").addEventListener("submit", function (event) {
      event.preventDefault();
      var start = $("peta-start").value;
      var end = $("peta-end").value;
      if (!start || !end) return;
      if (start > end) {
        setStatus("Tanggal mulai harus sebelum tanggal selesai.");
        return;
      }
      state.start = start;
      state.end = end;
      state.province = $("peta-province").value || "";
      writeUrl();
      load();
      if (state.province) fitProvince(state.province);
      else fitIndonesia();
    });

    $("layer-cells").addEventListener("change", function (event) {
      state.layers.cells = event.target.checked;
      if (state.layers.cells) {
        if (!map.hasLayer(cellLayer)) cellLayer.addTo(map);
      } else if (map.hasLayer(cellLayer)) {
        map.removeLayer(cellLayer);
      }
    });

    $("layer-provinces").addEventListener("change", function (event) {
      state.layers.provinces = event.target.checked;
      syncProvinceLayer();
    });

    $("layer-borders").addEventListener("change", function (event) {
      state.layers.borders = event.target.checked;
      syncProvinceLayer();
    });

    document.querySelectorAll("[data-base]").forEach(function (button) {
      button.addEventListener("click", function () {
        setBase(button.getAttribute("data-base"));
      });
    });

    if (window.matchMedia("(max-width: 900px)").matches) {
      shell.classList.add("is-collapsed");
    }
  }

  function setTop() {
    var header = document.querySelector(".site-header");
    if (!header) return;
    document.documentElement.style.setProperty("--peta-top", header.offsetHeight + "px");
    if (!map) return;
    map.invalidateSize();
    // Ukuran kontainer berubah (mis. rotasi layar): kembalikan tampilan
    // Indonesia supaya tidak terpotong.
    if (!state.province) fitIndonesia();
  }

  function boot() {
    initMap();
    bindControls();
    $("peta-start").value = state.start;
    $("peta-end").value = state.end;
    setTop();

    // Container baru punya ukuran final setelah layout; fitBounds saat init
    // bisa memakai ukuran kecil sehingga peta tampak terlalu jauh.
    window.setTimeout(function () {
      if (!map) return;
      map.invalidateSize();
      if (!state.province) fitIndonesia();
    }, 300);

    window.addEventListener("resize", setTop);
    window.addEventListener("orientationchange", setTop);

    var ready = populateProvinces();
    ready
      .then(function () {
        return fetch("/static/data/indonesia-provinces.geojson", {
          headers: { Accept: "application/json" },
        });
      })
      .then(function (response) {
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.json();
      })
      .then(buildProvinceLayer)
      .catch(function () {
        setStatus("Batas provinsi gagal dimuat. Peta sel tetap bisa dipakai.");
      })
      .then(load);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
