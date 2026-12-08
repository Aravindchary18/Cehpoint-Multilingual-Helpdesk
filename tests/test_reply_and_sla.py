import json
import urllib.error
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from app.operations import sla_due
from app.reply import ReplyProviderError, draft_reply


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.payload, ensure_ascii=False).encode("utf-8")


def test_configured_model_draft_uses_customer_language_and_openai_compatible_api(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("LLM_MODEL", "local-bangla-test")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal",
        "subject": "পেমেন্ট সমস্যা", "body": "আমার টাকা কেটে গেছে কিন্তু রসিদ পাইনি",
    }
    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse({"choices": [{"message": {"content": "আপনার পেমেন্টের তথ্য আমরা যাচাই করছি।"}}]})

    with patch("app.reply.urllib.request.urlopen", side_effect=fake_urlopen):
        result = draft_reply(ticket)
    payload = json.loads(captured["request"].data.decode("utf-8"))
    assert captured["request"].full_url == "http://localhost:11434/v1/chat/completions"
    assert "Bangla" in payload["messages"][1]["content"]
    assert any("\u0980" <= char <= "\u09ff" for char in result)
    assert captured["request"].get_header("Authorization") is None


def test_model_unavailable_is_a_clear_provider_error(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    ticket = {"detected_language": "en", "script": "Latin", "category": "other", "urgency": "normal", "subject": "Help", "body": "I need help"}
    with patch("app.reply.urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
        with pytest.raises(ReplyProviderError, match="model is unavailable"):
            draft_reply(ticket)


def test_reply_in_the_wrong_language_is_not_returned_to_the_agent(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal",
        "subject": "পেমেন্ট সমস্যা", "body": "আমার টাকা কেটে গেছে",
    }
    with patch("app.reply.urllib.request.urlopen", return_value=FakeResponse({"choices": [{"message": {"content": "We are checking your payment."}}]})):
        with pytest.raises(ReplyProviderError, match="did not appear to be in Bangla"):
            draft_reply(ticket)


def test_sla_deadlines_follow_urgent_and_normal_targets():
    before = datetime.now(timezone.utc)
    urgent = datetime.fromisoformat(sla_due("urgent"))
    normal = datetime.fromisoformat(sla_due("normal"))
    assert 59 <= (urgent - before).total_seconds() / 60 <= 61
    assert 23.9 <= (normal - before).total_seconds() / 3600 <= 24.1

