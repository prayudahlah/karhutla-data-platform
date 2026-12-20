import { useMemo, useState } from "react";
import { dateLong, decimal, monthLong, nf } from "../lib";
import { tipData } from "../chartTooltip";

const COLUMNS = [
  { key: "province", label: "Provinsi", numeric: false },
  { key: "hotspot_count", label: "Total hotspot", numeric: true },
  { key: "hotspot_kuat", label: "Hotspot kuat", numeric: true },
  { key: "frp_sum", label: "FRP total (MW)", numeric: true },
  { key: "scar_area_km2", label: "Luas terbakar (km²)", numeric: true },
  { key: "active_cell_days", label: "Sel aktif", numeric: true },
];

const CSV_COLUMNS = [
  { key: "province", label: "Provinsi" },
  { key: "hotspot_count", label: "Total hotspot" },
  { key: "hotspot_kuat", label: "Hotspot kuat" },
  { key: "frp_sum", label: "FRP total (MW)" },
  { key: "scar_area_km2", label: "Luas terbakar (km2)" },
  { key: "active_cell_days", label: "Sel aktif" },
];

function csvCell(value) {
  const text = String(value ?? "");
  return /[";\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

function formatCell(row, key) {
  const value = row[key];
  if (value == null) return "—";
  if (key === "province") return value;
  if (key === "frp_sum" || key === "scar_area_km2") return decimal.format(value);
  return nf.format(Math.round(value));
}

function csvValue(row, key) {
  const value = row[key];
  if (value == null) return "";
  if (key === "province") return value;
  if (key === "frp_sum" || key === "scar_area_km2") return decimal.format(value);
  return String(Math.round(value));
}

export default function ProvinceTable({ summary, monthly, start, end }) {
  const [sort, setSort] = useState({ key: "hotspot_count", dir: "desc" });
  const [query, setQuery] = useState("");

  const { rows, scarAvailable, latestScarMonth } = useMemo(() => {
    const startMonth = (start || "").slice(0, 7);
    const endMonth = (end || "").slice(0, 7);
    const latest = (monthly || []).reduce(
      (acc, row) => (row.burn_month && row.burn_month > acc ? row.burn_month : acc),
      "",
    );

    const scarByProvince = new Map();
    if (startMonth && endMonth) {
      (monthly || []).forEach((row) => {
        if (!row.burn_month || row.burn_month < startMonth || row.burn_month > endMonth) return;
        scarByProvince.set(
          row.province,
          (scarByProvince.get(row.province) || 0) + (Number(row.scar_area_km2) || 0),
        );
      });
    }

    const byProvince = new Map();
    (summary || []).forEach((row) => {
      byProvince.set(row.province, {
        province: row.province,
        hotspot_count: Number(row.hotspot_count) || 0,
        hotspot_kuat: Number(row.hotspot_kuat) || 0,
        frp_sum: Number(row.frp_sum) || 0,
        scar_area_km2: null,
        active_cell_days: Number(row.active_cell_days) || 0,
      });
    });
    scarByProvince.forEach((area, province) => {
      const existing = byProvince.get(province);
      if (existing) {
        existing.scar_area_km2 = area;
      } else {
        byProvince.set(province, {
          province,
          hotspot_count: 0,
          hotspot_kuat: 0,
          frp_sum: 0,
          scar_area_km2: area,
          active_cell_days: 0,
        });
      }
    });

    return {
      rows: [...byProvince.values()],
      scarAvailable: scarByProvince.size > 0,
      latestScarMonth: latest,
    };
  }, [summary, monthly, start, end]);

  const visibleRows = useMemo(() => {
    const term = query.trim().toLowerCase();
    const filtered = term
      ? rows.filter((row) => row.province.toLowerCase().includes(term))
      : rows;
    const direction = sort.dir === "asc" ? 1 : -1;
    return [...filtered].sort((a, b) => {
      if (sort.key === "province") {
        return a.province.localeCompare(b.province, "id") * direction;
      }
      const aValue = a[sort.key];
      const bValue = b[sort.key];
      if (aValue == null && bValue == null) return 0;
      if (aValue == null) return 1;
      if (bValue == null) return -1;
      return (aValue - bValue) * direction;
    });
  }, [rows, query, sort]);

  const toggleSort = (key) => {
    setSort((current) => {
      if (current.key === key) {
        return { key, dir: current.dir === "asc" ? "desc" : "asc" };
      }
      return { key, dir: key === "province" ? "asc" : "desc" };
    });
  };

  const downloadCsv = () => {
    if (!visibleRows.length) return;
    const lines = [
      CSV_COLUMNS.map((column) => csvCell(column.label)).join(";"),
      ...visibleRows.map((row) =>
        CSV_COLUMNS.map((column) => csvCell(csvValue(row, column.key))).join(";"),
      ),
    ];
    const blob = new Blob(["\uFEFF" + lines.join("\r\n") + "\r\n"], {
      type: "text/csv;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `ringkasan-provinsi_${start}_${end}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <article className="dash-panel span-12 province-panel">
      <div className="dash-head province-head">
        <div className="province-title">
          <h2 className="dash-title">Ringkasan provinsi</h2>
          <span className="dash-badge">
            {dateLong(start)} – {dateLong(end)}
          </span>
        </div>
        <div className="province-tools">
          <input
            className="province-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Cari provinsi…"
            aria-label="Cari provinsi"
          />
          <button
            className="province-btn"
            type="button"
            onClick={downloadCsv}
            disabled={!visibleRows.length}
            {...tipData({
              kicker: "Ekspor data",
              title: "Unduh CSV",
              sub: "Mengikuti baris yang tampil sesuai urutan dan pencarian saat ini",
            })}
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 3v12m0 0 4.5-4.5M12 15l-4.5-4.5M4 19h16" />
            </svg>
            Unduh CSV
          </button>
        </div>
      </div>

      <div className="table-wrap province-wrap">
        <table className="data province-table">
          <caption className="sr-only">
            Ringkasan indikator karhutla per provinsi untuk rentang {dateLong(start)} sampai{" "}
            {dateLong(end)}. Tabel dapat diurutkan dan diunduh sebagai CSV.
          </caption>
          <thead>
            <tr>
              {COLUMNS.map((column) => {
                const active = sort.key === column.key;
                const ariaSort = active
                  ? sort.dir === "asc"
                    ? "ascending"
                    : "descending"
                  : "none";
                return (
                  <th
                    key={column.key}
                    scope="col"
                    className={column.numeric ? "num" : undefined}
                    aria-sort={ariaSort}
                  >
                    <button
                      className={`province-sort${active ? " is-active" : ""}`}
                      type="button"
                      onClick={() => toggleSort(column.key)}
                    >
                      <span>{column.label}</span>
                      <span className="province-sort-icon" aria-hidden="true">
                        {active ? (sort.dir === "asc" ? "▲" : "▼") : "↕"}
                      </span>
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {visibleRows.length ? (
              visibleRows.map((row) => (
                <tr key={row.province}>
                  {COLUMNS.map((column) => (
                    <td
                      key={column.key}
                      className={column.numeric ? "num mono" : undefined}
                      {...(column.key === "province"
                        ? tipData({ kicker: "Provinsi", title: row.province })
                        : {})}
                    >
                      {formatCell(row, column.key)}
                    </td>
                  ))}
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={COLUMNS.length} className="province-empty">
                  {rows.length
                    ? `Tidak ada provinsi yang cocok dengan “${query.trim()}”.`
                    : "Belum ada data provinsi pada rentang ini."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="panel-note">
        {scarAvailable
          ? "Luas terbakar = total scar_area_km2 MCD64A1 untuk bulan yang masuk rentang. "
          : `MCD64A1 belum tersedia untuk bulan dalam rentang ini; data terakhir ${
              latestScarMonth ? monthLong(latestScarMonth) : "belum ada"
            }, sehingga luas terbakar ditampilkan “—”. `}
        {query.trim()
          ? `CSV mengikuti ${nf.format(visibleRows.length)} baris hasil pencarian dan urutan saat ini.`
          : "CSV mengikuti urutan saat ini."}{" "}
        Satuan: hotspot (titik), FRP (MW), luas (km²), sel aktif (sel-hari).
      </p>
    </article>
  );
}
