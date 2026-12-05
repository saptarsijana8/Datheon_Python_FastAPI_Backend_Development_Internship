"""FastAPI notification microservice."""
import logging
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from . import storage
from .background import create_notification, process_notification
from .config import (
    SERVICE_NAME,
    SERVICE_VERSION,
    get_app_env,
    get_processing_delay,
)
from .limiter import NOTIFY_LIMIT, limiter, rate_limit_exceeded_handler
from .schemas import (
    HealthResponse,
    JobStatus,
    NotificationList,
    NotificationRecord,
    NotificationRequest,
    NotifyResponse,
    ServiceInfo,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("notify.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        interrupted = storage.mark_interrupted_jobs()
        if interrupted:
            logger.warning("Marked %d interrupted job(s) as Failed", interrupted)
    except storage.StorageError:
        logger.error("Could not check for interrupted jobs at start-up")
    yield


app = FastAPI(
    title=SERVICE_NAME,
    version=SERVICE_VERSION,
    description="Simulated notification service with background processing and rate limiting.",
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)


# ---------- Error handlers ----------

FIELD_MESSAGES = {
    "string_pattern_mismatch": "Enter a valid email address.",
    "string_too_short": "This field cannot be empty.",
    "missing": "This field is required.",
}


def _friendly_message(error: dict) -> str:
    error_type = error.get("type", "")
    if error_type == "string_too_long":
        limit = error.get("ctx", {}).get("max_length")
        return f"Must be at most {limit} characters."
    return FIELD_MESSAGES.get(error_type, "This value is not valid.")


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    errors = [
        {"field": str(error["loc"][-1]), "message": _friendly_message(error)}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"detail": "Invalid notification data.", "errors": errors},
    )


@app.exception_handler(storage.StorageError)
async def storage_error_handler(request: Request, exc: storage.StorageError):
    return JSONResponse(
        status_code=500,
        content={"detail": "The notification log is temporarily unavailable."},
    )


# ---------- Endpoints ----------

@app.get("/", response_model=ServiceInfo)
def root():
    return {
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "message": "Welcome. This is a simulated notification service; no real emails are sent.",
        "environment": get_app_env(),
        "docs_url": "/docs",
        "rate_limit": {"notify": NOTIFY_LIMIT},
        "background_processing": {
            "engine": "FastAPI BackgroundTasks",
            "simulated_delay_seconds": get_processing_delay(),
            "storage": "Local JSON log file",
        },
        "endpoints": [
            "GET /",
            "GET /health",
            "POST /notify",
            "GET /notifications",
            "GET /notifications/{job_id}",
        ],
    }


@app.get("/health", response_model=HealthResponse)
def health():
    return {"status": "healthy", "service": SERVICE_NAME, "timestamp": storage.now_iso()}


@app.post("/notify", response_model=NotifyResponse, status_code=202)
@limiter.limit(NOTIFY_LIMIT)
def notify(request: Request, data: NotificationRequest, background_tasks: BackgroundTasks):
    record = create_notification(data)
    background_tasks.add_task(process_notification, record["job_id"])
    return {
        "job_id": record["job_id"],
        "status": JobStatus.PENDING,
        "message": "Notification queued for background processing.",
        "submitted_at": record["submitted_at"],
    }


@app.get("/notifications", response_model=NotificationList)
def list_notifications():
    records = storage.list_notifications()
    return {
        "count": len(records),
        "summary": storage.count_by_status(records),
        "notifications": records,
    }


@app.get("/notifications/{job_id}", response_model=NotificationRecord)
def get_notification(job_id: str):
    record = storage.get_notification(job_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    return record
