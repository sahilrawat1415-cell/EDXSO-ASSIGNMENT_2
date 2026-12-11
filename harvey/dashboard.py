"""Harvey Local FastAPI entrypoint — mounts local AI APIs and serves the React dashboard."""

from __future__ import annotations

from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from harvey.api import company, emails, pipeline, products, prospects, replies, system
from harvey.db.session import init_db_sync
from harvey.local_ai.gateway import GatewayValidationError
from harvey.local_ai.ollama_client import ExternalHostForbidden
from harvey.paths import FRONTEND_DIST_DIR, LEGACY_WEB_DIR
from harvey.queue.worker import QueueWorker

_worker = QueueWorker()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db_sync()
    _worker.start()
    try:
        yield
    finally:
        await _worker.stop()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Harvey Local — Multi-Product AI Sales Agent",
        version="0.3.1-local",
        lifespan=lifespan,
    )

    @app.exception_handler(ExternalHostForbidden)
    async def handle_external_host(_req: Request, exc: ExternalHostForbidden):
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    @app.exception_handler(GatewayValidationError)
    async def handle_gateway_validation(_req: Request, exc: GatewayValidationError):
        return JSONResponse(status_code=502, content={"detail": f"Local model structured output validation failed: {exc}"})

    @app.exception_handler(ValueError)
    async def handle_value_error(_req: Request, exc: ValueError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    allowed_origins = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:5555",
        "http://localhost:5555",
    ]
    space_host = os.environ.get("SPACE_HOST", "").strip()
    if space_host:
        allowed_origins.append(f"https://{space_host}")
    extra_origins = os.environ.get("HARVEY_ALLOWED_ORIGINS", "")
    for origin in extra_origins.split(","):
        cleaned = origin.strip()
        if cleaned and cleaned not in allowed_origins:
            allowed_origins.append(cleaned)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(company.router)
    app.include_router(products.router)
    app.include_router(prospects.router)
    app.include_router(pipeline.router)
    app.include_router(emails.router)
    app.include_router(replies.router)
    app.include_router(system.router)

    # Keep Harvey v0.3.0's legacy UI fonts & reference files accessible cleanly
    if LEGACY_WEB_DIR.exists():
        legacy_fonts = LEGACY_WEB_DIR / "fonts"
        if legacy_fonts.exists():
            app.mount("/static/fonts", StaticFiles(directory=str(legacy_fonts)), name="legacy-fonts")
        app.mount("/legacy-static", StaticFiles(directory=str(LEGACY_WEB_DIR)), name="legacy-static")

    @app.get("/legacy", include_in_schema=False)
    async def legacy_ui_reference():
        idx = LEGACY_WEB_DIR / "index.html"
        if idx.exists():
            html = idx.read_text(encoding="utf-8").replace("/static/", "/legacy-static/")
            return HTMLResponse(html)
        return HTMLResponse("<h1>Legacy UI reference not found</h1>", status_code=404)

    assets_dir = FRONTEND_DIST_DIR / "assets"
    fonts_dir = FRONTEND_DIST_DIR / "fonts"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")
    if fonts_dir.exists():
        app.mount("/fonts", StaticFiles(directory=str(fonts_dir)), name="frontend-fonts")

    @app.get("/", include_in_schema=False)
    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str = ""):
        if full_path.startswith("api/"):
            return HTMLResponse("Not found", status_code=404)
        dist_index = FRONTEND_DIST_DIR / "index.html"
        if dist_index.exists():
            return FileResponse(dist_index, headers={"Cache-Control": "no-store"})
        return HTMLResponse(
            "<h2>Harvey Local API is running</h2>"
            "<p>Build the React frontend with <code>cd frontend && npm run build</code> "
            "or run Vite dev server on <code>http://localhost:5173</code>.</p>"
        )

    return app


app = create_app()
