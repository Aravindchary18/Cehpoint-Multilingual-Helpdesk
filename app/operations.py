from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone

from .classifier import classify
from .constants import CATEGORIES, LANGUAGES
from .database import queue_id, queue_name
from .settings import setting

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def validate_ticket(customer_name: str, customer_email: str, subject: str, body: str) -> None:
    values = {"name": customer_name.strip(), "email": customer_email.strip(), "subject": subject.strip(), "message": body.strip()}
    if not values["name"] or len(values["name"]) > 120:
        raise ValueError("Enter a name no longer than 120 characters.")
    if not EMAIL_RE.fullmatch(values["email"]) or len(values["email"]) > 254:
        raise ValueError("Enter a valid email address.")
    if not values["subject"] or len(values["subject"]) > 180:
        raise ValueError("Enter a subject no longer than 180 characters.")
    if not values["message"] or len(values["message"]) > 5000:
        raise ValueError("Enter a message between 1 and 5,000 characters.")
    if not any(char.isalpha() for char in values["message"]):
        raise ValueError("The message must contain at least one letter.")


def setting_value(db: sqlite3.Connection, key: str, default: str) -> str:
    row = db.execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def route(db: sqlite3.Connection, category: str, confidence: float) -> tuple[int, str, str]:
    threshold = float(setting_value(db, "confidence_threshold", str(setting("classification", "confidence_threshold", 0.62))))
    if confidence < threshold:
        name = "Triage"
        return queue_id(db, name), name, "Low confidence; sent to triage."
    rule = db.execute("SELECT queue_id, enabled FROM routing_rules WHERE category=?", (category,)).fetchone()
    if not rule or not rule["enabled"]:
        name = "Triage"
        return queue_id(db, name), name, "Routing rule is disabled; sent to triage."
    target_id = int(rule["queue_id"])
    return target_id, queue_name(db, target_id), "Matched the active category rule."


def sla_due(urgency: str) -> str:
    hours = int(setting("sla_hours", urgency, 24))
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat(timespec="seconds")


def create_ticket(db: sqlite3.Connection, payload: dict, source: str = "web", actor_id: int | None = None, is_sample: bool = False) -> dict:
    customer_name = str(payload.get("customer_name", "")).strip()
    customer_email = str(payload.get("customer_email", "")).strip()
    subject = str(payload.get("subject", "")).strip()
    body = str(payload.get("body", "")).strip()
    if not is_sample:
        validate_ticket(customer_name, customer_email, subject, body)
    result = classify(body, subject)
    routing_confidence = min(result["language_confidence"], result["category_confidence"])
    assigned_id, assigned_name, route_reason = route(db, result["category"], routing_confidence)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cursor = db.execute(
        """INSERT INTO tickets(customer_name,customer_email,subject,body,source,detected_language,script,
           category,urgency,language_confidence,category_confidence,urgency_confidence,queue_id,status,
           created_at,sla_due_at,is_sample) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'open',?,?,?)""",
        (customer_name, customer_email, subject, body, source, result["language"], result["script"], result["category"],
         result["urgency"], result["language_confidence"], result["category_confidence"], result["urgency_confidence"],
         assigned_id, now, sla_due(result["urgency"]), int(is_sample)),
    )
    ticket_id = int(cursor.lastrowid)
    ticket_number = f"CHP-{datetime.now(timezone.utc).year}-{ticket_id:06d}"
    db.execute("UPDATE tickets SET ticket_number=? WHERE id=?", (ticket_number, ticket_id))
    db.execute("INSERT INTO messages(ticket_id,author,body,visibility,created_at) VALUES (?,?,?,?,?)",
               (ticket_id, customer_name or "Customer", body, "public", now))
    db.execute("INSERT INTO audit_events(ticket_id,actor_id,action,to_queue_id,details,created_at) VALUES (?,?,?,?,?,?)",
               (ticket_id, actor_id, "ticket_created", assigned_id, route_reason, now))
    return {
        "id": ticket_id,
        "ticket_number": ticket_number,
        "queue_id": assigned_id,
        "queue": assigned_name,
        **result,
    }


def seed_sample_tickets(db: sqlite3.Connection) -> int:
    if db.execute("SELECT 1 FROM tickets WHERE is_sample=1 LIMIT 1").fetchone():
        return 0
    from .classifier import load_dataset

    rows = load_dataset()
    for row in rows:
        payload = {
            "customer_name": f"Sample customer {row['sample_id']}",
            "customer_email": f"{row['sample_id'].lower()}@example.test",
            "subject": row["subject"],
            "body": row["body"],
        }
        create_ticket(db, payload, source="sample", is_sample=True)
    return len(rows)


def ticket_to_dict(db: sqlite3.Connection, row: sqlite3.Row) -> dict:
    ticket = dict(row)
    ticket["queue_name"] = queue_name(db, ticket["queue_id"])
    ticket["language_name"] = LANGUAGES.get(ticket["detected_language"], "Unknown")
    ticket["sla_overdue"] = datetime.fromisoformat(ticket["sla_due_at"]) < datetime.now(timezone.utc)
    ticket["confidence_pct"] = round(float(ticket["category_confidence"]) * 100)
    ticket["language_confidence_pct"] = round(float(ticket["language_confidence"]) * 100)
    ticket["category_confidence_pct"] = round(float(ticket["category_confidence"]) * 100)
    ticket["urgency_confidence_pct"] = round(float(ticket["urgency_confidence"]) * 100)
    return ticket


