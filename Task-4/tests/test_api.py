"""API tests. They use a temporary log file and never need Docker."""
import json
import os
from types import SimpleNamespace
from uuid import UUID

# Fixed before the app is imported, so the rate-limit test is repeatable.
os.environ["NOTIFY_RATE_LIMIT"] = "5/minute"

import pytest
from fastapi.testclient import TestClient

from app import background, storage
from app.limiter import limiter
from app.main import app


@pytest.fixture
def log_file(tmp_path, monkeypatch):
    path = tmp_path / "notifications.json"
    monkeypatch.setenv("LOG_FILE_PATH", str(path))
    monkeypatch.setenv("PROCESSING_DELAY_SECONDS", "0")
    return path


@pytest.fixture
def client(log_file):
    limiter.reset()  # every test starts with a clean rate-limit counter
    yield TestClient(app)
    limiter.reset()


def make_payload(**overrides):
    payload = {
        "recipient": "student@example.com",
        "subject": "Welcome",
        "message": "Hello from the notification service.",
    }
    payload.update(overrides)
    return payload


# ---------- Root and health ----------

def test_root_returns_service_information(client):
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "Notification Microservice"
    assert body["rate_limit"]["notify"] == "5/minute"
    assert body["background_processing"]["engine"] == "FastAPI BackgroundTasks"
    assert "POST /notify" in body["endpoints"]


def test_health_reports_healthy(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["timestamp"]


# ---------- Submitting notifications ----------

def test_notify_accepts_valid_request(client, log_file):
    response = client.post("/notify", json=make_payload())
    assert response.status_code == 202
    body = response.json()
    UUID(body["job_id"])  # raises if it is not a valid UUID
    assert body["status"] == "Pending"
    assert "queued" in body["message"].lower()
    assert body["submitted_at"]

    saved = json.loads(log_file.read_text(encoding="utf-8"))
    assert [record["job_id"] for record in saved] == [body["job_id"]]


@pytest.mark.parametrize(
    "payload, bad_field",
    [
        ({"subject": "Hi", "message": "Hello"}, "recipient"),
        (make_payload(recipient="not-an-email"), "recipient"),
        (make_payload(subject="   "), "subject"),
        (make_payload(message=""), "message"),
        (make_payload(message="x" * 2001), "message"),
    ],
)
def test_notify_rejects_invalid_data(client, log_file, payload, bad_field):
    response = client.post("/notify", json=payload)
    assert response.status_code == 422
    fields = [error["field"] for error in response.json()["errors"]]
    assert bad_field in fields
    assert not log_file.exists()  # nothing is saved for invalid requests


def test_validation_errors_hide_internal_details(client):
    response = client.post("/notify", json=make_payload(recipient="bad"))
    assert response.status_code == 422
    assert "pattern" not in response.text.lower()
    assert "Enter a valid email address." in response.text


# ---------- Notification history ----------

def test_history_is_empty_without_log_file(client, log_file):
    assert not log_file.exists()
    response = client.get("/notifications")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 0
    assert body["notifications"] == []
    assert body["summary"]["total"] == 0


def test_history_lists_jobs_newest_first_with_summary(client):
    ids = [
        client.post("/notify", json=make_payload(subject=f"Message {n}")).json()["job_id"]
        for n in range(3)
    ]
    body = client.get("/notifications").json()
    assert body["count"] == 3
    assert [item["job_id"] for item in body["notifications"]] == list(reversed(ids))
    assert body["summary"]["completed"] == 3
    assert body["summary"]["total"] == 3


def test_history_survives_empty_and_corrupt_log_files(client, log_file):
    log_file.write_text("", encoding="utf-8")
    assert client.get("/notifications").json()["count"] == 0

    log_file.write_text("{ this is not json", encoding="utf-8")
    response = client.get("/notifications")
    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert log_file.with_name(log_file.name + ".corrupt").exists()  # kept, not overwritten


def make_record(job_id, **overrides):
    record = {
        "job_id": job_id,
        "recipient": "saved@example.com",
        "subject": f"Subject {job_id}",
        "message": "Saved earlier.",
        "status": "Completed",
        "submitted_at": "2026-01-01T00:00:00+00:00",
        "completed_at": "2026-01-01T00:00:05+00:00",
        "result": "Simulated delivery completed. No real email was sent.",
    }
    record.update(overrides)
    return record


def test_malformed_entries_are_skipped_and_valid_records_kept(client, log_file):
    good_old = make_record("good-old")
    good_new = make_record("good-new", submitted_at="2026-01-02T00:00:00+00:00")
    entries = [
        good_old,
        "just a string",
        {"job_id": "missing-fields"},
        make_record("bad-status", status="Exploded"),
        make_record("bad-type", subject=123),
        None,
        42,
        good_new,
    ]
    original_text = json.dumps(entries)
    log_file.write_text(original_text, encoding="utf-8")

    response = client.get("/notifications")
    assert response.status_code == 200
    body = response.json()
    assert [item["job_id"] for item in body["notifications"]] == ["good-new", "good-old"]
    assert body["count"] == 2
    assert body["summary"]["completed"] == 2

    # A copy of the original file is kept, and the log now holds only valid records.
    backup = log_file.with_name(log_file.name + ".corrupt")
    assert backup.read_text(encoding="utf-8") == original_text
    saved = json.loads(log_file.read_text(encoding="utf-8"))
    assert [record["job_id"] for record in saved] == ["good-old", "good-new"]

    # Lookups ignore the malformed entries, and new jobs can still be added.
    assert client.get("/notifications/good-old").status_code == 200
    assert client.get("/notifications/bad-status").status_code == 404
    assert client.post("/notify", json=make_payload()).status_code == 202
    assert client.get("/notifications").json()["count"] == 3


def test_log_file_that_is_not_a_list_is_set_aside(client, log_file):
    log_file.write_text(json.dumps({"job_id": "not-a-list"}), encoding="utf-8")
    response = client.get("/notifications")
    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert log_file.with_name(log_file.name + ".corrupt").exists()


def test_log_file_with_invalid_text_encoding_is_set_aside(client, log_file):
    log_file.write_bytes(b"\xff\xfe not valid utf-8 \x00")
    response = client.get("/notifications")
    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert log_file.with_name(log_file.name + ".corrupt").exists()


def test_storage_failure_returns_generic_500(client, monkeypatch):
    def broken(*args, **kwargs):
        raise storage.StorageError("disk exploded at /secret/path")

    monkeypatch.setattr(storage, "list_notifications", broken)
    response = client.get("/notifications")
    assert response.status_code == 500
    assert "secret" not in response.text
    assert "unavailable" in response.json()["detail"]


# ---------- Individual jobs ----------

def test_get_job_returns_its_details(client):
    job_id = client.post("/notify", json=make_payload(subject="Details")).json()["job_id"]
    response = client.get(f"/notifications/{job_id}")
    assert response.status_code == 200
    job = response.json()
    assert job["job_id"] == job_id
    assert job["recipient"] == "student@example.com"
    assert job["subject"] == "Details"


def test_get_unknown_job_returns_404(client):
    response = client.get("/notifications/does-not-exist")
    assert response.status_code == 404
    assert response.json()["detail"] == "Notification not found."


# ---------- Background processing ----------

def test_background_task_completes_job(client):
    job_id = client.post("/notify", json=make_payload()).json()["job_id"]
    job = client.get(f"/notifications/{job_id}").json()
    assert job["status"] == "Completed"
    assert job["completed_at"] is not None
    assert "No real email was sent" in job["result"]


def test_job_is_processing_while_the_task_runs(client, monkeypatch):
    seen = []

    def fake_sleep(seconds):
        # Called by the background task in the middle of "delivery".
        job = storage.list_notifications()[0]
        seen.append(job["status"])

    monkeypatch.setattr(background, "time", SimpleNamespace(sleep=fake_sleep))
    job_id = client.post("/notify", json=make_payload()).json()["job_id"]

    assert seen == ["Processing"]
    assert client.get(f"/notifications/{job_id}").json()["status"] == "Completed"


def test_simulated_failure_marks_job_failed(client):
    job_id = client.post(
        "/notify", json=make_payload(recipient="user@fail.example.com")
    ).json()["job_id"]
    job = client.get(f"/notifications/{job_id}").json()
    assert job["status"] == "Failed"
    assert job["completed_at"] is not None
    assert "Simulated delivery failed" in job["result"]
    assert client.get("/notifications").json()["summary"]["failed"] == 1


def test_unexpected_error_marks_job_failed_without_leaking_details(client, monkeypatch):
    def explode(recipient):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(background, "_simulate_delivery", explode)
    job_id = client.post("/notify", json=make_payload()).json()["job_id"]
    job = client.get(f"/notifications/{job_id}").json()
    assert job["status"] == "Failed"
    assert "secret" not in json.dumps(job)
    assert job["result"] == "Processing failed due to an internal error."


def test_startup_marks_interrupted_jobs_as_failed(log_file):
    stuck = {
        "job_id": "stuck-job",
        "recipient": "a@example.com",
        "subject": "s",
        "message": "m",
        "status": "Processing",
        "submitted_at": "2026-01-01T00:00:00+00:00",
        "completed_at": None,
        "result": None,
    }
    storage.add_notification(stuck)
    with TestClient(app) as started_client:  # entering the context runs start-up code
        job = started_client.get("/notifications/stuck-job").json()
    assert job["status"] == "Failed"
    assert "restarted" in job["result"]


# ---------- Rate limiting ----------

def test_notify_is_rate_limited_after_five_requests(client):
    for _ in range(5):
        assert client.post("/notify", json=make_payload()).status_code == 202

    blocked = client.post("/notify", json=make_payload())
    assert blocked.status_code == 429
    body = blocked.json()
    assert "Too many requests" in body["detail"]
    assert body["limit"] == "5 per 1 minute"
    assert blocked.headers["Retry-After"] == "60"

    # The blocked request must not create a job.
    assert client.get("/notifications").json()["count"] == 5


def test_other_endpoints_are_not_rate_limited(client):
    for _ in range(5):
        client.post("/notify", json=make_payload())
    assert client.post("/notify", json=make_payload()).status_code == 429

    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200
    assert client.get("/notifications").status_code == 200


def test_rate_limit_counter_can_be_reset(client):
    for _ in range(6):
        client.post("/notify", json=make_payload())
    limiter.reset()
    assert client.post("/notify", json=make_payload()).status_code == 202
