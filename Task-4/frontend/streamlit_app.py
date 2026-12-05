"""NOTIFY / CORE - Streamlit dashboard for the notification microservice.

The dashboard only talks to the backend over HTTP. All numbers shown here
come from backend responses; nothing is hardcoded sample data.
"""
import html
import os
import re
from datetime import datetime
from typing import NamedTuple

import requests
import streamlit as st

# URL the dashboard uses to reach the backend (inside Docker this is http://backend:8000).
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
# URL a person types in their own browser or terminal (shown for information only).
PUBLIC_API_URL = os.getenv("PUBLIC_API_URL", "http://localhost:8000").rstrip("/")

REQUEST_TIMEOUT_SECONDS = 5
PAGES = ["Overview", "Send Notification", "Job Monitor", "System & Limits"]
TABLE_ROW_LIMIT = 50
AUTO_REFRESH_SECONDS = 5
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

st.set_page_config(
    page_title="NOTIFY / CORE",
    page_icon=":material/notifications:",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Design system (Docker-inspired)
# ---------------------------------------------------------------------------

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=DM+Sans:wght@400;500;700&display=swap');

:root {
  --charcoal: #101010;
  --slate: #1D1D1D;
  --offwhite: #F5F2EE;
  --surface: #FFFDFA;
  --indigo: #6172FF;
  --indigo-hover: #3345D6;
  --green: #00E476;
  --border: #DDD4C9;
  --blue: #D1E4FF;
  --purple: #F3E5F6;
  --sans: "DM Sans", system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --mono: "DM Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", "Courier New", monospace;
}

/* ----- Page frame ----- */
html, body, [data-testid="stApp"], [data-testid="stAppViewContainer"] {
  background: var(--offwhite);
  color: var(--charcoal);
}
[data-testid="stApp"], [data-testid="stApp"] p, [data-testid="stApp"] label,
[data-testid="stApp"] input, [data-testid="stApp"] textarea, [data-testid="stApp"] button,
[data-testid="stApp"] li {
  font-family: var(--sans);
}
[data-testid="stMarkdownContainer"] { font-family: var(--sans); }
[data-testid="stHeader"], [data-testid="stToolbar"], #MainMenu, footer {
  display: none !important;
}
[data-testid="stMainBlockContainer"], .block-container {
  max-width: 1160px;
  padding: 1.25rem 1.25rem 3rem;
}

/* ----- Header ----- */
.nc-header {
  display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap;
  background: var(--charcoal); color: var(--offwhite);
  border-radius: 8px; padding: 0.85rem 1.25rem; margin-bottom: 0.75rem;
}
.nc-brand { display: flex; align-items: center; gap: 0.75rem; font-family: var(--mono); font-weight: 500; font-size: 1rem; letter-spacing: 0.04em; }
.nc-status { display: flex; align-items: center; gap: 0.5rem; font-family: var(--mono); font-size: 0.8rem; color: var(--offwhite); }
.nc-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--green); display: inline-block; flex: none; }
.nc-dot.off { background: transparent; border: 1.5px solid var(--border); }

/* ----- Navigation (Streamlit buttons) ----- */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-primaryFormSubmit"], [data-testid="stBaseButton-secondaryFormSubmit"] {
  border-radius: 6px; font-family: var(--sans); font-weight: 500; box-shadow: none;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--indigo); border: 1px solid var(--indigo); color: #FFFFFF;
}
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: var(--indigo-hover); border-color: var(--indigo-hover); color: #FFFFFF;
}
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"] {
  background: var(--surface); border: 1px solid var(--border); color: var(--charcoal);
}
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stBaseButton-secondaryFormSubmit"]:hover {
  border-color: var(--indigo); color: var(--indigo-hover); background: var(--surface);
}
[data-testid="stBaseButton-primary"]:focus-visible, [data-testid="stBaseButton-secondary"]:focus-visible,
[data-testid="stBaseButton-primaryFormSubmit"]:focus-visible {
  outline: 2px solid var(--indigo); outline-offset: 2px;
}

/* ----- Form controls ----- */
[data-testid="stForm"] {
  background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 1.25rem; box-shadow: none;
}
[data-testid="stWidgetLabel"] p { font-size: 0.85rem; font-weight: 500; color: var(--charcoal); }
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div {
  background: var(--surface) !important; border: 1px solid var(--border) !important;
  border-radius: 6px !important; box-shadow: none !important;
}
[data-baseweb="input"] input, [data-baseweb="textarea"] textarea { background: transparent !important; color: var(--charcoal); }
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within, [data-baseweb="select"] > div:focus-within {
  border-color: var(--indigo) !important;
}
[data-testid="stCode"] { border: 1px solid var(--border); border-radius: 6px; background: var(--surface); }
[data-testid="stCode"] pre, [data-testid="stCode"] code { background: var(--surface) !important; font-family: var(--mono) !important; font-size: 0.85rem; color: var(--charcoal); }
[data-testid="stExpander"] details { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; }

/* ----- Hero (dark section) ----- */
.nc-hero { background: var(--charcoal); color: var(--offwhite); border-radius: 8px; padding: 2.5rem 2rem; margin: 0.75rem 0 1.25rem; }
.nc-hero-title { font-size: clamp(2rem, 5.5vw, 3.4rem); line-height: 1.05; font-weight: 700; letter-spacing: -0.02em; margin: 0 0 0.5rem; color: var(--offwhite); }
.nc-hero-sub { font-size: clamp(1rem, 2.4vw, 1.25rem); color: var(--blue); margin: 0 0 1.5rem; }
.nc-badges { display: flex; flex-wrap: wrap; gap: 0.5rem; }
.nc-badge {
  display: inline-flex; align-items: center; gap: 0.5rem; font-family: var(--mono); font-size: 0.78rem;
  background: var(--slate); border: 1px solid rgba(245, 242, 238, 0.2); border-radius: 6px; padding: 0.35rem 0.65rem; color: var(--offwhite);
}

/* ----- Page titles and panels ----- */
.nc-page-title { font-size: 1.6rem; font-weight: 700; letter-spacing: -0.01em; margin: 0.5rem 0 0.25rem; }
.nc-page-lead { color: #4a4640; margin: 0 0 1rem; max-width: 70ch; }
.nc-section-title { font-weight: 700; font-size: 1.05rem; margin: 1.5rem 0 0.75rem; }
.nc-panel { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 1.1rem 1.25rem; }
.nc-panel-title { font-weight: 700; margin-bottom: 0.75rem; display: flex; align-items: center; gap: 0.5rem; }
.nc-grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap: 0.75rem; margin-bottom: 0.75rem; }

/* ----- Metric cards ----- */
.nc-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0.75rem; }
.nc-card { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 1rem; transition: border-color 0.15s ease; }
.nc-card:hover { border-color: var(--indigo); }
.nc-card-top { display: flex; align-items: center; justify-content: space-between; color: #4a4640; font-size: 0.85rem; }
.nc-metric { font-family: var(--mono); font-size: 2.2rem; font-weight: 500; line-height: 1.2; margin-top: 0.5rem; }

/* ----- Key / value rows ----- */
.nc-row { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; padding: 0.55rem 0; border-bottom: 1px solid var(--border); }
.nc-row:last-child { border-bottom: none; }
.nc-k { font-family: var(--mono); font-size: 0.8rem; color: #4a4640; flex: none; }
.nc-v { text-align: right; overflow-wrap: anywhere; min-width: 0; }
.nc-mono { font-family: var(--mono); font-size: 0.85rem; }
.nc-msg { white-space: pre-wrap; overflow-wrap: anywhere; text-align: left; }

/* ----- Status pills ----- */
.nc-pill { display: inline-flex; align-items: center; gap: 0.4rem; font-family: var(--mono); font-size: 0.75rem; border-radius: 6px; padding: 0.15rem 0.55rem; border: 1px solid transparent; white-space: nowrap; }
.nc-pip { width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex: none; }
.nc-pill-completed { background: var(--charcoal); color: var(--offwhite); }
.nc-pill-completed .nc-pip { background: var(--green); }
.nc-pill-pending { background: var(--blue); color: var(--charcoal); border-color: var(--indigo); }
.nc-pill-pending .nc-pip { background: transparent; border: 1.5px solid var(--indigo); }
.nc-pill-processing { background: var(--indigo); color: #FFFFFF; }
.nc-pill-processing .nc-pip { background: #FFFFFF; }
.nc-pill-failed { background: var(--purple); color: var(--charcoal); border-color: var(--charcoal); }
.nc-pill-failed .nc-pip { width: auto; height: auto; border-radius: 0; background: none; line-height: 1; }
.nc-pill-failed .nc-pip::before { content: "\\00d7"; font-size: 0.95rem; }

/* ----- Activity list ----- */
.nc-activity { display: grid; grid-template-columns: 7.5rem 1fr auto; gap: 0.75rem; align-items: center; padding: 0.7rem 0; border-bottom: 1px solid var(--border); }
.nc-activity:last-child { border-bottom: none; }
.nc-activity-subject { font-weight: 500; overflow-wrap: anywhere; }
.nc-activity-meta { font-family: var(--mono); font-size: 0.75rem; color: #4a4640; overflow-wrap: anywhere; }
.nc-activity-time { font-family: var(--mono); font-size: 0.75rem; color: #4a4640; white-space: nowrap; }

/* ----- Table ----- */
.nc-table-wrap { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; overflow-x: auto; }
.nc-table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
.nc-table th { text-align: left; font-family: var(--mono); font-weight: 500; font-size: 0.75rem; color: #4a4640; padding: 0.7rem 0.9rem; border-bottom: 1px solid var(--border); background: var(--offwhite); }
.nc-table td { padding: 0.7rem 0.9rem; border-bottom: 1px solid var(--border); vertical-align: middle; overflow-wrap: anywhere; }
.nc-table tr:last-child td { border-bottom: none; }
.nc-table tbody tr:hover td { background: var(--offwhite); }

/* ----- Notices ----- */
.nc-notice { border: 1px solid var(--border); border-left-width: 3px; border-radius: 8px; padding: 0.9rem 1.1rem; margin: 0.75rem 0; background: var(--surface); }
.nc-notice-title { font-weight: 700; margin-bottom: 0.2rem; }
.nc-notice.ok { border-left-color: var(--green); }
.nc-notice.info { background: var(--blue); border-color: var(--indigo); }
.nc-notice.error { background: var(--purple); border-color: var(--charcoal); }

/* ----- Terminal ----- */
.nc-term { background: var(--charcoal); border: 1px solid var(--slate); border-radius: 8px; overflow: hidden; margin-top: 0.75rem; }
.nc-term-bar { background: var(--slate); color: var(--border); font-family: var(--mono); font-size: 0.75rem; padding: 0.45rem 0.9rem; }
.nc-term-body { padding: 0.9rem; font-family: var(--mono); font-size: 0.82rem; color: var(--offwhite); }
.nc-term-line { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.6; }
.nc-prompt { color: var(--green); }
.nc-term-dim { color: var(--border); opacity: 0.75; }

a.nc-link { color: var(--indigo-hover); text-decoration: underline; text-underline-offset: 2px; }
.nc-icon { flex: none; }

/* ----- Small screens: table rows become stacked cards ----- */
@media (max-width: 720px) {
  [data-testid="stMainBlockContainer"], .block-container { padding: 0.75rem 0.75rem 2.5rem; }
  .nc-hero { padding: 1.75rem 1.25rem; }
  .nc-activity { grid-template-columns: 1fr; gap: 0.25rem; }
  .nc-table thead { display: none; }
  .nc-table, .nc-table tbody, .nc-table tr, .nc-table td { display: block; width: 100%; }
  .nc-table tr { border-bottom: 1px solid var(--border); padding: 0.4rem 0; }
  .nc-table tr:last-child { border-bottom: none; }
  .nc-table td { border: none; padding: 0.3rem 0.9rem; display: flex; justify-content: space-between; gap: 1rem; text-align: right; }
  .nc-table td::before { content: attr(data-label); font-family: var(--mono); font-size: 0.75rem; color: #4a4640; text-align: left; flex: none; }
  .nc-row { flex-direction: column; gap: 0.15rem; }
  .nc-v { text-align: left; }
}
</style>
"""

ICON_PATHS = {
    "total": '<path d="M4 7l8-4 8 4-8 4-8-4z"/><path d="M4 12l8 4 8-4"/><path d="M4 17l8 4 8-4"/>',
    "completed": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>',
    "pending": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "processing": '<path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 4v5h-5"/>',
    "failed": '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
}

LOGO_SVG = (
    '<svg width="30" height="30" viewBox="0 0 32 32" fill="none" aria-hidden="true">'
    '<rect x="2.75" y="2.75" width="26.5" height="26.5" rx="6" stroke="#F5F2EE" stroke-width="1.5"/>'
    '<rect x="8" y="8" width="7" height="7" rx="1.5" fill="#6172FF"/>'
    '<rect x="17" y="8" width="7" height="7" rx="1.5" fill="#6172FF"/>'
    '<rect x="8" y="17" width="7" height="7" rx="1.5" fill="#6172FF"/>'
    '<rect x="17" y="17" width="7" height="7" rx="1.5" fill="#00E476"/>'
    "</svg>"
)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def esc(value) -> str:
    """Escape text before placing it in HTML. Also stops '$' being read as math."""
    return html.escape(str(value)).replace("$", "&#36;")


def render(markup: str) -> None:
    """Render HTML. Indented or blank lines would turn into Markdown code blocks."""
    cleaned = "\n".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def icon(name: str) -> str:
    return (
        '<svg class="nc-icon" viewBox="0 0 24 24" width="20" height="20" fill="none" '
        'stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{ICON_PATHS[name]}</svg>'
    )


def format_time(value) -> str:
    if not value:
        return "-"
    try:
        return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return str(value)


def status_pill(status) -> str:
    name = str(status)
    css = name.lower() if name in ("Pending", "Processing", "Completed", "Failed") else "pending"
    return f'<span class="nc-pill nc-pill-{css}"><i class="nc-pip"></i>{esc(name)}</span>'


def notice(kind: str, title: str, body: str = "") -> None:
    """kind is 'ok', 'info' or 'error'. title and body are plain text."""
    body_html = f"<div>{esc(body)}</div>" if body else ""
    render(f'<div class="nc-notice {kind}" role="status"><div class="nc-notice-title">{esc(title)}</div>{body_html}</div>')


def rows_panel(title: str, rows: list[tuple[str, str]]) -> str:
    """rows hold (label, html_value). Values must already be escaped."""
    body = "".join(
        f'<div class="nc-row"><span class="nc-k">{esc(label)}</span><span class="nc-v">{value}</span></div>'
        for label, value in rows
    )
    return f'<div class="nc-panel"><div class="nc-panel-title">{esc(title)}</div>{body}</div>'


def terminal(title: str, lines: list[str]) -> None:
    """lines are plain text. A leading '$ ' becomes a green prompt."""
    out = []
    for line in lines:
        if line.startswith("$ "):
            out.append(f'<div class="nc-term-line"><span class="nc-prompt">&#36;</span> {esc(line[2:])}</div>')
        else:
            out.append(f'<div class="nc-term-line nc-term-dim">{esc(line)}</div>')
    render(
        f'<div class="nc-term"><div class="nc-term-bar">{esc(title)}</div>'
        f'<div class="nc-term-body">{"".join(out)}</div></div>'
    )


# ---------------------------------------------------------------------------
# Backend client
# ---------------------------------------------------------------------------

class ApiResult(NamedTuple):
    ok: bool
    status: int | None
    data: dict | None
    error: str | None


def call_api(method: str, path: str, **kwargs) -> ApiResult:
    """Call the backend and return a result. Never raises, never shows stack traces."""
    try:
        response = requests.request(method, BACKEND_URL + path, timeout=REQUEST_TIMEOUT_SECONDS, **kwargs)
    except requests.exceptions.ConnectionError:
        return ApiResult(False, None, None, f"Cannot reach the backend at {BACKEND_URL}. Check that it is running.")
    except requests.exceptions.Timeout:
        return ApiResult(False, None, None, "The backend took too long to answer. Try again in a moment.")
    except requests.exceptions.RequestException:
        return ApiResult(False, None, None, "The request to the backend failed.")

    try:
        data = response.json()
    except ValueError:
        return ApiResult(False, response.status_code, None, "The backend sent a response the dashboard could not read.")

    if response.ok:
        return ApiResult(True, response.status_code, data, None)
    detail = data.get("detail") if isinstance(data, dict) else None
    message = detail if isinstance(detail, str) else f"The backend rejected the request (HTTP {response.status_code})."
    return ApiResult(False, response.status_code, data if isinstance(data, dict) else None, message)


def backend_down_notice(error: str | None) -> None:
    notice(
        "error",
        "Backend unavailable",
        (error or "The backend did not respond.")
        + " Start it with uvicorn from the backend folder, or run docker compose up --build.",
    )


# ---------------------------------------------------------------------------
# Layout pieces
# ---------------------------------------------------------------------------

def go_to(page: str) -> None:
    st.session_state["page"] = page


def render_header(backend_ok: bool) -> None:
    dot = "nc-dot" if backend_ok else "nc-dot off"
    label = "API online" if backend_ok else "API unreachable"
    render(
        f'<div class="nc-header"><div class="nc-brand">{LOGO_SVG}<span>NOTIFY / CORE</span></div>'
        f'<div class="nc-status" role="status"><span class="{dot}"></span><span>{label}</span></div></div>'
    )


def render_nav() -> None:
    columns = st.columns(len(PAGES), gap="small")
    for column, name in zip(columns, PAGES):
        is_active = st.session_state["page"] == name
        column.button(
            name,
            key=f"nav_{name}",
            type="primary" if is_active else "secondary",
            width="stretch",
            on_click=go_to,
            args=(name,),
        )


def page_heading(title: str, lead: str) -> None:
    render(f'<div class="nc-page-title" role="heading" aria-level="1">{esc(title)}</div><p class="nc-page-lead">{esc(lead)}</p>')


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def page_overview(health: ApiResult, info: ApiResult) -> None:
    badges = [
        f'<span class="nc-badge"><span class="{"nc-dot" if health.ok else "nc-dot off"}"></span>'
        f'backend: {"connected" if health.ok else "unreachable"}</span>'
    ]
    if info.ok:
        limit = info.data["rate_limit"]["notify"]
        engine = info.data["background_processing"]["engine"]
        badges.append(f'<span class="nc-badge">rate limit: {esc(limit)}</span>')
        badges.append(f'<span class="nc-badge">queue: {esc(engine)}</span>')

    render(
        '<div class="nc-hero"><div class="nc-hero-title" role="heading" aria-level="1">Notification infrastructure.</div>'
        '<div class="nc-hero-sub">Dispatch. Process. Monitor.</div>'
        f'<div class="nc-badges">{"".join(badges)}</div></div>'
    )

    if not health.ok:
        backend_down_notice(health.error)
        return

    listing = call_api("GET", "/notifications")
    if not listing.ok:
        notice("error", "Could not load notifications", listing.error or "")
        return

    summary = listing.data["summary"]
    cards = [
        ("Total submitted", summary["total"], "total"),
        ("Completed", summary["completed"], "completed"),
        ("Pending", summary["pending"], "pending"),
        ("Processing", summary["processing"], "processing"),
        ("Failed", summary["failed"], "failed"),
    ]
    card_html = "".join(
        f'<div class="nc-card"><div class="nc-card-top"><span>{label}</span>{icon(key)}</div>'
        f'<div class="nc-metric">{value}</div></div>'
        for label, value, key in cards
    )
    render(f'<div class="nc-section-title">Notification totals</div><div class="nc-cards">{card_html}</div>')
    render('<div style="height:0.25rem"></div>')
    st.button("Refresh", key="refresh_overview", help="Load the latest numbers from the backend")

    render('<div class="nc-section-title">Recent activity</div>')
    recent = listing.data["notifications"][:5]
    if recent:
        items = "".join(
            f'<div class="nc-activity"><div>{status_pill(item["status"])}</div>'
            f'<div><div class="nc-activity-subject">{esc(item["subject"])}</div>'
            f'<div class="nc-activity-meta">{esc(item["recipient"])}</div></div>'
            f'<div class="nc-activity-time">{esc(format_time(item["submitted_at"]))}</div></div>'
            for item in recent
        )
        render(f'<div class="nc-panel">{items}</div>')
    else:
        notice("info", "No notifications yet", "Open Send Notification to queue the first one.")

    terminal(
        "example request",
        [
            f"$ Invoke-RestMethod -Method Post -Uri {PUBLIC_API_URL}/notify -ContentType \"application/json\" "
            '-Body \'{"recipient":"you@example.com","subject":"Hello","message":"Queued from the terminal"}\'',
            "PowerShell. Returns HTTP 202 with a job_id. Delivery is simulated.",
        ],
    )


def show_send_feedback() -> None:
    feedback = st.session_state.get("send_feedback")
    if not feedback:
        return
    if feedback["kind"] == "error":
        notice("error", feedback["title"], feedback["body"])
        return

    job_id = feedback["job_id"]
    render(
        '<div class="nc-notice ok" role="status"><div class="nc-notice-title">Queued for background processing</div>'
        "<div>The backend accepted the notification and is processing it now. "
        "It has not necessarily finished. Check Job Monitor for the final status.</div>"
        '<div class="nc-row"><span class="nc-k">job_id</span>'
        f'<span class="nc-v nc-mono">{esc(job_id)}</span></div>'
        f'<div class="nc-row"><span class="nc-k">status</span><span class="nc-v">{status_pill(feedback["status"])}</span></div></div>'
    )
    st.button("View in Job Monitor", key="view_job", on_click=open_job, args=(job_id,))


def open_job(job_id: str) -> None:
    st.session_state["monitor_job"] = job_id
    go_to("Job Monitor")


def validate_form(recipient: str, subject: str, message: str) -> list[str]:
    problems = []
    if not recipient.strip():
        problems.append("Enter a recipient email address.")
    elif not EMAIL_PATTERN.match(recipient.strip()):
        problems.append("Enter a valid email address, for example name@example.com.")
    if not subject.strip():
        problems.append("Enter a subject.")
    if not message.strip():
        problems.append("Enter a message.")
    return problems


def submit_notification(recipient: str, subject: str, message: str) -> None:
    problems = validate_form(recipient, subject, message)
    if problems:
        st.session_state["send_feedback"] = {"kind": "error", "title": "Check the form", "body": " ".join(problems)}
        return

    payload = {"recipient": recipient.strip(), "subject": subject.strip(), "message": message.strip()}
    result = call_api("POST", "/notify", json=payload)

    if result.ok:
        st.session_state["send_feedback"] = {
            "kind": "ok",
            "job_id": result.data["job_id"],
            "status": result.data["status"],
        }
    elif result.status == 422 and result.data and result.data.get("errors"):
        details = " ".join(f'{e["field"].capitalize()}: {e["message"]}' for e in result.data["errors"])
        st.session_state["send_feedback"] = {"kind": "error", "title": "The backend rejected the form", "body": details}
    elif result.status == 429:
        data = result.data or {}
        if data.get("limit") and data.get("retry_after_seconds"):
            body = f"The backend allows {data['limit']}. Try again in up to {data['retry_after_seconds']} seconds."
        else:
            body = result.error or "Too many requests. Please wait and try again."
        st.session_state["send_feedback"] = {"kind": "error", "title": "Rate limit reached", "body": body}
    else:
        st.session_state["send_feedback"] = {"kind": "error", "title": "Notification not sent", "body": result.error or ""}


def page_send(health: ApiResult, info: ApiResult) -> None:
    page_heading(
        "Send notification",
        "Fill in the form to queue a notification. Delivery is simulated, so no real email is sent.",
    )
    if not health.ok:
        backend_down_notice(health.error)
        return

    form_column, side_column = st.columns([3, 2], gap="large")
    with form_column:
        with st.form("notify_form", clear_on_submit=False):
            recipient = st.text_input("Recipient email", placeholder="name@example.com", max_chars=254)
            subject = st.text_input("Subject", placeholder="What is this about?", max_chars=150)
            message = st.text_area("Message", placeholder="Write the notification text", height=180, max_chars=2000)
            submitted = st.form_submit_button("Send notification", type="primary")
        if submitted:
            submit_notification(recipient, subject, message)
        show_send_feedback()

    with side_column:
        delay = info.data["background_processing"]["simulated_delay_seconds"] if info.ok else None
        limit = info.data["rate_limit"]["notify"] if info.ok else None
        render(
            rows_panel(
                "What happens next",
                [
                    ("1. Accepted", "The API replies at once with a job ID."),
                    ("2. Processed", f"A background task runs the simulated delivery{f' (about {esc(delay)} s)' if delay is not None else ''}."),
                    ("3. Recorded", "The result is saved to the log file."),
                    ("limit", esc(limit) if limit else "unknown"),
                ],
            )
        )
        render(
            '<div class="nc-panel" style="margin-top:0.75rem"><div class="nc-panel-title">Testing a failure</div>'
            '<div>Send to any address ending in <span class="nc-mono">@fail.example.com</span> '
            "to see a Failed job in Job Monitor.</div></div>"
        )


def build_job_table(items: list[dict]) -> str:
    rows = "".join(
        "<tr>"
        f'<td data-label="Job ID" class="nc-mono">{esc(item["job_id"])}</td>'
        f'<td data-label="Recipient">{esc(item["recipient"])}</td>'
        f'<td data-label="Subject">{esc(item["subject"])}</td>'
        f'<td data-label="Submitted">{esc(format_time(item["submitted_at"]))}</td>'
        f'<td data-label="Status">{status_pill(item["status"])}</td>'
        "</tr>"
        for item in items
    )
    return (
        '<div class="nc-table-wrap"><table class="nc-table"><thead><tr>'
        "<th>Job ID</th><th>Recipient</th><th>Subject</th><th>Submitted</th><th>Status</th>"
        f"</tr></thead><tbody>{rows}</tbody></table></div>"
    )


def show_job_details(job_id: str) -> None:
    result = call_api("GET", f"/notifications/{job_id}")
    if not result.ok:
        notice("error", "Could not load this job", result.error or "")
        return
    job = result.data
    render(
        rows_panel(
            "Job details",
            [
                ("job_id", f'<span class="nc-mono">{esc(job["job_id"])}</span>'),
                ("status", status_pill(job["status"])),
                ("recipient", esc(job["recipient"])),
                ("subject", esc(job["subject"])),
                ("message", f'<div class="nc-msg">{esc(job["message"])}</div>'),
                ("submitted", esc(format_time(job["submitted_at"]))),
                ("completed", esc(format_time(job["completed_at"]))),
                ("result", esc(job["result"] or "Not finished yet.")),
            ],
        )
    )
    st.caption("Job ID (use the copy icon in the top-right corner of the box)")
    st.code(job["job_id"], language=None, wrap_lines=True)
    with st.expander("Raw API response"):
        st.json(job)


def page_monitor(health: ApiResult) -> None:
    page_heading("Job monitor", "Every notification the backend has accepted, newest first.")
    if not health.ok:
        backend_down_notice(health.error)
        return

    refresh_column, auto_column = st.columns([1, 5], gap="small", vertical_alignment="center")
    refresh_column.button("Refresh", key="refresh_monitor", help="Load the latest jobs from the backend")
    auto_refresh = auto_column.toggle(
        f"Auto-refresh every {AUTO_REFRESH_SECONDS} seconds",
        value=False,
        key="monitor_auto_refresh",
        help="Reloads the job list on its own. Turn it off to browse or copy without interruption.",
    )

    # A fragment reloads only this part of the page, so the header and menu are not redrawn.
    interval = AUTO_REFRESH_SECONDS if auto_refresh else None
    st.fragment(run_every=interval)(show_job_list)()


def show_job_list() -> None:
    listing = call_api("GET", "/notifications")
    if not listing.ok:
        notice("error", "Could not load notifications", listing.error or "")
        return

    items = listing.data["notifications"]
    if not items:
        notice("info", "No jobs yet", "Queue a notification from Send Notification and it will appear here.")
        return

    shown = items[:TABLE_ROW_LIMIT]
    render(build_job_table(shown))
    if len(items) > len(shown):
        st.caption(f"Showing the latest {len(shown)} of {len(items)} jobs.")

    render('<div class="nc-section-title">Inspect a job</div>')
    ids = [item["job_id"] for item in items]
    subjects = {item["job_id"]: item["subject"] for item in items}
    if st.session_state.get("monitor_job") not in ids:
        st.session_state["monitor_job"] = ids[0]
    chosen = st.selectbox(
        "Job",
        ids,
        key="monitor_job",
        format_func=lambda job_id: f"{job_id[:8]}  {subjects[job_id][:50]}",
    )
    show_job_details(chosen)


def page_system(health: ApiResult, info: ApiResult) -> None:
    page_heading("System & limits", "Live information reported by the backend, plus how the project is set up to run in Docker.")
    if not health.ok:
        backend_down_notice(health.error)
        return
    if not info.ok:
        notice("error", "Could not load service information", info.error or "")
        return

    service = info.data
    background = service["background_processing"]
    health_panel = rows_panel(
        "Backend health",
        [
            ("status", status_pill("Completed").replace("Completed", esc(health.data["status"]))),
            ("service", esc(health.data["service"])),
            ("checked_at", esc(format_time(health.data["timestamp"]))),
            ("source", '<span class="nc-mono">GET /health</span>'),
        ],
    )
    endpoint_panel = rows_panel(
        "API endpoint",
        [
            ("dashboard uses", f'<span class="nc-mono">{esc(BACKEND_URL)}</span>'),
            ("browser / curl", f'<span class="nc-mono">{esc(PUBLIC_API_URL)}</span>'),
            (
                "API docs",
                f'<a class="nc-link" href="{esc(PUBLIC_API_URL)}{esc(service["docs_url"])}" target="_blank" rel="noopener">'
                f'{esc(PUBLIC_API_URL)}{esc(service["docs_url"])}</a>',
            ),
        ],
    )
    limit_panel = rows_panel(
        "Rate limit",
        [
            ("POST /notify", f'<span class="nc-mono">{esc(service["rate_limit"]["notify"])}</span>'),
            ("identified by", "Client IP address"),
            ("when exceeded", "HTTP 429 with a Retry-After header"),
            ("other endpoints", "Not limited"),
        ],
    )
    service_panel = rows_panel(
        "Service",
        [
            ("name", esc(service["service"])),
            ("version", esc(service["version"])),
            ("environment", esc(service["environment"])),
        ],
    )
    background_panel = rows_panel(
        "Background processing",
        [
            ("engine", esc(background["engine"])),
            ("simulated delay", f'{esc(background["simulated_delay_seconds"])} s'),
            ("storage", esc(background["storage"])),
            ("statuses", "Pending, Processing, Completed, Failed"),
            ("delivery", "Simulated. No real email is sent."),
        ],
    )
    docker_panel = rows_panel(
        "Docker deployment (from docker-compose.yml)",
        [
            ("services", "backend (port 8000), frontend (port 8501)"),
            ("backend image", "Multi-stage build, runs as a non-root user"),
            ("log storage", "Named volume: notification-logs"),
            ("health check", "Backend is checked on GET /health"),
        ],
    )
    render(f'<div class="nc-grid-2">{health_panel}{endpoint_panel}</div>')
    render(f'<div class="nc-grid-2">{limit_panel}{service_panel}</div>')
    render(f'<div class="nc-grid-2">{background_panel}{docker_panel}</div>')

    notice(
        "info",
        "Docker status is not checked here",
        "This dashboard only knows the backend answers over HTTP. That does not prove it runs in a container. "
        "To check containers, run the command below in a terminal.",
    )
    terminal("verify docker", ["$ docker compose ps", "$ docker compose logs backend"])


# ---------------------------------------------------------------------------
# App entry
# ---------------------------------------------------------------------------

def main() -> None:
    st.session_state.setdefault("page", PAGES[0])
    st.markdown(CSS, unsafe_allow_html=True)

    health = call_api("GET", "/health")
    info = call_api("GET", "/") if health.ok else ApiResult(False, None, None, health.error)

    render_header(health.ok)
    render_nav()

    page = st.session_state["page"]
    if page == "Overview":
        page_overview(health, info)
    elif page == "Send Notification":
        page_send(health, info)
    elif page == "Job Monitor":
        page_monitor(health)
    else:
        page_system(health, info)


main()
