import sqlite3

from app.database import database_path
from tests.conftest import sign_in


def _payload(name, email, subject, body):
    return {"customer_name": name, "customer_email": email, "subject": subject, "body": body}


def test_public_form_accepts_english_hindi_and_bangla(client):
    examples = [
        ("Mina", "mina@example.test", "Account access", "I cannot sign in to my account and need to reset my password."),
        ("किरण", "kiran@example.test", "खाता सहायता", "मैं अपने अकाउंट में लॉगिन नहीं कर पा रहा हूं"),
        ("রিয়া", "riya@example.test", "পেমেন্ট সমস্যা", "আমার অ্যাকাউন্ট থেকে টাকা কেটে গেছে কিন্তু রসিদ পাইনি"),
    ]
    for name, email, subject, body in examples:
        response = client.post("/tickets", data={
            "customer_name": name, "customer_email": email, "subject": subject, "message": body,
        })
        assert response.status_code == 200
        assert "CHP-" in response.text
        assert "Your ticket is in the queue" in response.text


def test_json_email_import_accepts_from_and_text_aliases_and_persists(client):
    response = client.post("/api/tickets/import", json={
        "from": "Riya Das <riya@example.test>",
        "subject": "পেমেন্ট নিয়ে সাহায্য চাই",
        "text": "আমার অ্যাকাউন্ট থেকে টাকা কেটে গেছে কিন্তু রসিদ পাইনি",
    })
    assert response.status_code == 201
    data = response.json()
    assert data["ticket_number"].startswith("CHP-")
    assert data["language"] == "bn"
    assert data["category"] == "billing"
    assert data["queue"] == "Billing"
    assert all(key in data for key in ("language_confidence", "category_confidence", "urgency_confidence"))
    db = sqlite3.connect(database_path())
    row = db.execute("SELECT source,customer_name,body FROM tickets WHERE ticket_number=?", (data["ticket_number"],)).fetchone()
    db.close()
    assert row[0] == "json"
    assert row[1] == "Riya Das"
    assert "রসিদ" in row[2]


def test_json_email_import_accepts_plain_sender_address(client):
    response = client.post("/api/tickets/import", json={
        "from": "reviewer@example.test",
        "subject": "Payment support",
        "text": "My card payment failed and I need a refund",
    })
    assert response.status_code == 201
    assert response.json()["category"] == "billing"
    db = sqlite3.connect(database_path())
    row = db.execute("SELECT customer_name,customer_email FROM tickets WHERE ticket_number=?",
                     (response.json()["ticket_number"],)).fetchone()
    db.close()
    assert row == ("Customer", "reviewer@example.test")


def test_invalid_and_empty_ticket_inputs_are_rejected(client):
    empty = client.post("/api/tickets/import", json=_payload("Ria", "ria@example.test", "Help", ""))
    invalid_email = client.post("/api/tickets/import", json=_payload("Ria", "not-an-email", "Help", "Please help me"))
    assert empty.status_code == 422
    assert invalid_email.status_code == 422


def test_hacked_and_ransomware_requests_land_in_security_queue(client):
    cases = [
        ("Security alert", "My account was hacked and there is a suspicious login"),
        ("নিরাপত্তা সমস্যা", "র‍্যানসমওয়্যার আমার কাজের ফাইল লক করেছে"),
    ]
    for idx, (subject, body) in enumerate(cases):
        response = client.post("/api/tickets/import", json=_payload(f"Customer {idx}", f"c{idx}@example.test", subject, body))
        assert response.status_code == 201
        assert response.json()["category"] == "security incident"
        assert response.json()["urgency"] == "urgent"
        assert response.json()["queue"] == "Security"


def test_public_form_rate_limit(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_RATE_LIMIT", "1")
    data = _payload("Customer", "person@example.test", "General question", "I have a general question about the service.")
    assert client.post("/api/tickets/import", json=data).status_code == 201
    assert client.post("/api/tickets/import", json=data).status_code == 429


def test_health_and_documented_routes(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["sample_tickets"] == 600
    assert client.get("/").status_code == 200
    assert client.get("/docs").status_code == 200


def test_startup_does_not_duplicate_existing_sample_data(client):
    from fastapi.testclient import TestClient
    from app.main import app

    assert client.get("/health").json()["sample_tickets"] == 600
    with TestClient(app) as second_start:
        assert second_start.get("/health").json()["sample_tickets"] == 600

