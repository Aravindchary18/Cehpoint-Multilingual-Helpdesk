from __future__ import annotations

import logging
import re
import time
import unicodedata
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from email.utils import parseaddr
from typing import Annotated

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, field_validator

from .classifier import evaluate_dataset, load_dataset, models
from .constants import CATEGORIES, LANGUAGES, STATUSES
from .database import connect, init_db, transaction
from .operations import create_ticket, seed_sample_tickets, ticket_to_dict
from .reply import ReplyProviderError, ReplySafetyFallback, draft_reply
from .security import current_user, hash_password, make_session, require_role, verify_password
from .settings import ROOT, env, setting

logging.basicConfig(level=env("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("cehpoint.helpdesk")
templates = Jinja2Templates(directory=str(ROOT / "app" / "templates"))
RATE_BUCKETS: dict[str, list[float]] = {}
RATE_WINDOW_SECONDS = 60
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class TicketImport(BaseModel):
    customer_name: str = Field(min_length=1, max_length=120)
    customer_email: str = Field(min_length=3, max_length=254)
    subject: str = Field(min_length=1, max_length=180)
    body: str = Field(min_length=1, max_length=5000)

    @field_validator("customer_name", "customer_email", "subject", "body")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        return unicodedata.normalize("NFC", value.strip())

    @field_validator("customer_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        if not EMAIL_RE.fullmatch(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("body")
    @classmethod
    def require_letters(cls, value: str) -> str:
        if not any(char.isalpha() for char in value):
            raise ValueError("The message must contain at least one letter.")
        return value


@asynccontextmanager
async def lifespan(app: FastAPI):
    secret = env("APP_SECRET_KEY", "")
    if len(secret) < 32 or secret == "replace-with-a-random-secret-before-deployment":
        raise RuntimeError("APP_SECRET_KEY is missing. Run scripts/install.ps1 or configure a random key in .env.")
    init_db()
    models()  # Train from the included labeled data once at process startup.
    with transaction() as db:
        seeded = seed_sample_tickets(db)
        count = db.execute("SELECT COUNT(*) AS n FROM tickets WHERE is_sample=1").fetchone()["n"]
    logger.info("Helpdesk ready; %s included sample tickets available", count)
    if seeded:
        logger.info("Loaded %s labeled synthetic tickets into the fresh database", seeded)
    yield


app = FastAPI(title="Cehpoint Multilingual Helpdesk", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(ROOT / "app" / "static")), name="static")
app.mount("/artifacts", StaticFiles(directory=str(ROOT / "artifacts")), name="artifacts")


def get_db():
    db = connect()
    try:
        yield db
    finally:
        db.close()


def render(request: Request, name: str, status_code: int = 200, **context):
    return templates.TemplateResponse(request=request, name=name, context={"request": request, **context}, status_code=status_code)


def require_page_user(request: Request, db) -> dict:
    try:
        return current_user(request, db)
    except HTTPException as exc:
        if exc.status_code == 401:
            raise HTTPException(status_code=303, headers={"Location": "/login"})
        raise


def check_rate_limit(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    now = time.monotonic()
    attempts = [stamp for stamp in RATE_BUCKETS.get(client, []) if now - stamp < RATE_WINDOW_SECONDS]
    limit = max(1, int(env("PUBLIC_RATE_LIMIT", "10")))
    if len(attempts) >= limit:
        RATE_BUCKETS[client] = attempts
        raise HTTPException(status_code=429, detail="Too many tickets were submitted from this address. Try again in a minute.")
    attempts.append(now)
    RATE_BUCKETS[client] = attempts


def _ticket_payload(ticket: dict) -> dict:
    return {
        "ticket_number": ticket["ticket_number"],
        "language": ticket["language"],
        "language_name": ticket["language_name"],
        "script": ticket["script"],
        "category": ticket["category"],
        "urgency": ticket["urgency"],
        "confidence": ticket["confidence"],
        "language_confidence": ticket["language_confidence"],
        "category_confidence": ticket["category_confidence"],
        "urgency_confidence": ticket["urgency_confidence"],
        "queue": ticket["queue"],
    }


def _ticket_by_number(db, ticket_number: str):
    row = db.execute(
        "SELECT t.*,q.name AS queue_name FROM tickets t JOIN queues q ON q.id=t.queue_id WHERE t.ticket_number=?",
        (ticket_number,),
    ).fetchone()
    return row


def _get_ticket_context(db, ticket_number: str):
    row = _ticket_by_number(db, ticket_number)
    if not row:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    ticket = ticket_to_dict(db, row)
    messages = [dict(r) for r in db.execute("SELECT * FROM messages WHERE ticket_id=? ORDER BY created_at,id", (ticket["id"],))]
    events = [dict(r) for r in db.execute(
        """SELECT a.*,u.display_name AS actor_name,q1.name AS from_queue,q2.name AS to_queue
           FROM audit_events a LEFT JOIN users u ON u.id=a.actor_id
           LEFT JOIN queues q1 ON q1.id=a.from_queue_id LEFT JOIN queues q2 ON q2.id=a.to_queue_id
           WHERE a.ticket_id=? ORDER BY a.created_at,a.id""", (ticket["id"],)
    )]
    return ticket, messages, events


def _error_template(request: Request, template: str, error: str, status: int = 400, **ctx):
    return render(request, template, status_code=status, error=error, **ctx)


@app.get("/", response_class=HTMLResponse)
def public_home(request: Request):
    return render(request, "home.html")


@app.post("/tickets", response_class=HTMLResponse)
def submit_public_ticket(
    request: Request,
    customer_name: Annotated[str, Form()],
    customer_email: Annotated[str, Form()],
    subject: Annotated[str, Form()],
    message: Annotated[str, Form()],
):
    try:
        check_rate_limit(request)
        payload = TicketImport(customer_name=customer_name, customer_email=customer_email, subject=subject, body=message)
        with transaction() as write_db:
            result = create_ticket(write_db, payload.model_dump(), source="web")
        logger.info("Public ticket %s created and routed to %s", result["ticket_number"], result["queue"])
        return render(request, "submitted.html", result=_ticket_payload(result))
    except HTTPException:
        raise
    except ValueError as exc:
        return _error_template(request, "home.html", str(exc), customer_name=customer_name,
                               customer_email=customer_email, subject=subject, message=message)


@app.post("/api/tickets/import")
async def import_ticket(request: Request):
    check_rate_limit(request)
    try:
        incoming = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Request body must be valid JSON.") from exc
    if not isinstance(incoming, dict):
        raise HTTPException(status_code=422, detail="JSON body must be an object.")
    email_value = incoming.get("customer_email") or incoming.get("from") or incoming.get("email") or ""
    display_name, parsed_email = parseaddr(str(email_value))
    payload_data = {
        "customer_name": incoming.get("customer_name") or incoming.get("name") or display_name or "Customer",
        "customer_email": parsed_email or email_value,
        "subject": incoming.get("subject", ""),
        "body": incoming.get("body") or incoming.get("text") or incoming.get("message") or "",
    }
    try:
        payload = TicketImport(**payload_data)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    with transaction() as db:
        result = create_ticket(db, payload.model_dump(), source="json")
    logger.info("JSON import %s routed to %s", result["ticket_number"], result["queue"])
    return JSONResponse(status_code=201, content=_ticket_payload(result))


@app.get("/health")
def health():
    try:
        db = connect()
        sample_count = db.execute("SELECT COUNT(*) AS n FROM tickets WHERE is_sample=1").fetchone()["n"]
        db.execute("SELECT 1").fetchone()
        db.close()
        return {"status": "ok", "database": "ok", "sample_tickets": sample_count,
                "classifier_samples": len(load_dataset()), "reply_model_configured": bool(env("LLM_MODEL", str(setting("llm", "model", ""))))}
    except Exception as exc:
        logger.exception("Health check failed")
        raise HTTPException(status_code=503, detail="Helpdesk dependencies are not ready.") from exc


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return render(request, "login.html")


@app.post("/login", response_class=HTMLResponse)
def login(request: Request, username: Annotated[str, Form()], password: Annotated[str, Form()], db=Depends(get_db)):
    row = db.execute("SELECT * FROM users WHERE username=? AND active=1", (username.strip(),)).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        return _error_template(request, "login.html", "Username or password is incorrect.", status=401)
    response = RedirectResponse("/agent", status_code=303)
    response.set_cookie("cehpoint_session", make_session(row["username"], row["role"]), httponly=True,
                        secure=env("COOKIE_SECURE", "false").lower() == "true", samesite="lax", max_age=8 * 60 * 60)
    logger.info("Agent %s signed in", row["username"])
    return response


@app.post("/logout")
def logout():
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie("cehpoint_session")
    return response


@app.get("/agent", response_class=HTMLResponse)
def agent_dashboard(request: Request, queue: str = "", status: str = "", language: str = "", q: str = "", db=Depends(get_db)):
    user = require_page_user(request, db)
    queues = [dict(r) for r in db.execute("SELECT id,name FROM queues WHERE active=1 ORDER BY name")]
    clauses, params = [], []
    if queue.isdigit():
        clauses.append("t.queue_id=?")
        params.append(int(queue))
    if status in STATUSES:
        clauses.append("t.status=?")
        params.append(status)
    if language in LANGUAGES:
        clauses.append("t.detected_language=?")
        params.append(language)
    if q.strip():
        needle = f"%{q.strip()[:100]}%"
        clauses.append("(t.ticket_number LIKE ? OR t.subject LIKE ? OR t.customer_email LIKE ?)")
        params.extend([needle, needle, needle])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = db.execute(
        f"""SELECT t.*,q.name AS queue_name FROM tickets t JOIN queues q ON q.id=t.queue_id {where}
            ORDER BY CASE t.urgency WHEN 'urgent' THEN 0 ELSE 1 END, t.created_at DESC LIMIT 200""", params
    ).fetchall()
    tickets = [ticket_to_dict(db, row) for row in rows]
    counts = {r["name"]: r["n"] for r in db.execute(
        "SELECT q.name,COUNT(t.id) AS n FROM queues q LEFT JOIN tickets t ON t.queue_id=q.id AND t.status NOT IN ('resolved','closed') GROUP BY q.id"
    )}
    return render(request, "dashboard.html", user=user, tickets=tickets, queues=queues, counts=counts,
                  selected_queue=queue, selected_status=status, selected_language=language, search=q,
                  statuses=STATUSES, languages=LANGUAGES)


@app.get("/tickets/{ticket_number}", response_class=HTMLResponse)
def ticket_detail(request: Request, ticket_number: str, db=Depends(get_db), draft: str = "", draft_error: str = "", notice: str = ""):
    user = require_page_user(request, db)
    ticket, messages, events = _get_ticket_context(db, ticket_number)
    queues = [dict(r) for r in db.execute("SELECT id,name FROM queues WHERE active=1 ORDER BY name")]
    return render(request, "ticket.html", user=user, ticket=ticket, messages=messages, events=events,
                  queues=queues, categories=CATEGORIES, statuses=STATUSES, draft=draft, draft_error=draft_error, notice=notice)


@app.post("/tickets/{ticket_number}/notes")
def add_note(request: Request, ticket_number: str, body: Annotated[str, Form()], db=Depends(get_db)):
    user = require_page_user(request, db)
    body = body.strip()
    if not body or len(body) > 5000:
        raise HTTPException(status_code=400, detail="Internal notes must contain 1 to 5,000 characters.")
    with transaction() as write_db:
        ticket = _ticket_by_number(write_db, ticket_number)
        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        write_db.execute("INSERT INTO messages(ticket_id,author,body,visibility,created_at) VALUES (?,?,?,'internal',?)",
                         (ticket["id"], user["display_name"], body, now))
        write_db.execute("INSERT INTO audit_events(ticket_id,actor_id,action,details,created_at) VALUES (?,?,?,?,?)",
                         (ticket["id"], user["id"], "internal_note_added", body[:240], now))
    return RedirectResponse(f"/tickets/{ticket_number}?notice=Internal+note+added", status_code=303)


@app.post("/tickets/{ticket_number}/reply", response_class=HTMLResponse)
def send_reply(request: Request, ticket_number: str, body: Annotated[str, Form()], db=Depends(get_db)):
    user = require_page_user(request, db)
    body = body.strip()
    if not body or len(body) > 8000:
        raise HTTPException(status_code=400, detail="Replies must contain 1 to 8,000 characters.")
    with transaction() as write_db:
        ticket = _ticket_by_number(write_db, ticket_number)
        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        write_db.execute("INSERT INTO messages(ticket_id,author,body,visibility,created_at) VALUES (?,?,?,'public',?)",
                         (ticket["id"], user["display_name"], body, now))
        write_db.execute("UPDATE tickets SET first_response_at=COALESCE(first_response_at,?) WHERE id=?", (now, ticket["id"]))
        write_db.execute("INSERT INTO audit_events(ticket_id,actor_id,action,details) VALUES (?,?,?,?)",
                         (ticket["id"], user["id"], "reply_added", body[:240]))
    return RedirectResponse(f"/tickets/{ticket_number}?notice=Reply+added+to+ticket+thread", status_code=303)


@app.post("/tickets/{ticket_number}/draft", response_class=HTMLResponse)
def draft_ticket_reply(request: Request, ticket_number: str, db=Depends(get_db)):
    user = require_page_user(request, db)
    ticket, messages, events = _get_ticket_context(db, ticket_number)
    draft_notice = ""
    try:
        draft = draft_reply(ticket, messages)
        draft_error = ""
        logger.info("Reply draft generated for %s by configured model", ticket_number)
    except ReplySafetyFallback as exc:
        draft, draft_error = exc.fallback_text, ""
        draft_notice = str(exc)
        logger.warning("Unsafe model draft blocked; safe template fallback shown for %s", ticket_number)
    except ReplyProviderError as exc:
        draft, draft_error = "", str(exc)
    queues = [dict(r) for r in db.execute("SELECT id,name FROM queues WHERE active=1 ORDER BY name")]
    return render(request, "ticket.html", user=user, ticket=ticket, messages=messages, events=events,
                  queues=queues, categories=CATEGORIES, statuses=STATUSES, draft=draft, draft_error=draft_error,
                  draft_notice=draft_notice, notice="")


@app.post("/tickets/{ticket_number}/status")
def update_status(request: Request, ticket_number: str, status: Annotated[str, Form()], db=Depends(get_db)):
    user = require_page_user(request, db)
    if status not in STATUSES:
        raise HTTPException(status_code=422, detail="Choose a supported ticket status.")
    with transaction() as write_db:
        ticket = _ticket_by_number(write_db, ticket_number)
        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        write_db.execute("UPDATE tickets SET status=? WHERE id=?", (status, ticket["id"]))
        write_db.execute("INSERT INTO audit_events(ticket_id,actor_id,action,details,created_at) VALUES (?,?,?,?,?)",
                         (ticket["id"], user["id"], "status_changed", status, datetime.now(timezone.utc).isoformat(timespec="seconds")))
    return RedirectResponse(f"/tickets/{ticket_number}?notice=Status+updated", status_code=303)


@app.post("/tickets/{ticket_number}/reroute")
def reroute_ticket(
    request: Request,
    ticket_number: str,
    queue_target: Annotated[int, Form()],
    corrected_category: Annotated[str, Form()] = "",
    db=Depends(get_db),
):
    user = require_page_user(request, db)
    if corrected_category and corrected_category not in CATEGORIES:
        raise HTTPException(status_code=422, detail="Choose a supported ticket category.")
    with transaction() as write_db:
        ticket = _ticket_by_number(write_db, ticket_number)
        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        target = write_db.execute("SELECT id,name FROM queues WHERE id=? AND active=1", (queue_target,)).fetchone()
        if not target:
            raise HTTPException(status_code=422, detail="Choose an active destination queue.")
        original_queue = int(ticket["queue_id"])
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        original_category = ticket["category"]
        new_category = corrected_category or original_category
        was_correct = int(original_queue == int(target["id"]) and original_category == new_category)
        write_db.execute("UPDATE tickets SET queue_id=?,category=? WHERE id=?", (target["id"], new_category, ticket["id"]))
        write_db.execute(
            "INSERT INTO corrections(ticket_id,actor_id,original_category,original_queue_id,corrected_category,corrected_queue_id,routing_was_correct,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (ticket["id"], user["id"], original_category, original_queue, new_category, target["id"], was_correct, now),
        )
        write_db.execute(
            "INSERT INTO audit_events(ticket_id,actor_id,action,from_queue_id,to_queue_id,details,created_at) VALUES (?,?,?,?,?,?,?)",
            (ticket["id"], user["id"], "rerouted", original_queue, target["id"], f"Category: {original_category} → {new_category}", now),
        )
    logger.info("Ticket %s rerouted by %s to queue %s", ticket_number, user["username"], target["name"])
    return RedirectResponse(f"/tickets/{ticket_number}?notice=Reroute+saved+to+history+and+feedback", status_code=303)


@app.get("/reports", response_class=HTMLResponse)
def reports_page(request: Request, db=Depends(get_db)):
    user = require_page_user(request, db)
    volume_language = [dict(r) for r in db.execute(
        "SELECT detected_language AS language,COUNT(*) AS count FROM tickets GROUP BY detected_language ORDER BY detected_language"
    )]
    volume_category = [dict(r) for r in db.execute(
        "SELECT category,COUNT(*) AS count FROM tickets GROUP BY category ORDER BY category"
    )]
    volume_matrix = [dict(r) for r in db.execute(
        "SELECT detected_language AS language,category,COUNT(*) AS count FROM tickets GROUP BY detected_language,category ORDER BY detected_language,category"
    )]
    accuracy = db.execute("SELECT COUNT(*) AS reviewed,COALESCE(AVG(routing_was_correct),0) AS accuracy FROM corrections").fetchone()
    reroutes = db.execute("SELECT COUNT(*) AS n FROM audit_events WHERE action='rerouted'").fetchone()["n"]
    responses = db.execute(
        """SELECT AVG((julianday(first_response_at)-julianday(created_at))*24*60) AS minutes,COUNT(*) AS n
           FROM tickets WHERE first_response_at IS NOT NULL AND is_sample=0"""
    ).fetchone()
    per_language_response = [dict(r) for r in db.execute(
        """SELECT detected_language AS language,COUNT(*) AS responded,
                  ROUND(AVG((julianday(first_response_at)-julianday(created_at))*24*60),1) AS avg_minutes
           FROM tickets WHERE first_response_at IS NOT NULL AND is_sample=0 GROUP BY detected_language"""
    )]
    return render(request, "reports.html", user=user, volume_language=volume_language,
                  volume_category=volume_category, volume_matrix=volume_matrix,
                  corrections=accuracy["reviewed"], accuracy=round(accuracy["accuracy"] * 100, 1) if accuracy["reviewed"] else None,
                  reroutes=reroutes, response_count=responses["n"], average_minutes=round(responses["minutes"], 1) if responses["minutes"] is not None else None,
                  per_language_response=per_language_response, languages=LANGUAGES, categories=CATEGORIES)


@app.get("/admin/rules", response_class=HTMLResponse)
def admin_rules_page(request: Request, db=Depends(get_db), notice: str = ""):
    user = require_page_user(request, db)
    require_role(user, "admin")
    rules = [dict(r) for r in db.execute(
        "SELECT r.category,r.enabled,r.queue_id,q.name AS queue_name FROM routing_rules r JOIN queues q ON q.id=r.queue_id ORDER BY r.category"
    )]
    queues = [dict(r) for r in db.execute("SELECT id,name FROM queues WHERE active=1 ORDER BY name")]
    threshold = float(db.execute("SELECT value FROM app_settings WHERE key='confidence_threshold'").fetchone()["value"])
    users = [dict(r) for r in db.execute("SELECT id,username,display_name,role,active FROM users ORDER BY role,username")]
    return render(request, "admin.html", user=user, rules=rules, queues=queues, threshold=threshold, users=users, notice=notice)


@app.post("/admin/rules/{category}")
def save_routing_rule(request: Request, category: str, queue_target: Annotated[int, Form()], enabled: Annotated[bool, Form()] = False,
                      db=Depends(get_db)):
    user = require_page_user(request, db)
    require_role(user, "admin")
    if category not in CATEGORIES:
        raise HTTPException(status_code=404, detail="Unknown category.")
    if not db.execute("SELECT 1 FROM queues WHERE id=? AND active=1", (queue_target,)).fetchone():
        raise HTTPException(status_code=422, detail="Choose an active destination queue.")
    with transaction() as write_db:
        write_db.execute("UPDATE routing_rules SET queue_id=?,enabled=?,updated_by=?,updated_at=CURRENT_TIMESTAMP WHERE category=?",
                         (queue_target, int(enabled), user["id"], category))
    return RedirectResponse("/admin/rules?notice=Routing+rule+saved", status_code=303)


@app.post("/admin/confidence")
def save_threshold(request: Request, threshold: Annotated[float, Form()], db=Depends(get_db)):
    user = require_page_user(request, db)
    require_role(user, "admin")
    if not 0.0 <= threshold <= 1.0:
        raise HTTPException(status_code=422, detail="Confidence threshold must be between 0 and 1.")
    with transaction() as write_db:
        write_db.execute("UPDATE app_settings SET value=?,updated_by=?,updated_at=CURRENT_TIMESTAMP WHERE key='confidence_threshold'",
                         (str(round(threshold, 4)), user["id"]))
    return RedirectResponse("/admin/rules?notice=Confidence+threshold+saved", status_code=303)


@app.post("/admin/users")
def add_agent(request: Request, username: Annotated[str, Form()], display_name: Annotated[str, Form()],
              password: Annotated[str, Form()], role: Annotated[str, Form()], db=Depends(get_db)):
    user = require_page_user(request, db)
    require_role(user, "admin")
    username, display_name = username.strip(), display_name.strip()
    if not USERNAME_RE.fullmatch(username) or not display_name or len(display_name) > 80:
        raise HTTPException(status_code=422, detail="Use a 3–40 character username and a name no longer than 80 characters.")
    if len(password) < 12:
        raise HTTPException(status_code=422, detail="Passwords must contain at least 12 characters.")
    if role not in ("admin", "agent"):
        raise HTTPException(status_code=422, detail="Role must be admin or agent.")
    try:
        with transaction() as write_db:
            write_db.execute("INSERT INTO users(username,display_name,password_hash,role) VALUES (?,?,?,?)",
                             (username, display_name, hash_password(password), role))
    except Exception as exc:
        if "UNIQUE" in str(exc):
            raise HTTPException(status_code=409, detail="That username already exists.") from exc
        raise
    return RedirectResponse("/admin/rules?notice=Agent+account+created", status_code=303)


@app.get("/api/accuracy")
def accuracy_api(request: Request, db=Depends(get_db)):
    user = current_user(request, db)
    require_role(user, "admin")
    return evaluate_dataset()

