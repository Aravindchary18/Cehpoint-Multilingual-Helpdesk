from __future__ import annotations

import argparse
import json
import os
import tempfile
import sys
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class ReplyTextareaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._inside = False
        self._found = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "textarea" and not self._found:
            attributes = dict(attrs)
            if attributes.get("name") == "body":
                self._inside = True
                self._found = True

    def handle_data(self, data: str) -> None:
        if self._inside:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "textarea" and self._inside:
            self._inside = False

    @property
    def value(self) -> str:
        return "".join(self.parts).strip()


def _extract_reply(page_html: str) -> str:
    parser = ReplyTextareaParser()
    parser.feed(page_html)
    return parser.value


class AlertParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._capture = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        attributes = dict(attrs)
        classes = attributes.get("class", "").split()
        if tag == "div" and "alert" in classes and "error" in classes:
            self._capture = True

    def handle_data(self, data: str) -> None:
        if self._capture:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "div" and self._capture:
            self._capture = False

    @property
    def message(self) -> str:
        return " ".join(" ".join(self.parts).split())


def _provider_error(page_html: str) -> str:
    parser = AlertParser()
    parser.feed(page_html)
    return parser.message


class StatusNoticeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._capture = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        attributes = dict(attrs)
        classes = attributes.get("class", "").split()
        if tag == "p" and attributes.get("role") == "status" and "help-text" in classes:
            self._capture = True

    def handle_data(self, data: str) -> None:
        if self._capture:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "p" and self._capture:
            self._capture = False

    @property
    def message(self) -> str:
        return " ".join(" ".join(self.parts).split())


def _fallback_notice(page_html: str) -> str:
    parser = StatusNoticeParser()
    parser.feed(page_html)
    return parser.message


def _create_ticket(client, *, index: int, subject: str, body: str, expected_language: str) -> dict:
    response = client.post(
        "/api/tickets/import",
        json={
            "customer_name": f"Live acceptance {index}",
            "customer_email": f"live-acceptance-{index}@example.test",
            "subject": subject,
            "body": body,
        },
    )
    if response.status_code != 201:
        raise RuntimeError(f"Ticket import failed ({response.status_code}): {response.text[:600]}")
    ticket = response.json()
    if ticket.get("language") != expected_language:
        raise RuntimeError(
            f"Language mismatch for {ticket.get('ticket_number')}: "
            f"expected {expected_language}, detected {ticket.get('language')}."
        )
    return ticket


def _generate_reply(client, ticket: dict, *, expected_script: str, index: int) -> tuple[str, bool]:
    response = client.post(f"/tickets/{ticket['ticket_number']}/draft")
    if response.status_code != 200:
        raise RuntimeError(
            f"Draft endpoint failed for {ticket['ticket_number']} ({response.status_code}): "
            f"{response.text[:600]}"
        )
    draft = _extract_reply(response.text)
    notice = _fallback_notice(response.text)
    used_fallback = "safe editable" in notice.lower() and "template" in notice.lower()
    if used_fallback:
        print(f"SAFE_TEMPLATE_FALLBACK {ticket['ticket_number']}: {notice}")
    else:
        print(f"MODEL_GENERATED_REPLY {ticket['ticket_number']}")
    if len(draft) < 20:
        provider_error = _provider_error(response.text)
        raise RuntimeError(
            f"No usable live model reply was rendered for {ticket['ticket_number']}. "
            f"Provider/UI error: {provider_error or 'No reply textarea content or visible error alert.'}"
        )
    if len(draft) > 8000:
        raise RuntimeError(f"Reply is unexpectedly long for {ticket['ticket_number']}.")
    if expected_script == "Devanagari" and not any("\u0900" <= ch <= "\u097f" for ch in draft):
        raise RuntimeError(f"Hindi reply did not use Devanagari for {ticket['ticket_number']}.")
    if expected_script == "Bengali" and not any("\u0980" <= ch <= "\u09ff" for ch in draft):
        raise RuntimeError(f"Bangla reply did not use Bengali script for {ticket['ticket_number']}.")
    if expected_script == "Latin" and not any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in draft):
        raise RuntimeError(f"English reply did not use Latin script for {ticket['ticket_number']}.")
    print(json.dumps({
        "ticket": ticket["ticket_number"],
        "language": ticket["language"],
        "script": expected_script,
        "characters": len(draft),
        "reply": draft,
    }, ensure_ascii=False))
    return draft, used_fallback


def _edit_and_persist_reply(client, ticket_number: str, draft: str, language: str) -> None:
    suffixes = {
        "en": "Thank you for your patience.",
        "hi": "आपके धैर्य के लिए धन्यवाद।",
        "bn": "আপনার ধৈর্যের জন্য ধন্যবাদ।",
    }
    edited = f"{draft.rstrip()}\n\n{suffixes[language]}"
    response = client.post(
        f"/tickets/{ticket_number}/reply",
        data={"body": edited},
        follow_redirects=False,
    )
    if response.status_code != 303:
        raise RuntimeError(
            f"Edited reply could not be saved for {ticket_number}: "
            f"{response.status_code} {response.text[:400]}"
        )
    detail = client.get(f"/tickets/{ticket_number}")
    if detail.status_code != 200 or edited not in unescape(detail.text):
        raise RuntimeError(f"Edited reply was not persisted in the ticket thread for {ticket_number}.")
    print(f"EDIT_SAVE_PASS {ticket_number}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Real Ollama-backed Cehpoint reply acceptance tests.")
    parser.add_argument("--sample-count", type=int, default=10, help="Number of Hindi and Bangla dataset tickets each.")
    args = parser.parse_args()
    if args.sample_count < 1 or args.sample_count > 20:
        raise SystemExit("--sample-count must be between 1 and 20.")

    os.environ.setdefault("APP_SECRET_KEY", "ci-only-cehpoint-secret-key-0123456789abcdef")
    os.environ.setdefault("DATABASE_PATH", str(Path(tempfile.gettempdir()) / "cehpoint-live-acceptance.sqlite3"))
    os.environ.setdefault("DEMO_ADMIN_USERNAME", "admin")
    os.environ.setdefault("DEMO_ADMIN_PASSWORD", "ci-admin-password-123456")
    os.environ.setdefault("DEMO_AGENT_USERNAME", "agent")
    os.environ.setdefault("DEMO_AGENT_PASSWORD", "ci-agent-password-123456")
    os.environ.setdefault("PUBLIC_RATE_LIMIT", "500")
    os.environ.setdefault("COOKIE_SECURE", "false")
    os.environ.setdefault("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    os.environ.setdefault("LLM_MODEL", "qwen3:4b-instruct")
    os.environ.setdefault("LLM_TIMEOUT_SECONDS", "180")

    from fastapi.testclient import TestClient
    from app.classifier import load_dataset
    from app.main import RATE_BUCKETS, app

    RATE_BUCKETS.clear()
    with tempfile.TemporaryDirectory(prefix="cehpoint-live-") as temporary:
        os.environ["DATABASE_PATH"] = str(Path(temporary) / "acceptance.sqlite3")
        with TestClient(app) as client:
            login = client.post(
                "/login",
                data={
                    "username": os.environ["DEMO_AGENT_USERNAME"],
                    "password": os.environ["DEMO_AGENT_PASSWORD"],
                },
                follow_redirects=False,
            )
            if login.status_code != 303:
                raise RuntimeError(f"Agent login failed: {login.status_code} {login.text[:300]}")

            demos = [
                (
                    "en", "Latin", "Invoice download help",
                    "I paid yesterday but cannot download my invoice. Please tell me how to get it.",
                ),
                (
                    "hi", "Devanagari", "भुगतान रसीद डाउनलोड नहीं हो रही",
                    "कल भुगतान किया था, लेकिन रसीद डाउनलोड नहीं हो रही। कृपया बताएं कि रसीद कैसे मिलेगी।",
                ),
                (
                    "bn", "Bengali", "ইনভয়েস ডাউনলোড হচ্ছে না",
                    "গতকাল পেমেন্ট করেছি, কিন্তু ইনভয়েস ডাউনলোড করতে পারছি না। কীভাবে ইনভয়েস পাব জানাবেন?",
                ),
            ]
            print("=== THREE-LANGUAGE END-TO-END DEMO ===")
            demo_fallbacks = 0
            for index, (language, script, subject, body) in enumerate(demos, start=1):
                ticket = _create_ticket(
                    client, index=index, subject=subject, body=body, expected_language=language
                )
                draft, used_fallback = _generate_reply(client, ticket, expected_script=script, index=index)
                demo_fallbacks += int(used_fallback)
                _edit_and_persist_reply(client, ticket["ticket_number"], draft, language)

            print("=== 20-TICKET REAL-GENERATION REGRESSION SET ===")
            rows = load_dataset()
            selected: list[tuple[dict, str]] = []
            for language, script in (("hi", "Devanagari"), ("bn", "Bengali")):
                unique: set[tuple[str, str]] = set()
                candidates = [
                    row for row in rows
                    if row.get("language") == language and row.get("script") == script
                ]
                for row in candidates:
                    key = (row["subject"], row["body"])
                    if key in unique:
                        continue
                    unique.add(key)
                    selected.append((row, script))
                    if sum(1 for item, _ in selected if item.get("language") == language) >= args.sample_count:
                        break
                count = sum(1 for item, _ in selected if item.get("language") == language)
                if count < args.sample_count:
                    raise RuntimeError(
                        f"Dataset only contains {count} unique {language}/{script} tickets; "
                        f"need {args.sample_count}."
                    )

            model_generated = 0
            dataset_fallbacks = 0
            for index, (row, script) in enumerate(selected, start=100):
                language = row["language"]
                ticket = _create_ticket(
                    client,
                    index=index,
                    subject=row["subject"],
                    body=row["body"],
                    expected_language=language,
                )
                _draft, used_fallback = _generate_reply(client, ticket, expected_script=script, index=index)
                dataset_fallbacks += int(used_fallback)
                model_generated += int(not used_fallback)

            total_model_generated = model_generated + (3 - demo_fallbacks)
            total_fallbacks = demo_fallbacks + dataset_fallbacks
            print(
                f"LIVE_MODEL_GENERATION_PASS {total_model_generated}/23; "
                f"SAFE_TEMPLATE_FALLBACKS {total_fallbacks}/23"
            )
            if total_fallbacks:
                raise RuntimeError(
                    f"Live acceptance requires actual model-generated drafts for all 23 tickets; "
                    f"the model used {total_fallbacks} safe template fallback(s). "
                    "Do not count those templates as LLM generations."
                )
            print(f"LIVE_GENERATION_PASS {model_generated}/{len(selected)}")
            print("END_TO_END_PASS: three model-generated language demos were edited and persisted; 20 additional model-generated Hindi/Bangla replies passed.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
