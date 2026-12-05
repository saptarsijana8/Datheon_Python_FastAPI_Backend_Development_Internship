"""Background processing of notifications (simulated email delivery)."""
import logging
import time
import uuid

from . import storage
from .config import FAILURE_TEST_DOMAIN, get_processing_delay
from .schemas import JobStatus, NotificationRequest

logger = logging.getLogger("notify.background")

SUCCESS_RESULT = "Simulated delivery completed. No real email was sent."


class SimulatedDeliveryError(Exception):
    """A deliberate, simulated delivery failure."""


def create_notification(data: NotificationRequest) -> dict:
    """Create and save a new record with the initial Pending status."""
    record = {
        "job_id": str(uuid.uuid4()),
        "recipient": data.recipient,
        "subject": data.subject,
        "message": data.message,
        "status": JobStatus.PENDING.value,
        "submitted_at": storage.now_iso(),
        "completed_at": None,
        "result": None,
    }
    storage.add_notification(record)
    logger.info("Job %s queued", record["job_id"])
    return record


def _simulate_delivery(recipient: str) -> None:
    time.sleep(get_processing_delay())
    if recipient.lower().endswith("@" + FAILURE_TEST_DOMAIN):
        raise SimulatedDeliveryError("Simulated delivery failed: the recipient domain rejected the message.")


def _finish(job_id: str, status: JobStatus, result: str) -> None:
    storage.update_notification(
        job_id, status=status.value, completed_at=storage.now_iso(), result=result
    )


def process_notification(job_id: str) -> None:
    """Runs after the API response has been sent (FastAPI BackgroundTasks)."""
    try:
        record = storage.update_notification(job_id, status=JobStatus.PROCESSING.value)
        if record is None:
            logger.warning("Job %s not found, nothing to process", job_id)
            return
        _simulate_delivery(record["recipient"])
        _finish(job_id, JobStatus.COMPLETED, SUCCESS_RESULT)
        logger.info("Job %s completed", job_id)
    except SimulatedDeliveryError as exc:
        logger.info("Job %s failed (simulated)", job_id)
        _safe_finish_failed(job_id, str(exc))
    except Exception:
        logger.exception("Job %s failed unexpectedly", job_id)
        _safe_finish_failed(job_id, "Processing failed due to an internal error.")


def _safe_finish_failed(job_id: str, result: str) -> None:
    try:
        _finish(job_id, JobStatus.FAILED, result)
    except storage.StorageError:
        logger.error("Job %s could not be marked as Failed", job_id)
