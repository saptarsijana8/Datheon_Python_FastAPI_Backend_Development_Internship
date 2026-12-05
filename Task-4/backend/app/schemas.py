"""Pydantic models for requests and responses."""
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class JobStatus(str, Enum):
    PENDING = "Pending"
    PROCESSING = "Processing"
    COMPLETED = "Completed"
    FAILED = "Failed"


class NotificationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    recipient: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    subject: str = Field(min_length=1, max_length=150)
    message: str = Field(min_length=1, max_length=2000)


class NotifyResponse(BaseModel):
    job_id: str
    status: JobStatus
    message: str
    submitted_at: str


class NotificationRecord(BaseModel):
    job_id: str
    recipient: str
    subject: str
    message: str
    status: JobStatus
    submitted_at: str
    completed_at: str | None = None
    result: str | None = None


class StatusSummary(BaseModel):
    total: int = 0
    pending: int = 0
    processing: int = 0
    completed: int = 0
    failed: int = 0


class NotificationList(BaseModel):
    count: int
    summary: StatusSummary
    notifications: list[NotificationRecord]


class RateLimitInfo(BaseModel):
    notify: str


class BackgroundInfo(BaseModel):
    engine: str
    simulated_delay_seconds: float
    storage: str


class ServiceInfo(BaseModel):
    service: str
    version: str
    message: str
    environment: str
    docs_url: str
    rate_limit: RateLimitInfo
    background_processing: BackgroundInfo
    endpoints: list[str]


class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: str
