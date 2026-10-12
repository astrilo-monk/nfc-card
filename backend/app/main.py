import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.routers import admin, analytics, auth, businesses, google, public, reviews
from app.services.jobs import mark_interrupted_jobs, purge_expired


class JsonFormatter(logging.Formatter):
    def format(self, record):
        out = {"ts": self.formatTime(record), "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        for k in ("request_id", "method", "path", "status", "ms"):
            if hasattr(record, k):
                out[k] = getattr(record, k)
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out)


def _setup_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    # Request URLs can carry OAuth codes/state; we log our own access line without query strings.
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("httpx").setLevel(logging.WARNING)


log = logging.getLogger("app")


async def _purge_daily():
    # A host that never restarts would otherwise never clean up (only startup ran the purge).
    while True:
        await asyncio.sleep(86400)
        try:
            log.info("retention purge: %s", await run_in_threadpool(purge_expired))
        except Exception:
            log.exception("retention purge failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    if get_settings().environment != "test":
        _setup_logging()
        mark_interrupted_jobs()
        log.info("retention purge: %s", purge_expired())
        task = asyncio.create_task(_purge_daily())
    yield
    if task:
        task.cancel()


settings = get_settings()
app = FastAPI(title="ReviewPilot API", version="1.0.0", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-Requested-With"],
)
# Slow mobile networks: the app's JS/CSS shrink to about a third.
# ponytail: compressed per request; pre-compress at build time if CPU ever matters.
app.add_middleware(GZipMiddleware, minimum_size=1024)

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@app.middleware("http")
async def guard_and_log(request: Request, call_next):
    # CSRF: browsers can't add a custom header cross-site without a CORS preflight, which our CORS
    # policy refuses for unknown origins. Combined with SameSite=Lax cookies this blocks forged requests.
    if request.method not in _SAFE_METHODS and request.url.path.startswith("/api/") \
            and request.headers.get("x-requested-with") != "fetch":
        return JSONResponse({"detail": "Missing X-Requested-With header"}, status_code=403)
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error", extra={"request_id": rid, "method": request.method, "path": request.url.path})
        response = JSONResponse({"detail": "Something went wrong. Please try again."}, status_code=500)
    response.headers["X-Request-ID"] = rid
    if request.url.path.startswith("/assets/") and response.status_code == 200:
        # Built files have a content hash in their name, so a browser can keep them forever.
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    log.info("request", extra={"request_id": rid, "method": request.method, "path": request.url.path,
                               "status": response.status_code, "ms": round((time.perf_counter() - start) * 1000)})
    return response


for r in (auth.router, admin.router, businesses.router, reviews.router, analytics.router, google.router, public.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


# Single-service deploys (e.g. one Render web service): serve the built React app from the API too,
# so the site and /api share one origin and one deployment.
_static = Path(settings.static_dir).resolve() if settings.static_dir else None
if _static and (_static / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        file = (_static / path).resolve()
        if path and file.is_file() and _static in file.parents:
            return FileResponse(file)
        return FileResponse(_static / "index.html", headers={"Cache-Control": "no-cache"})
