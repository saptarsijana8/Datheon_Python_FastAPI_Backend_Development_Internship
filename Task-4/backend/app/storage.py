"""Simple JSON-file storage for notification records.

All records live in one JSON file (a list of objects). A lock keeps
reads and writes from different threads from colliding.
"""
import json
import logging
import os
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from .config import get_log_file
from .schemas import JobStatus, NotificationRecord

logger = logging.getLogger("notify.storage")
_lock = threading.RLock()


class StorageError(Exception):
    """Raised when the log file cannot be read or written."""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _set_aside_corrupt_file(path: Path) -> None:
    """Rename an unusable log file so it is never overwritten silently."""
    backup = path.with_name(path.name + ".corrupt")
    try:
        os.replace(path, backup)
        logger.error("Log file was not a valid list of records. Moved it to %s", backup)
    except OSError:
        logger.exception("Could not move the corrupt log file")


def _keep_only_valid(items: list) -> list[dict]:
    """Return the entries that match the NotificationRecord schema, in the same order."""
    valid = []
    for item in items:
        try:
            valid.append(NotificationRecord.model_validate(item).model_dump(mode="json"))
        except ValidationError:
            pass  # skip the malformed entry
    return valid


def _repair_log_file(path: Path, valid: list[dict], skipped: int) -> None:
    """Save a copy of the original file, then rewrite it with only the valid records."""
    backup = path.with_name(path.name + ".corrupt")
    try:
        shutil.copy2(path, backup)
    except OSError:
        logger.exception("Could not back up the log file, so it was left unchanged")
        return
    logger.error("Skipped %d malformed entries. Original file copied to %s", skipped, backup)
    try:
        _write_all(valid)
    except StorageError:
        pass  # already logged; the valid records are still returned to the caller


def _read_all() -> list[dict]:
    path = get_log_file()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except UnicodeDecodeError:
        _set_aside_corrupt_file(path)
        return []
    except OSError as exc:
        logger.exception("Could not read log file")
        raise StorageError("Could not read the notification log.") from exc

    if not text.strip():
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, list):
        _set_aside_corrupt_file(path)
        return []

    records = _keep_only_valid(data)
    if len(records) != len(data):
        _repair_log_file(path, records, skipped=len(data) - len(records))
    return records


def _write_all(records: list[dict]) -> None:
    path = get_log_file()
    temp_path = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
        os.replace(temp_path, path)  # atomic swap, also works on Windows
    except OSError as exc:
        logger.exception("Could not write log file")
        raise StorageError("Could not write the notification log.") from exc


def add_notification(record: dict) -> None:
    with _lock:
        records = _read_all()
        records.append(record)
        _write_all(records)


def update_notification(job_id: str, **fields) -> dict | None:
    """Update one record and return it, or None if the job does not exist."""
    with _lock:
        records = _read_all()
        for record in records:
            if record.get("job_id") == job_id:
                record.update(fields)
                _write_all(records)
                return record
    return None


def get_notification(job_id: str) -> dict | None:
    with _lock:
        for record in _read_all():
            if record.get("job_id") == job_id:
                return record
    return None


def list_notifications() -> list[dict]:
    """All records, newest first (records are appended in submission order)."""
    with _lock:
        records = _read_all()
    return list(reversed(records))


def count_by_status(records: list[dict]) -> dict:
    counts = {status: 0 for status in JobStatus}
    for record in records:
        try:
            counts[JobStatus(record.get("status"))] += 1
        except ValueError:
            pass
    return {
        "total": len(records),
        "pending": counts[JobStatus.PENDING],
        "processing": counts[JobStatus.PROCESSING],
        "completed": counts[JobStatus.COMPLETED],
        "failed": counts[JobStatus.FAILED],
    }


def mark_interrupted_jobs() -> int:
    """Jobs left Pending/Processing by a restart can never finish, so mark them Failed."""
    unfinished = (JobStatus.PENDING.value, JobStatus.PROCESSING.value)
    with _lock:
        records = _read_all()
        changed = 0
        for record in records:
            if record.get("status") in unfinished:
                record["status"] = JobStatus.FAILED.value
                record["completed_at"] = now_iso()
                record["result"] = "Interrupted: the service restarted before this job finished."
                changed += 1
        if changed:
            _write_all(records)
    return changed
