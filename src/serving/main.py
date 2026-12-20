"""Aplikasi FastAPI read-only untuk tabel Gold.

Jalankan lokal::

    uvicorn serving.main:app --reload

Dokumentasi OpenAPI otomatis ada di ``/docs`` dan ``/openapi.json``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from serving.audit import install_audit
from serving.db import GoldStore, GoldUnavailable
from serving.metrics import install_metrics
from serving.portal import routes as portal_routes
from serving.portal.loader import PortalData
from serving.request_log import install_request_logging
from serving.routers import include_routers
from serving.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings()
    store = GoldStore(
        resolved.gold_root,
        resolved.database_dsn,
        resolved.database_schema,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        store.close()

    app = FastAPI(
        title=resolved.title,
        version=resolved.version,
        description=(
            "API read-only untuk Gold: hotspot, FRP, burn scar, cuaca, "
            "kualitas udara, peta sel grid, dan prediksi risiko harian "
            "(same-day D dan D-D+2). Endpoint kesehatan tersedia di "
            "/health dan /livez."
        ),
        lifespan=lifespan,
    )
    app.state.settings = resolved
    app.state.store = store
    app.state.portal = PortalData(resolved.catalog_root)
    app.mount(
        "/static",
        StaticFiles(directory=str(Path(__file__).resolve().parent / "static")),
        name="static",
    )
    app.include_router(portal_routes.router)
    include_routers(app)
    install_metrics(app)
    install_audit(app, resolved)
    install_request_logging(app)
    if resolved.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(resolved.cors_origins),
            allow_methods=["GET"],
            allow_headers=["*"],
        )

    portal_dir = Path(__file__).resolve().parent / "portal"
    if (portal_dir / "index.html").is_file():
        app.mount(
            "/portal",
            StaticFiles(directory=portal_dir, html=True),
            name="portal",
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(
        _: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # Checklist meminta 400 untuk parameter tanggal yang salah.
        return JSONResponse(
            status_code=400,
            content={"detail": "Parameter tidak valid", "errors": exc.errors()},
        )

    @app.exception_handler(GoldUnavailable)
    async def _gold_unavailable(
        _: Request,
        exc: GoldUnavailable,
    ) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    return app


app = create_app()
