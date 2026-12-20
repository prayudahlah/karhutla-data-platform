"""Halaman portal: katalog, lineage, dan ringkasan.

Semua rute read-only dan tidak memanggil database. Kalau ``catalog.json`` belum
dihasilkan, halaman tetap 200 dan menampilkan perintah yang harus dijalankan,
bukan error.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from serving.auth import Identity, require_admin, require_operator
from serving.portal.catalog import (
    catalog_summary,
    freshness_view,
    location_view,
    schema_rows,
)
from serving.portal.graph import build_graph
from serving.portal.landing import get_landing_stats
from serving.portal.loader import PortalData

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"

templates = Jinja2Templates(directory=str(TEMPLATE_DIR))


def _pretty(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, indent=2)


def _meta_text(value: Any) -> str:
    if value is None or value == "":
        return "-"
    if isinstance(value, dict):
        return " · ".join(
            f"{key}: {_meta_text(item)}" for key, item in value.items()
        )
    if isinstance(value, list):
        return ", ".join(_meta_text(item) for item in value)
    return str(value)


def _location_summary(value: Any) -> str:
    if not isinstance(value, dict):
        return _meta_text(value)
    parts = [
        value.get("storage"),
        value.get("prefix") or value.get("normalized_prefix"),
    ]
    return " · ".join(str(part) for part in parts if part) or _meta_text(value)


templates.env.filters["pretty"] = _pretty
templates.env.filters["meta_text"] = _meta_text
templates.env.filters["location_summary"] = _location_summary

router = APIRouter(tags=["portal"])


def _portal(request: Request) -> PortalData:
    return request.app.state.portal


def _render(
    request: Request,
    template: str,
    context: dict[str, Any],
    *,
    status_code: int = 200,
):
    """Render dengan identitas SSO dari header proxy."""
    settings = request.app.state.settings
    auth_url = (settings.auth_url or "").rstrip("/")
    user = request.headers.get("Remote-User", "")
    groups = request.headers.get("Remote-Groups", "")
    role = (
        "admin"
        if "admin" in groups
        else ("operator" if "operator" in groups else ("viewer" if user else ""))
    )
    services = [
        {"name": name, "url": url, "note": note}
        for name, url, note in (
            ("Grafana", settings.grafana_url, "Metrik dan log operasional"),
            ("MLflow", settings.mlflow_url, "Experiment dan model"),
            ("Loki", settings.loki_url, "Log terpusat"),
            ("Prefect", settings.prefect_url, "Jadwal dan riwayat job"),
        )
        if url
    ]
    dashboard_url = "/dashboard"
    payload = {
        "user": user,
        "role": role,
        "dashboard_url": dashboard_url,
        "services": services,
        "auth_url": auth_url,
        "logout_url": f"{auth_url}/logout?rd=/" if auth_url and user else "",
        **context,
    }
    return templates.TemplateResponse(
        request, template, payload, status_code=status_code
    )


REACT_DASHBOARD_BUILD = STATIC_DIR / "dashboard-react" / "dashboard-react.js"
REACT_PORTAL_BUILD = STATIC_DIR / "portal-react" / "portal-react.js"


def _identity(request: Request) -> dict[str, Any]:
    """Identitas SSO dan daftar layanan, tanpa merender template."""
    settings = request.app.state.settings
    user = request.headers.get("Remote-User", "")
    groups = request.headers.get("Remote-Groups", "")
    role = (
        "admin"
        if "admin" in groups
        else ("operator" if "operator" in groups else ("viewer" if user else ""))
    )
    services = [
        {"name": name, "url": url, "note": note}
        for name, url, note in (
            ("Grafana", settings.grafana_url, "Metrik dan log operasional"),
            ("MLflow", settings.mlflow_url, "Experiment dan model"),
            ("Loki", settings.loki_url, "Log terpusat"),
            ("Prefect", settings.prefect_url, "Jadwal dan riwayat job"),
        )
        if url
    ]
    return {"user": user, "groups": groups, "role": role, "services": services}


def _react_portal(
    request: Request,
    *,
    page: str,
    title: str,
    data: dict[str, Any],
    active: str,
) -> HTMLResponse:
    return _render(
        request,
        "portal_react.html",
        {
            "active": active,
            "page": page,
            "page_title": title,
            "data": data,
            "catalog_root": _portal(request).root,
        },
    )


def _wants_react(request: Request) -> bool:
    return (
        REACT_PORTAL_BUILD.is_file()
        and request.query_params.get("klasik") != "1"
    )


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    """Dashboard Gold. React bila build tersedia, fallback ke Jinja."""
    template = "dashboard_react.html" if REACT_DASHBOARD_BUILD.is_file() else "dashboard.html"
    return _render(
        request,
        template,
        {"active": "", "catalog_root": _portal(request).root},
    )


@router.get("/dashboard/klasik", response_class=HTMLResponse)
def dashboard_klasik(request: Request):
    """Versi Jinja lama; pembanding dan cadangan."""
    return _render(
        request,
        "dashboard.html",
        {"active": "", "catalog_root": _portal(request).root},
    )


REACT_PETA_BUILD = STATIC_DIR / "peta-react" / "peta-react.js"


@router.get("/peta", response_class=HTMLResponse)
def peta(request: Request):
    """Peta penuh. Memakai React bila build tersedia, dengan fallback Jinja."""
    template = "peta_react.html" if REACT_PETA_BUILD.is_file() else "peta.html"
    return _render(
        request,
        template,
        {"active": "peta", "catalog_root": _portal(request).root},
    )


@router.get("/peta/klasik", response_class=HTMLResponse)
def peta_klasik(request: Request):
    """Versi Jinja lama; dipakai sebagai pembanding dan cadangan."""
    return _render(
        request,
        "peta.html",
        {"active": "peta", "catalog_root": _portal(request).root},
    )


@router.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    portal = _portal(request)
    catalog = portal.catalog
    lineage = portal.lineage
    stats = get_landing_stats(request.app.state.store)
    if _wants_react(request):
        ident = _identity(request)
        return _react_portal(
            request,
            page="home",
            title="JAGAHUTAN | Platform Data",
            active="ringkasan",
            data={
                "user": ident["user"],
                "role": ident["role"],
                "services": ident["services"],
                "dashboard_url": "/dashboard",
                "catalog_present": catalog is not None,
                "stats": stats,
            },
        )
    return _render(
        request,
        "index.html",
        {
            "active": "ringkasan",
            "catalog": catalog,
            "lineage": lineage,
            "tables": portal.tables,
            "catalog_root": portal.root,
            "stats": stats,
        },
    )


@router.get("/catalog", response_class=HTMLResponse)
def catalog_page(request: Request) -> HTMLResponse:
    portal = _portal(request)
    tables = portal.tables
    raw_datasets = portal.raw_datasets
    column_max = max(
        [len(table.get("schema") or {}) for table in tables], default=0
    )
    if _wants_react(request):
        return _react_portal(
            request,
            page="catalog",
            title="Katalog | JAGAHUTAN",
            active="katalog",
            data={
                "has_catalog": portal.catalog is not None,
                "catalog": portal.catalog,
                "tables": tables,
                "raw_datasets": raw_datasets,
                "summary": catalog_summary(tables),
                "column_max": column_max or 1,
            },
        )
    return _render(
        request,
        "catalog.html",
        {
            "active": "katalog",
            "catalog": portal.catalog,
            "tables": tables,
            "raw_datasets": raw_datasets,
            "table_names": {str(table.get("name")) for table in tables},
            "summary": catalog_summary(tables),
            "column_max": column_max or 1,
            "catalog_root": portal.root,
        },
    )


@router.get("/catalog/{name}", response_class=HTMLResponse)
def dataset_page(request: Request, name: str) -> HTMLResponse:
    portal = _portal(request)
    table = portal.table(name)
    is_raw = False
    if table is None:
        table = portal.raw_dataset(name)
        is_raw = table is not None
    if table is None:
        raise HTTPException(status_code=404, detail=f"Dataset tidak ditemukan: {name}")
    if _wants_react(request):
        return _react_portal(
            request,
            page="dataset",
            title=f"{table.get('name')} | JAGAHUTAN",
            active="katalog",
            data={
                "table": table,
                "is_raw": is_raw,
                "table_names": [str(item.get("name")) for item in portal.tables],
                "location": location_view(table.get("location")),
                "freshness": freshness_view(table.get("freshness")),
                "columns": schema_rows(table),
            },
        )
    return _render(
        request,
        "dataset.html",
        {
            "active": "katalog",
            "catalog": portal.catalog,
            "table": table,
            "is_raw": is_raw,
            "table_names": {str(item.get("name")) for item in portal.tables},
            "location": location_view(table.get("location")),
            "freshness": freshness_view(table.get("freshness")),
            "columns": schema_rows(table),
            "catalog_root": portal.root,
        },
    )


@router.get("/admin", response_class=HTMLResponse)
def admin_page(
    request: Request,
    identity: Identity = Depends(require_admin),
) -> HTMLResponse:
    """Halaman khusus admin.

    Akses dijaga Caddy/Authelia dan dependency ``require_admin`` sebagai
    pertahanan kedua di level API.
    """
    if _wants_react(request):
        return _react_portal(
            request,
            page="admin",
            title="Admin | JAGAHUTAN",
            active="admin",
            data={
                "user": identity.user,
                "groups": ", ".join(identity.groups),
                "services": _identity(request)["services"],
            },
        )
    return _render(
        request,
        "admin.html",
        {
            "active": "admin",
            "user": identity.user,
            "groups": ", ".join(identity.groups),
        },
    )


@router.get("/ops/status")
def ops_status(
    identity: Identity = Depends(require_operator),
) -> dict[str, Any]:
    """Status ringkas untuk operator; read-only dan tidak menjalankan job."""
    return {
        "status": "ok",
        "user": identity.user,
        "role": "admin" if identity.is_admin else "operator",
    }


def _lineage_events(lineage: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Ambil event run dari lineage.json, terbaru lebih dulu."""
    raw = (lineage or {}).get("events") or []
    indexed = [
        (index, event)
        for index, event in enumerate(raw)
        if isinstance(event, dict)
    ]
    indexed.sort(
        key=lambda pair: (
            str(pair[1].get("started_at") or pair[1].get("finished_at") or ""),
            pair[0],
        ),
        reverse=True,
    )
    return [event for _, event in indexed]


def _lineage_event_counts(events: list[dict[str, Any]]) -> dict[str, int]:
    success = sum(
        1 for event in events if str(event.get("status") or "").lower() == "success"
    )
    failed = sum(
        1 for event in events if str(event.get("status") or "").lower() == "failed"
    )
    return {
        "total": len(events),
        "success": success,
        "failed": failed,
        "other": len(events) - success - failed,
    }


@router.get("/lineage", response_class=HTMLResponse)
def lineage_page(request: Request, focus: str | None = None) -> HTMLResponse:
    portal = _portal(request)
    lineage = portal.lineage
    graph = build_graph(
        lineage, {str(table.get("name")) for table in portal.tables}, focus
    )
    events = _lineage_events(lineage)
    event_counts = _lineage_event_counts(events)
    if _wants_react(request):
        return _react_portal(
            request,
            page="lineage",
            title="Lineage | JAGAHUTAN",
            active="lineage",
            data={
                "graph": graph,
                "lineage_run": (lineage or {}).get("run_id"),
                "events": events,
                "event_counts": event_counts,
            },
        )
    return _render(
        request,
        "lineage.html",
        {
            "active": "lineage",
            "lineage": lineage,
            "graph": graph,
            "events": events,
            "event_counts": event_counts,
            "catalog_root": portal.root,
        },
    )
