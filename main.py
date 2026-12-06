"""DocuMind-X API entry point.

Local development
-----------------
    python -m uvicorn main:app --reload --port 8001

Production / single process
---------------------------
    python main.py          # serves the API *and* the built React app from ./dist

The SQLite database, schema migrations and demo accounts are created
automatically on startup, so no manual initialisation step is required.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import config
from auth import seed_demo_users
from db import init_db
from routes import ROUTERS

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger("documind")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.ensure_dirs()
    result = init_db()
    created = seed_demo_users()
    app.state.database = result
    logger.info(
        "DocuMind-X database ready at %s (migrations applied: %s)",
        result.get("database"),
        result.get("applied_migrations") or "none",
    )
    if created:
        logger.info("Demo accounts available: %s", ", ".join(created))
    if not config.GEMINI_ENABLED:
        logger.warning(
            "GEMINI_API_KEY is not configured: audits use the labelled deterministic "
            "rules engine until a key is supplied."
        )
    if config.JWT_SECRET_IS_DEFAULT:
        logger.warning(
            "JWT_SECRET_KEY is not configured: a development secret is in use. "
            "Set it before sharing the deployment."
        )
    yield


app = FastAPI(
    title=f"{config.APP_NAME} API",
    version=config.APP_VERSION,
    description=config.APP_TAGLINE,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

for router in ROUTERS:
    app.include_router(router, prefix="/api")


@app.get("/api", include_in_schema=False)
def api_index() -> dict:
    return {
        "app": config.APP_NAME,
        "version": config.APP_VERSION,
        "docs": "/docs",
        "health": "/api/health",
    }


def _mount_frontend(application: FastAPI) -> None:
    """Serve the built React bundle when it exists (single-container deploys)."""
    index_file = config.STATIC_DIR / "index.html"
    if not index_file.exists():
        return
    assets_dir = config.STATIC_DIR / "assets"
    if assets_dir.is_dir():
        application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @application.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path in {"api", "docs", "redoc", "openapi.json"}:
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (config.STATIC_DIR / full_path).resolve()
        try:
            candidate.relative_to(config.STATIC_DIR)
        except ValueError:
            raise HTTPException(status_code=404, detail="Not found") from None
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index_file)


_mount_frontend(app)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8001")))
