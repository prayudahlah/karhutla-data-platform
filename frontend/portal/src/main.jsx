import React from "react";
import ReactDOM from "react-dom/client";
import HomePage from "./pages/HomePage";
import CatalogPage from "./pages/CatalogPage";
import DatasetPage from "./pages/DatasetPage";
import LineagePage from "./pages/LineagePage";
import AdminPage from "./pages/AdminPage";

const rootEl = document.getElementById("portal-root");
const page = rootEl?.dataset.page || "home";
const dataEl = document.getElementById("portal-data");
let data = {};
try {
  data = JSON.parse(dataEl?.textContent || "{}");
} catch {
  data = {};
}

const PAGES = {
  home: HomePage,
  catalog: CatalogPage,
  dataset: DatasetPage,
  lineage: LineagePage,
  admin: AdminPage,
};

const Page = PAGES[page] || HomePage;

ReactDOM.createRoot(rootEl).render(<Page data={data} />);
