from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.api.routers.health import router as health_router
from app.core.config import settings
from app.db import create_all
from app.services.task_queue import start_worker, stop_worker

app = FastAPI(title=settings.app_name, version=settings.app_version)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health check lives outside the /api prefix so load-balancers and probes can reach it
app.include_router(health_router)
app.include_router(api_router, prefix=settings.api_prefix)

static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.on_event("startup")
def on_startup() -> None:
    create_all()
    start_worker()


@app.on_event("shutdown")
def on_shutdown() -> None:
    stop_worker()


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")
