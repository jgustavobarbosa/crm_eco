import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.brand import brand_css, brand_js, get_brand
from app.config import get_alert_settings, get_settings
from app.db import get_engine
from app.routers import auth, communications, execution, insights, opportunities, projects, tracking, users

log = logging.getLogger("crm")
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def _alerts_loop(stop: threading.Event) -> None:
    from app.worker import run_once

    interval = get_alert_settings().interval_seconds
    while not stop.is_set():
        try:
            run_once()
        except Exception:  # noqa: BLE001 - o loop não pode morrer
            log.exception("Falha ao processar alertas no processo web")
        stop.wait(interval)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()  # falha cedo se JWT_SECRET estiver ausente
    get_brand()  # falha cedo se BRAND for inválida
    stop = threading.Event()
    if settings.run_alerts_in_web:
        threading.Thread(target=_alerts_loop, args=(stop,), daemon=True, name="alerts").start()
        log.info("Alertas rodando dentro do serviço web (RUN_ALERTS_IN_WEB=true)")
    yield
    stop.set()


app = FastAPI(title="CRM", version="1.1.0", lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi.json")):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/healthz", tags=["infra"])
def healthz():
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        return JSONResponse({"status": "erro", "database": "indisponível"}, status_code=503)
    return {"status": "ok", "database": "ok"}


@app.get("/brand.js", include_in_schema=False)
def brand_script():
    return Response(brand_js(get_brand()), media_type="application/javascript",
                    headers={"Cache-Control": "no-cache"})


@app.get("/brand.css", include_in_schema=False)
def brand_style():
    return Response(brand_css(get_brand()), media_type="text/css", headers={"Cache-Control": "no-cache"})


for r in (auth.router, users.router, projects.router, opportunities.router, tracking.router, insights.router,
          communications.router, execution.router):
    app.include_router(r)

app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
