import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.core import request_context
from app.services import scheduler
from app.services import push  # noqa: F401
from app.services.push.fcm import get_provider
from app.services.realtime import get_listener
from app.services.jobs import runner as job_runner

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_: FastAPI):
    scheduler.start()
    realtime_listener = get_listener()
    realtime_listener.start(asyncio.get_running_loop())
    job_runner.start_embedded()
    if settings.PUSH_ENABLED:
        logger.info(
            "push notifications enabled (FCM configured: %s)",
            get_provider().is_configured,
        )
    else:
        logger.info("push notifications disabled; in-app notifications unaffected")
    if settings.RAG_ENABLED:
        logger.info(
            "RAG enabled (OpenAI key configured: %s, embedding model: %s, answering model: %s)",
            bool(settings.OPENAI_API_KEY),
            settings.OPENAI_EMBEDDING_MODEL,
            settings.OPENAI_RAG_MODEL,
        )
    else:
        logger.info("RAG disabled; document question answering endpoints return 503")
    if settings.REALTIME_ENABLED:
        logger.info(
            "realtime enabled (SSE; heartbeat %ss, auth TTL %ss)",
            settings.REALTIME_HEARTBEAT_SECONDS,
            settings.REALTIME_AUTH_TTL_SECONDS,
        )
    else:
        logger.info("realtime disabled; the application falls back to fetch-on-load")
    yield
    realtime_listener.stop()
    await asyncio.to_thread(job_runner.stop_embedded)
    await scheduler.stop()


app = FastAPI(
    title="Constrix API",
    description="API for Constrix, the smart construction management platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip().rstrip("/") for origin in settings.CORS_ORIGINS.split(",") if origin.strip()],
    allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[request_context.HEADER, "Retry-After"],
)
request_context.install(app)

avatar_dir = Path(settings.UPLOAD_DIR).resolve() / "avatars"
avatar_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads/avatars", StaticFiles(directory=avatar_dir), name="avatars")


from app.api import api_router

app.include_router(api_router, prefix="/api/v1")


@app.get("/")
def root():
    return {"message": "Constrix API", "status": "running"}

@app.get("/health")
def health():
    return {"status": "healthy"}
