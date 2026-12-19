"""FinSight AI: FastAPI backend and web UI.

Run with:  uvicorn app.main:app --reload
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.routes import router
from core.config import BASE_DIR, get_settings
from database import repository
from database.db import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("azure").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("finsight")

# React build output (npm run build in frontend/).
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    interrupted = repository.fail_interrupted_reports()
    if interrupted:
        logger.warning("Marked %d interrupted report(s) as failed", interrupted)

    settings = get_settings()
    if settings.search_endpoint and settings.search_api_key:
        try:
            from vectorstore.create_index import ensure_index

            ensure_index()
        except Exception:  # noqa: BLE001 - the UI still loads; uploads will report the error
            logger.exception("Could not verify the Azure AI Search index")
    else:
        logger.warning("Azure AI Search is not configured; uploads and chat will fail")
    yield


app = FastAPI(title="FinSight AI", version="1.0.0", lifespan=lifespan)
app.include_router(router)

if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    """Serve the React app; client-side routes all resolve to index.html."""
    if path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found.")
    index = FRONTEND_DIST / "index.html"
    if not index.exists():
        return HTMLResponse(
            "<h1>FinSight API is running</h1><p>Build the web app with "
            "<code>cd frontend && npm install && npm run build</code>, "
            "or run <code>npm run dev</code> and open http://localhost:5173.</p>"
        )
    return FileResponse(index)
