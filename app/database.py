from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .security import hash_password
from .settings import database_path, env, setting

QUEUE_DEFAULTS = {
    "billing": "Billing",
    "technical": "Technical",
    "security incident": "Security",
    "account": "Account",
    "other": "General",
}


def connect(path: Path | None = None) -> sqlite3.Connection:
    db_path = path or database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=15, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


@contextmanager
def transaction(path: Path | None = None):
    connection = connect(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db(path: Path | None = None) -> None:
    admin_password = env("DEMO_ADMIN_PASSWORD", "")
    agent_password = env("DEMO_AGENT_PASSWORD", "")
    if (len(admin_password) < 12 or len(agent_password) < 12 or
            admin_password.startswith("replace-with-") or agent_password.startswith("replace-with-")):
        raise RuntimeError("Set unique DEMO_ADMIN_PASSWORD and DEMO_AGENT_PASSWORD values in .env before startup.")
    with transaction(path) as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin','agent')),
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS queues (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS routing_rules (
                category TEXT PRIMARY KEY,
                queue_id INTEGER NOT NULL REFERENCES queues(id),
                enabled INTEGER NOT NULL DEFAULT 1,
                updated_by INTEGER REFERENCES users(id),
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_by INTEGER REFERENCES users(id),
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY,
                ticket_number TEXT UNIQUE,
                customer_name TEXT NOT NULL,
                customer_email TEXT NOT NULL,
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                source TEXT NOT NULL CHECK(source IN ('web','json','sample')),
                detected_language TEXT NOT NULL,
                script TEXT NOT NULL,
                category TEXT NOT NULL,
                urgency TEXT NOT NULL,
                language_confidence REAL NOT NULL,
                category_confidence REAL NOT NULL,
                urgency_confidence REAL NOT NULL,
                queue_id INTEGER NOT NULL REFERENCES queues(id),
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                first_response_at TEXT,
                sla_due_at TEXT NOT NULL,
                is_sample INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY,
                ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
                author TEXT NOT NULL,
                body TEXT NOT NULL,
                visibility TEXT NOT NULL CHECK(visibility IN ('public','internal')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS corrections (
                id INTEGER PRIMARY KEY,
                ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
                actor_id INTEGER NOT NULL REFERENCES users(id),
                original_category TEXT NOT NULL,
                original_queue_id INTEGER NOT NULL REFERENCES queues(id),
                corrected_category TEXT NOT NULL,
                corrected_queue_id INTEGER NOT NULL REFERENCES queues(id),
                routing_was_correct INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY,
                ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
                actor_id INTEGER REFERENCES users(id),
                action TEXT NOT NULL,
                from_queue_id INTEGER REFERENCES queues(id),
                to_queue_id INTEGER REFERENCES queues(id),
                details TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_tickets_queue_status ON tickets(queue_id, status);
            CREATE INDEX IF NOT EXISTS idx_tickets_created ON tickets(created_at);
            CREATE INDEX IF NOT EXISTS idx_messages_ticket ON messages(ticket_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_audit_ticket ON audit_events(ticket_id, created_at);
            """
        )
        for name in [*QUEUE_DEFAULTS.values(), "Triage"]:
            db.execute("INSERT OR IGNORE INTO queues(name) VALUES (?)", (name,))
        for category, queue_name in QUEUE_DEFAULTS.items():
            queue_id = db.execute("SELECT id FROM queues WHERE name=?", (queue_name,)).fetchone()["id"]
            db.execute("INSERT OR IGNORE INTO routing_rules(category,queue_id) VALUES (?,?)", (category, queue_id))
        db.execute(
            "INSERT OR IGNORE INTO app_settings(key,value) VALUES ('confidence_threshold',?)",
            (str(setting("classification", "confidence_threshold", 0.62)),),
        )

        admin_name = env("DEMO_ADMIN_USERNAME", "admin")
        agent_name = env("DEMO_AGENT_USERNAME", "agent")
        credentials = [
            (admin_name, "Demo Administrator", admin_password, "admin"),
            (agent_name, "Demo Agent", agent_password, "agent"),
        ]
        for username, display_name, password, role in credentials:
            if not db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                db.execute(
                    "INSERT INTO users(username,display_name,password_hash,role) VALUES (?,?,?,?)",
                    (username, display_name, hash_password(password), role),
                )


def queue_id(db: sqlite3.Connection, name: str) -> int:
    row = db.execute("SELECT id FROM queues WHERE name=? AND active=1", (name,)).fetchone()
    if not row:
        raise ValueError(f"Queue '{name}' is not active.")
    return row["id"]


def queue_name(db: sqlite3.Connection, queue: int | None) -> str:
    if queue is None:
        return "Unassigned"
    row = db.execute("SELECT name FROM queues WHERE id=?", (queue,)).fetchone()
    return row["name"] if row else "Unassigned"

