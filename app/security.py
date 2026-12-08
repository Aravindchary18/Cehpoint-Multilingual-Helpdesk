from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import HTTPException, Request

from .settings import env


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(digest).decode()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, salt_text, digest_text = encoded.split("$", 2)
        if algorithm != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode())
        expected = base64.urlsafe_b64decode(digest_text.encode())
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _secret() -> bytes:
    key = env("APP_SECRET_KEY", "")
    if len(key) < 32 or key == "replace-with-a-random-secret-before-deployment":
        raise RuntimeError("Set APP_SECRET_KEY in .env to a random value of at least 32 characters.")
    return key.encode("utf-8")


def make_session(username: str, role: str) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"u": username, "r": role, "t": int(time.time())}).encode()).decode().rstrip("=")
    signature = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def read_session(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    payload, signature = token.rsplit(".", 1)
    expected = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        padded = payload + "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
        if int(time.time()) - int(data["t"]) > 8 * 60 * 60:
            return None
        return data
    except (ValueError, KeyError, TypeError):
        return None


def current_user(request: Request, db) -> dict:
    data = read_session(request.cookies.get("cehpoint_session"))
    if not data:
        raise HTTPException(status_code=401, detail="Please sign in to continue.")
    user = db.execute("SELECT id, username, display_name, role, active FROM users WHERE username=?", (data["u"],)).fetchone()
    if not user or not user["active"] or user["role"] != data["r"]:
        raise HTTPException(status_code=401, detail="Your session is no longer valid. Please sign in again.")
    return dict(user)


def require_role(user: dict, *roles: str) -> None:
    if user["role"] not in roles:
        raise HTTPException(status_code=403, detail="You do not have permission to perform this action.")

