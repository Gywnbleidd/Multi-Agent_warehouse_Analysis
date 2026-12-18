import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from config import settings
from database import test_snowflake_connection
from router import data, health, investigations, rag

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))



@asynccontextmanager
async def lifespan(app: FastAPI):
    snowflake_ok = await test_snowflake_connection()
    app.state.snowflake_ready = snowflake_ok
    if snowflake_ok:
        logger.info("Snowflake connection verified on startup.")
    else:
        logger.warning("Snowflake connection failed on startup. Check .env credentials.")
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

# API routers (JSON endpoints)
app.include_router(health.router)
app.include_router(data.router)
app.include_router(rag.router)
app.include_router(investigations.router)


# Frontend page routes (HTML templates)
@app.get("/", response_class=HTMLResponse)
async def serve_dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="dashboard.html")


@app.get("/history", response_class=HTMLResponse)
async def history_page(request: Request):
    return templates.TemplateResponse(request=request, name="history.html")


@app.get("/investigate", response_class=HTMLResponse)
async def investigate_page(request: Request):
    return templates.TemplateResponse(request=request, name="investigate.html")