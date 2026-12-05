# Notification Microservice with Background Processing & Docker

**Daethon Internship – Task 4: Microservice with Background Tasks & Docker**

A FastAPI microservice that accepts notification requests, processes them in the background, limits how often clients can call it, and runs in Docker. A Streamlit dashboard called **NOTIFY / CORE** lets you send notifications and watch the jobs.

> **Important:** Delivery is **simulated**. The service never sends a real email. It demonstrates background processing, not email delivery.

---

## 1. Project overview

You submit a notification (recipient, subject, message). The API answers immediately with a job ID while a background task "delivers" it. The job moves through `Pending → Processing → Completed` (or `Failed`), and every record is saved to a JSON log file. The dashboard reads everything from the backend, so all numbers on screen are real.

## 2. Problem statement

A web API should not make users wait while slow work (such as sending an email) happens. It should also protect itself from clients that send too many requests, and it should be easy to run the same way on any computer.

## 3. Objectives

- Build a REST API with FastAPI.
- Run slow work after the response using FastAPI `BackgroundTasks`.
- Limit `/notify` with SlowAPI (HTTP 429 when exceeded).
- Package the backend with a multi-stage Dockerfile and run both services with Docker Compose.
- Connect a Streamlit frontend to the API.
- Test the API with Pytest.

## 4. Features

- Five API endpoints (see section 13).
- Simulated email delivery with a configurable delay.
- Job statuses: Pending, Processing, Completed, Failed.
- Notification history stored in a local JSON file. Missing, empty or corrupt files are handled safely, and malformed entries are skipped while valid records are kept (a backup copy is saved as `notifications.json.corrupt`).
- Rate limit of 5 requests per minute per client IP on `POST /notify`.
- Friendly error messages (no stack traces are ever sent to the user).
- Four-page dashboard: Overview, Send Notification, Job Monitor, System & Limits.
- Job Monitor has an optional auto-refresh switch (off by default) and a one-click copy box for the job ID.
- Docker-inspired design, responsive on desktop, tablet and mobile.
- Backend logs kept in a Docker named volume.

## 5. Technology stack

| Area | Tools |
|---|---|
| Backend | Python 3.11+, FastAPI, Uvicorn, Pydantic, SlowAPI |
| Frontend | Streamlit, Requests, custom CSS (DM Sans / DM Mono) |
| Containers | Docker, Docker Compose, multi-stage Dockerfile |
| Testing | Pytest, FastAPI TestClient, curl / Postman |

## 6. Project directory structure

```text
Task-4/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py          # FastAPI app and endpoints
│   │   ├── background.py    # Simulated delivery run as a background task
│   │   ├── limiter.py       # SlowAPI setup and the 429 response
│   │   ├── schemas.py       # Pydantic request/response models
│   │   ├── config.py        # Settings read from environment variables
│   │   └── storage.py       # JSON log file reading and writing
│   ├── logs/.gitkeep
│   ├── requirements.txt         # Runtime dependencies
│   ├── requirements-dev.txt     # Runtime + test dependencies
│   └── Dockerfile               # Multi-stage backend image
├── frontend/
│   ├── .streamlit/config.toml
│   ├── streamlit_app.py
│   ├── requirements.txt
│   └── Dockerfile
├── tests/
│   ├── __init__.py
│   └── test_api.py
├── .github/workflows/tests.yml
├── docker-compose.yml
├── pytest.ini
├── .dockerignore
├── .gitignore
├── .env.example
├── README.md
└── LICENSE
```

Small additions to the suggested layout: `config.py` and `storage.py` (to keep `main.py` short), `requirements-dev.txt` (so test tools stay out of the Docker image), `frontend/Dockerfile` (the frontend needs its own image in Compose), `pytest.ini` (so tests can import the backend), and `frontend/.streamlit/config.toml` (theme and no usage-stats prompt).

## 7. Architecture and workflow

```text
Streamlit dashboard (8501)  --HTTP-->  FastAPI backend (8000)  -->  logs/notifications.json
```

What happens on `POST /notify`:

1. Pydantic validates the request (bad data gets HTTP 422).
2. SlowAPI checks the client's rate limit (too many requests get HTTP 429).
3. A unique job ID is created and a record with status `Pending` is saved.
4. The processing function is added to FastAPI `BackgroundTasks`.
5. The API returns **HTTP 202** with the job ID straight away.
6. After the response is sent, the background task sets `Processing`, waits for the simulated delay, then sets `Completed` (or `Failed`) and stores the completion time and result.

Notes:

- **Failed jobs:** to demonstrate the Failed status, any recipient ending in `@fail.example.com` always fails. Unexpected errors also mark the job Failed with a generic message.
- **Restarts:** if the backend stops while a job is Pending or Processing, that job can never finish. On the next start it is marked Failed.
- **Rate limit and Docker:** the limit is per client IP. When the dashboard runs, every request to `/notify` comes from the dashboard, so all dashboard users share one limit.

## 8. Installation

Requirements: Windows 10/11, Python 3.11, PowerShell, VS Code, and Docker Desktop (only for the Docker method).

**Clone the repository**

```powershell
git clone https://github.com/saptarsijana8/Datheon_Python_FastAPI_Backend_Development_Internship/tree/465cfdf7f3fcef83a022a0b78210dc339f0c22a8/Task-4

cd Task-4
```

If PowerShell refuses to activate a virtual environment, allow scripts for the current window only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### Backend installation

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cd ..
```

### Frontend installation

Use a separate terminal and a separate virtual environment.

```powershell
cd frontend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

## 9. Running the backend locally (Method 1)

From the project root, in the backend terminal:

```powershell
cd backend
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- API: <http://localhost:8000>
- Swagger UI: <http://localhost:8000/docs>

Optional settings (set them before starting Uvicorn, in the same terminal):

```powershell
$env:NOTIFY_RATE_LIMIT = "10/minute"
$env:PROCESSING_DELAY_SECONDS = "2"
```

The application has sensible defaults, so these are not required.

## 10. Running the frontend locally (Method 1)

Start the backend first. Then, in a second terminal:

```powershell
cd frontend
.\venv\Scripts\Activate.ps1
streamlit run streamlit_app.py
```

Open <http://localhost:8501>. If your backend is not on `http://localhost:8000`, set it first:

```powershell
$env:BACKEND_URL = "http://localhost:8000"
```

Run `streamlit` from inside the `frontend` folder so it finds the theme file. If the backend is not running, the dashboard shows a clear message instead of crashing.

## 11. Running with Docker Compose (Method 2)

Start Docker Desktop, then from the project root:

```powershell
Copy-Item .env.example .env      # optional: change the defaults
docker compose up --build
```

Run in the background instead with `docker compose up --build -d`.

| What | URL |
|---|---|
| Dashboard | <http://localhost:8501> |
| Backend API | <http://localhost:8000> |
| Swagger UI | <http://localhost:8000/docs> |

Useful commands:

```powershell
docker compose ps                 # state and health of both services
docker compose logs backend       # backend logs
docker compose down               # stop and remove containers (logs volume is kept)
docker compose down -v            # also delete the logs volume (history is lost)
```

How it is set up:

- The dashboard reaches the backend at `http://backend:8000` (the Compose service name), not `localhost`.
- Notification history is stored in the named volume `notification-logs`, so it survives `docker compose down` and container re-creation.
- The backend starts first; the dashboard waits until the backend health check passes.
- Ports are published only on `127.0.0.1`, containers run as a non-root user with all Linux capabilities dropped, nothing runs privileged, and each service has CPU/memory limits.

## 12. Environment variables

See `.env.example`. Docker Compose reads a `.env` file in the project root. Local runs do not read `.env`; use `$env:NAME = "value"` in PowerShell instead.

| Variable | Default | Used by | Meaning |
|---|---|---|---|
| `APP_ENV` | `development` | backend | Name shown in service information |
| `NOTIFY_RATE_LIMIT` | `5/minute` | backend | Limit for `POST /notify` |
| `PROCESSING_DELAY_SECONDS` | `5` | backend | Simulated delivery time |
| `LOG_FILE_PATH` | `backend/logs/notifications.json` | backend | Where records are stored |
| `BACKEND_URL` | `http://localhost:8000` | frontend | Address the dashboard calls |
| `PUBLIC_API_URL` | `http://localhost:8000` | frontend | Address shown for browser/curl use |

## 13. API endpoint documentation

| Method | Endpoint | Description | Success |
|---|---|---|---|
| GET | `/` | Welcome message and service information | 200 |
| GET | `/health` | Backend health | 200 |
| POST | `/notify` | Queue a notification | 202 |
| GET | `/notifications` | History, newest first, with status counts | 200 |
| GET | `/notifications/{job_id}` | One job | 200 / 404 |

**POST /notify**

Request body:

```json
{
  "recipient": "student@example.com",
  "subject": "Welcome",
  "message": "Hello from the notification service."
}
```

Limits: recipient up to 254 characters and a valid-looking email; subject 1–150 characters; message 1–2000 characters.

Response (202):

```json
{
  "job_id": "c9f698dc-dffb-4cc2-b55e-1b4dfab59789",
  "status": "Pending",
  "message": "Notification queued for background processing.",
  "submitted_at": "2026-11-28T15:47:47+00:00"
}
```

Other responses: `422` for invalid data (a list of field messages), `429` when the rate limit is exceeded (with a `Retry-After` header).

**Try it from PowerShell** (works in Windows PowerShell and PowerShell 7):

```powershell
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod -Method Post -Uri http://localhost:8000/notify -ContentType "application/json" -Body '{"recipient":"you@example.com","subject":"Hello","message":"Test"}'
Invoke-RestMethod http://localhost:8000/notifications
```

You can also use Postman, curl from Git Bash, or the Swagger UI at `/docs`.

## 14. Testing

From the project root, with the backend virtual environment active:

```powershell
.\backend\venv\Scripts\Activate.ps1
pytest -v
```

The tests use a temporary log file, a zero delay and a reset rate-limit counter, so they are repeatable and need neither Docker nor a running server. They cover: root and health endpoints, valid and invalid submissions, history (including malformed log entries), single-job lookup, the Pending → Processing → Completed/Failed flow, error handling that hides internal details, restart recovery, and the 429 response.

The same tests run in GitHub Actions on every push and pull request (`.github/workflows/tests.yml`).

## 15. Screenshots

Add your own screenshots to a `docs/screenshots/` folder and link them here.

| Page | Screenshot |
|---|---|
| Overview | *placeholder – add `overview.png`* |
| Send Notification | *placeholder – add `send-notification.png`* |
| Job Monitor | *placeholder – add `job-monitor.png`* |
| System & Limits | *placeholder – add `system-limits.png`* |
| Swagger UI (`/docs`) | *placeholder – add `swagger.png`* |

## 16. Future improvements

- Store records in a database (for example SQLite) instead of a JSON file, with pagination.
- Use a real task queue for work that must survive restarts.
- Add real email delivery through a provider.
- Add authentication and per-user rate limits.


