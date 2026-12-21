"""RECCORD DB FastAPI application + static frontend."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.auth import router as auth_router
from app.api.objects import router as objects_router
from app.api.narrations import router as narrations_router
from app.api.workers import router as workers_router
from app.api.roles import router as roles_router
from app.api.elections import router as elections_router
from app.api.grid import router as grid_router
from app.api.hosts import router as hosts_router
from app.api.media import router as media_router
from app.api.entitlements import router as entitlements_router
from app.api.forms import router as forms_router
from app.api.notifications import router as notifications_router
import app.core.audit  # noqa: F401  registers the audit listeners
from app.api.sessions import router as sessions_router
from app.api.worker_tools import router as worker_tools_router
from app.api.org_admin import router as org_admin_router
from app.api.me import router as me_router
from app.api.reader import router as reader_router
from app.api.cortex import router as cortex_router
from app.core.schema import initialize_schema
from app.core.config import settings

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
FRONTEND_ROOT = REPO_ROOT if (REPO_ROOT / "index.html").exists() else BACKEND_DIR


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_schema()
    yield


_is_prod = settings.environment == "production"
app = FastAPI(
    title="RECCORD DB",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.app_origin],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(objects_router)
app.include_router(narrations_router)
app.include_router(workers_router)
app.include_router(roles_router)
app.include_router(elections_router)
app.include_router(grid_router)
app.include_router(hosts_router)
app.include_router(media_router)
app.include_router(entitlements_router)
app.include_router(forms_router)
app.include_router(notifications_router)
app.include_router(sessions_router)
app.include_router(worker_tools_router)
app.include_router(org_admin_router)
app.include_router(me_router)
app.include_router(reader_router)
app.include_router(cortex_router)


@app.get("/ping")
def ping():
    return {"ok": True}


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


if (FRONTEND_ROOT / "css").is_dir():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_ROOT / "css")), name="css")
if (FRONTEND_ROOT / "js").is_dir():
    app.mount("/js", StaticFiles(directory=str(FRONTEND_ROOT / "js")), name="js")
if (FRONTEND_ROOT / "pages").is_dir():
    app.mount("/pages", StaticFiles(directory=str(FRONTEND_ROOT / "pages"), html=True), name="pages")
if (FRONTEND_ROOT / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_ROOT / "assets")), name="assets")


@app.get("/sw.js")
def service_worker():
    return FileResponse(
        FRONTEND_ROOT / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@app.get("/manifest.webmanifest")
def web_manifest():
    return FileResponse(FRONTEND_ROOT / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/")
def serve_index():
    index = FRONTEND_ROOT / "index.html"
    if index.is_file():
        return FileResponse(index)
    return {"service": "RECCORD DB", "health": "/health", "docs": "/docs"}
