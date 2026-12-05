"""Central place for all backend settings.

Values come from environment variables, with safe defaults so the
project runs locally without any extra setup.
"""
import os
from pathlib import Path

SERVICE_NAME = "Notification Microservice"
SERVICE_VERSION = "1.0.0"

# backend/ folder (this file lives in backend/app/)
BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_LOG_FILE = BASE_DIR / "logs" / "notifications.json"

# Read once at start-up because the rate-limit decorator needs it at import time.
NOTIFY_RATE_LIMIT = os.getenv("NOTIFY_RATE_LIMIT", "5/minute")

# Recipients on this domain always fail, so the Failed status can be demonstrated.
FAILURE_TEST_DOMAIN = "fail.example.com"


def get_app_env() -> str:
    return os.getenv("APP_ENV", "development")


def get_log_file() -> Path:
    """Path of the JSON file that stores notification records."""
    return Path(os.getenv("LOG_FILE_PATH", str(DEFAULT_LOG_FILE)))


def get_processing_delay() -> float:
    """Seconds the simulated delivery takes (never negative)."""
    try:
        return max(0.0, float(os.getenv("PROCESSING_DELAY_SECONDS", "5")))
    except ValueError:
        return 5.0
