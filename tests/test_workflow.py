import sqlite3
from unittest.mock import patch

import pytest

from app.database import database_path, init_db
from app.reply import ReplySafetyFallback
from tests.conftest import sign_in


def test_database_startup_rejects_placeholder_agent_passwords(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "replace-with-a-random-admin-password")
    monkeypatch.setenv("DEMO_AGENT_PASSWORD", "replace-with-a-random-agent-password")
    with pytest.raises(RuntimeError, match="unique DEMO_ADMIN_PASSWORD"):
        init_db(tmp_path / "must-not-initialize.sqlite3")


def test_agent_sees_safe_editable_reply_when_model_output_is_blocked(client):
    created = client.post("/api/tickets/import", json={
        "customer_name": "Riya", "customer_email": "riya@example.test", "subject": "পেমেন্ট সমস্যা",
        "body": "আমার টাকা কেটে গেছে কিন্তু রসিদ পাইনি",
    }).json()
    sign_in(client)
    fallback = "আপনার সমস্যার জন্য দুঃখিত। অনুগ্রহ করে শুধু টিকিট বা লেনদেনের রেফারেন্স এবং তারিখ জানান। কার্ড নম্বর, PIN বা OTP কাউকে দেবেন না।"
    notice = "The model's unsafe reply was blocked. A safe editable Bangla template is shown instead; review it before adding it to the ticket thread."
    with patch("app.main.draft_reply", side_effect=ReplySafetyFallback(notice, fallback)):
        response = client.post(f"/tickets/{created['ticket_number']}/draft")
    assert response.status_code == 200
    assert fallback in response.text
    assert "safe editable Bangla template is shown instead" in response.text
    assert 'role="status"' in response.text
    assert 'role="alert"' not in response.text

def test_agent_can_add_private_note_reply_and_status(client):
    created = client.post("/api/tickets/import", json={
        "customer_name": "Nila", "customer_email": "nila@example.test", "subject": "Account access",
        "body": "I cannot sign in to my account and need help resetting my password.",
    }).json()
    sign_in(client)
    ticket = created["ticket_number"]
    assert client.get(f"/tickets/{ticket}").status_code == 200
    assert client.post(f"/tickets/{ticket}/notes", data={"body": "Customer confirmed the account email."}, follow_redirects=False).status_code == 303
    assert client.post(f"/tickets/{ticket}/reply", data={"body": "Please use the password reset link to regain access."}, follow_redirects=False).status_code == 303
    assert client.post(f"/tickets/{ticket}/status", data={"status": "resolved"}, follow_redirects=False).status_code == 303
    db = sqlite3.connect(database_path())
    status, first_response, count = db.execute(
        "SELECT status,first_response_at,(SELECT COUNT(*) FROM messages WHERE ticket_id=tickets.id) FROM tickets WHERE ticket_number=?",
        (ticket,),
    ).fetchone()
    visibility = [row[0] for row in db.execute("SELECT visibility FROM messages WHERE ticket_id=(SELECT id FROM tickets WHERE ticket_number=?)", (ticket,))]
    db.close()
    assert status == "resolved"
    assert first_response
    assert count == 3
    assert visibility == ["public", "internal", "public"]


def test_reroute_is_audited_and_feedback_appears_in_reports(client):
    created = client.post("/api/tickets/import", json={
        "customer_name": "Nila", "customer_email": "nila2@example.test", "subject": "General request",
        "body": "I have a general question about the support hours.",
    }).json()
    sign_in(client)
    db = sqlite3.connect(database_path())
    billing_id = db.execute("SELECT id FROM queues WHERE name='Billing'").fetchone()[0]
    db.close()
    response = client.post(f"/tickets/{created['ticket_number']}/reroute", data={
        "queue_target": billing_id, "corrected_category": "billing",
    }, follow_redirects=False)
    assert response.status_code == 303
    detail = client.get(f"/tickets/{created['ticket_number']}")
    assert "Rerouted" in detail.text
    assert "General" in detail.text or "Triage" in detail.text
    reports = client.get("/reports")
    assert reports.status_code == 200
    assert "Routing accuracy from corrections" in reports.text
    assert "0.0%" in reports.text
    db = sqlite3.connect(database_path())
    event = db.execute("SELECT action,from_queue_id,to_queue_id FROM audit_events WHERE ticket_id=(SELECT id FROM tickets WHERE ticket_number=?) AND action='rerouted'", (created["ticket_number"],)).fetchone()
    correction = db.execute("SELECT routing_was_correct FROM corrections WHERE ticket_id=(SELECT id FROM tickets WHERE ticket_number=?)", (created["ticket_number"],)).fetchone()
    db.close()
    assert event[0] == "rerouted"
    assert event[1] != event[2]
    assert correction[0] == 0


def test_admin_can_edit_rules_and_threshold_and_agents_cannot(client):
    sign_in(client)
    denied = client.get("/admin/rules")
    assert denied.status_code == 403
    client.post("/logout")
    sign_in(client, "admin", "test-admin-password-123")
    assert client.get("/admin/rules").status_code == 200
    db = sqlite3.connect(database_path())
    billing_id = db.execute("SELECT id FROM queues WHERE name='Billing'").fetchone()[0]
    db.close()
    saved = client.post("/admin/rules/other", data={"queue_target": billing_id, "enabled": "true"}, follow_redirects=False)
    assert saved.status_code == 303
    updated = client.post("/admin/confidence", data={"threshold": "1.0"}, follow_redirects=False)
    assert updated.status_code == 303
    ticket = client.post("/api/tickets/import", json={
        "customer_name": "Sam", "customer_email": "sam@example.test", "subject": "General request",
        "body": "I have a general question about support hours.",
    }).json()
    assert ticket["queue"] == "Triage"

