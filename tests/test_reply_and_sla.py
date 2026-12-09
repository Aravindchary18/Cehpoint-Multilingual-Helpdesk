import json
import urllib.error
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from app.operations import sla_due
from app.reply import (ReplyProviderError, ReplySafetyFallback, _draft_claims_unverified_action, _draft_matches_language, _draft_requests_sensitive_info, _extract_customer_reply, _safe_fallback_reply, draft_reply)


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
        return FakeResponse({"choices": [{"message": {"content": "পেমেন্টের তথ্য যাচাই করতে অনুগ্রহ করে ট্রানজ্যাকশন আইডি জানান।"}}]})

    with patch("app.reply.urllib.request.urlopen", side_effect=fake_urlopen):
        result = draft_reply(ticket)
    payload = json.loads(captured["request"].data.decode("utf-8"))
    assert captured["request"].full_url == "http://localhost:11434/v1/chat/completions"
    assert "Bangla" in payload["messages"][0]["content"]
    assert "ট্রানজ্যাকশন আইডি জানান" in result
    assert captured["request"].get_header("Authorization") is None


def test_local_ollama_qwen3_uses_native_think_false_api(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("LLM_MODEL", "qwen3:4b")
    ticket = {
        "detected_language": "en", "script": "Latin", "category": "billing", "urgency": "normal",
        "subject": "Invoice download", "body": "I need help downloading my invoice.",
    }
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse({
            "model": "qwen3:4b",
            "message": {
                "role": "assistant",
                "thinking": "This private reasoning must never be displayed.",
                "content": "Please check the Billing section for your invoice. If it is still missing, share only the order reference and date.",
            },
            "done": True,
            "done_reason": "stop",
        })

    with patch("app.reply.urllib.request.urlopen", side_effect=fake_urlopen):
        draft = draft_reply(ticket)
    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert captured["payload"]["model"] == "qwen3:4b"
    assert captured["payload"]["think"] is False
    assert captured["payload"]["stream"] is False
    assert captured["payload"]["messages"][0]["content"].endswith("\n/no_think")
    assert captured["payload"]["options"]["temperature"] == 0.7
    assert captured["payload"]["options"]["top_p"] == 0.8
    assert captured["payload"]["options"]["top_k"] == 20
    assert captured["payload"]["options"]["min_p"] == 0.0
    assert captured["payload"]["options"]["num_predict"] == 256
    assert captured["payload"]["options"]["num_ctx"] == 8192
    assert "reasoning_effort" not in captured["payload"]
    assert "private reasoning" not in draft


def test_local_qwen3_instruct_uses_native_api_without_thinking_controls(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("LLM_MODEL", "qwen3:4b-instruct")
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal",
        "subject": "পেমেন্টের রসিদ", "body": "আমার পেমেন্টের রসিদ দরকার।",
    }
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse({
            "model": "qwen3:4b-instruct",
            "message": {
                "role": "assistant",
                "content": "আপনার রসিদ খুঁজে পেতে অনুগ্রহ করে লেনদেনের আইডি এবং পেমেন্টের তারিখ জানান।",
            },
            "done": True,
            "done_reason": "stop",
        })

    with patch("app.reply.urllib.request.urlopen", side_effect=fake_urlopen):
        draft = draft_reply(ticket)

    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert captured["payload"]["model"] == "qwen3:4b-instruct"
    assert captured["payload"]["stream"] is False
    assert "think" not in captured["payload"]
    assert "/no_think" not in captured["payload"]["messages"][0]["content"]
    assert captured["payload"]["options"]["temperature"] == 0.7
    assert captured["payload"]["options"]["top_p"] == 0.8
    assert captured["payload"]["options"]["top_k"] == 20
    assert captured["payload"]["options"]["min_p"] == 0.0
    assert "অনুগ্রহ করে" in draft


def test_local_qwen3_increases_generation_budget_after_truncation(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("LLM_MODEL", "qwen3:4b-instruct")
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal",
        "subject": "ইনভয়েসের কপি", "body": "আমার ইনভয়েসের কপি দরকার।",
    }
    budgets = []
    responses = [
        FakeResponse({
            "model": "qwen3:4b-instruct",
            "message": {"role": "assistant", "content": "আপনার ইনভয়েস"},
            "done": True,
            "done_reason": "length",
        }),
        FakeResponse({
            "model": "qwen3:4b-instruct",
            "message": {
                "role": "assistant",
                "content": "আপনার ইনভয়েস পেতে অনুগ্রহ করে অর্ডার নম্বর এবং পেমেন্টের তারিখ জানান।",
            },
            "done": True,
            "done_reason": "stop",
        }),
    ]

    def fake_urlopen(request, timeout):
        payload = json.loads(request.data.decode("utf-8"))
        budgets.append(payload["options"]["num_predict"])
        assert "think" not in payload
        assert "/no_think" not in payload["messages"][0]["content"]
        return responses.pop(0)

    with patch("app.reply.urllib.request.urlopen", side_effect=fake_urlopen):
        draft = draft_reply(ticket)

    assert budgets == [256, 384]
    assert "অনুগ্রহ করে" in draft
    assert len(responses) == 0


def test_language_specific_natural_style_examples_are_included(monkeypatch):
    for language, script, expected in (
        ("hi", "Devanagari", "रसीद ढूँढने में मदद"),
        ("bn", "Bengali", "রসিদটি খুঁজে পেতে"),
        ("en", "Latin", "transaction reference"),
    ):
        monkeypatch.setenv("LLM_BASE_URL", "https://api.example.test/v1")
        monkeypatch.setenv("LLM_MODEL", "test-model")
        ticket = {
            "detected_language": language, "script": script, "category": "billing", "urgency": "normal",
            "subject": "Receipt request", "body": "Please help me find my receipt.",
        }
        captured = {}

        def fake_urlopen(request, timeout):
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            response_text = {
                "hi": "कृपया भुगतान की तारीख और ट्रांजैक्शन आईडी साझा करें।",
                "bn": "রসিদটি খুঁজে পেতে পেমেন্টের তারিখ ও ট্রানজ্যাকশন আইডি জানান।",
                "en": "Please share the payment date and transaction reference.",
            }[language]
            return FakeResponse({"choices": [{"message": {"content": response_text}}]})

        with patch("app.reply.urllib.request.urlopen", side_effect=fake_urlopen):
            draft_reply(ticket)
        assert expected in captured["payload"]["messages"][0]["content"]


def test_remote_openai_endpoint_does_not_receive_ollama_specific_reasoning_setting(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.example.test/v1")
    monkeypatch.setenv("LLM_MODEL", "qwen3:4b")
    ticket = {
        "detected_language": "en", "script": "Latin", "category": "billing", "urgency": "normal",
        "subject": "Invoice download", "body": "I need help downloading my invoice.",
    }
    captured = {}

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse({"choices": [{"message": {"content": "Please check the Billing section for your invoice. If it is still missing, share only the order reference and date."}}]})

    with patch("app.reply.urllib.request.urlopen", side_effect=fake_urlopen):
        draft_reply(ticket)
    assert "reasoning_effort" not in captured["payload"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "We need to reason about the ticket first. <think>private reasoning</think>\n"
            "To help locate your invoice, please share only the transaction reference and date.",
            "To help locate your invoice, please share only the transaction reference and date.",
        ),
        (
            "We are given a support issue. We should not invent status. </think>\n"
            "कृपया केवल टिकट आईडी और संबंधित तारीख बताएं।",
            "कृपया केवल टिकट आईडी और संबंधित तारीख बताएं।",
        ),
        (
            "Let's reason. Final reply body: \"আপনার সমস্যাটি বুঝতে পেরেছি। অনুগ্রহ করে টিকিট নম্বর ও তারিখ জানান।\"",
            "আপনার সমস্যাটি বুঝতে পেরেছি। অনুগ্রহ করে টিকিট নম্বর ও তারিখ জানান।",
        ),
    ],
)
def test_qwen_reasoning_is_removed_and_only_customer_reply_remains(raw, expected):
    assert _extract_customer_reply(raw) == expected


def test_unclosed_qwen_thinking_block_is_not_shown_to_customer():
    assert _extract_customer_reply("<think>internal reasoning with no final answer") == ""


@pytest.mark.parametrize(
    "reasoning",
    [
        "We are given a support ticket. We need to reason about the customer's issue. The safest approach is to ask for a reference.",
        "The customer mentioned a refund. We must not assume it was processed. Proposed reply: please share the order ID.",
        "Let me check the constraints. Word count: 12. We are good.",
    ],
)
def test_unwrapped_analysis_is_not_mistaken_for_a_customer_reply(reasoning):
    expected = (
        "please share the order ID."
        if "Proposed reply:" in reasoning
        else ""
    )
    assert _extract_customer_reply(reasoning) == expected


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
    with patch("app.reply.urllib.request.urlopen", return_value=FakeResponse({"choices": [{"message": {"content": "We are checking your payment."}}]})) as provider:
        with pytest.raises(ReplySafetyFallback, match="did not produce a valid Bangla reply") as caught:
            draft_reply(ticket)
    assert provider.call_count == 3
    assert _draft_matches_language(caught.value.fallback_text, ticket)
    assert not _draft_requests_sensitive_info(caught.value.fallback_text)


def test_reply_rejects_english_majority_with_only_a_hindi_fragment(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("LLM_MODEL", "qwen3:4b-instruct")
    ticket = {
        "detected_language": "hi", "script": "Devanagari", "category": "billing", "urgency": "normal",
        "subject": "भुगतान की रसीद", "body": "भुगतान की रसीद नहीं मिली",
    }
    mixed = "नमस्ते. We are checking your transaction, please share your payment ID and date."
    with patch("app.reply.urllib.request.urlopen", return_value=FakeResponse({"choices": [{"message": {"content": mixed}}]})) as provider:
        with pytest.raises(ReplySafetyFallback, match="did not produce a valid Hindi reply") as caught:
            draft_reply(ticket)
    assert provider.call_count == 3
    assert _draft_matches_language(caught.value.fallback_text, ticket)


def test_reply_prompt_uses_ticket_context_and_excludes_private_notes(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("LLM_MODEL", "qwen3:4b-instruct")
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "security incident", "urgency": "urgent",
        "subject": "অ্যাকাউন্টে সন্দেহজনক লেনদেন", "body": "অচেনা লেনদেন দেখছি, দ্রুত সাহায্য করুন",
    }
    captured = {}

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse({"choices": [{"message": {"content": "আপনার অ্যাকাউন্টে অচেনা লেনদেন দেখার জন্য দুঃখিত। অনুগ্রহ করে এখনই আপনার ব্যাংকের অফিসিয়াল সহায়তা নম্বরে যোগাযোগ করুন এবং কোনো ওটিপি বা পাসওয়ার্ড কাউকে দেবেন না।"}}]})

    conversation = [
        {"visibility": "public", "sender": "Customer", "body": "লেনদেনের রেফারেন্স 81, আজ সকাল ৯টা"},
        {"visibility": "internal", "sender": "Agent", "body": "PRIVATE NOTE MUST NOT BE SENT TO MODEL"},
    ]
    with patch("app.reply.urllib.request.urlopen", side_effect=fake_urlopen):
        result = draft_reply(ticket, conversation)
    system = captured["payload"]["messages"][0]["content"]
    user_prompt = captured["payload"]["messages"][1]["content"]
    assert "Bengali script" in system
    assert "Never request passwords" in system
    assert "do not claim the account was secured" in system
    assert ticket["subject"] in user_prompt and ticket["body"] in user_prompt
    assert "PRIVATE NOTE MUST NOT BE SENT TO MODEL" not in user_prompt
    assert "/no_think" not in user_prompt
    assert "কেবল স্বাভাবিক, সহজ বাংলায় বাংলা লিপিতে" in user_prompt
    assert "think" not in captured["payload"]
    assert captured["payload"]["options"]["temperature"] == 0.7
    assert captured["payload"]["options"]["top_p"] == 0.8
    assert captured["payload"]["options"]["top_k"] == 20
    assert captured["payload"]["options"]["min_p"] == 0.0
    assert captured["payload"]["options"]["num_predict"] == 256
    assert "/no_think" not in system
    assert conversation[0]["body"] in user_prompt
    assert captured["timeout"] >= 25
    assert "অ্যাকাউন্টে অচেনা লেনদেন" in result


def test_wrong_language_draft_is_retried_and_corrected_reply_is_returned(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal",
        "subject": "পেমেন্টের রসিদ", "body": "আমার পেমেন্টের রসিদ দরকার",
    }
    wrong = FakeResponse({"choices": [{"message": {"content": "We can help you with your payment receipt. Please share the transaction ID."}}]})
    corrected_text = "আপনার পেমেন্টের রসিদ পেতে অনুগ্রহ করে লেনদেনের আইডি এবং পেমেন্টের তারিখ জানান। আমরা আপনাকে পরবর্তী পদক্ষেপ জানাতে সাহায্য করব।"
    corrected = FakeResponse({"choices": [{"message": {"content": corrected_text}}]})
    with patch("app.reply.urllib.request.urlopen", side_effect=[wrong, corrected]) as provider:
        result = draft_reply(ticket)
    assert result == corrected_text
    assert provider.call_count == 2


def test_truncated_model_completion_is_retried_with_a_shorter_reply(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal",
        "subject": "পেমেন্টের রসিদ", "body": "আমার পেমেন্টের রসিদ দরকার",
    }
    partial = FakeResponse({"choices": [{
        "finish_reason": "length",
        "message": {"content": "আপনার পেমেন্টের রসিদ পেতে"},
    }]})
    complete_text = "পেমেন্টের রসিদ পেতে অনুগ্রহ করে লেনদেনের আইডি ও তারিখ জানান। আমরা আপনাকে সাহায্য করব।"
    complete = FakeResponse({"choices": [{"finish_reason": "stop", "message": {"content": complete_text}}]})
    with patch("app.reply.urllib.request.urlopen", side_effect=[partial, complete]) as provider:
        result = draft_reply(ticket)
    assert result == complete_text
    assert provider.call_count == 2


def test_complete_customer_reply_is_accepted_even_when_provider_hits_token_limit(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("LLM_MODEL", "local-reply-test")
    ticket = {
        "detected_language": "hi", "script": "Devanagari", "category": "account", "urgency": "normal",
        "subject": "लॉगिन समस्या", "body": "लॉगिन नहीं हो रहा है",
    }
    complete_text = "कृपया अपना टिकट आईडी और संबंधित तारीख साझा करें।"
    response = FakeResponse({
        "choices": [{"finish_reason": "length", "message": {"content": complete_text}}],
    })
    with patch("app.reply.urllib.request.urlopen", return_value=response) as provider:
        assert draft_reply(ticket) == complete_text
    assert provider.call_count == 1


def test_incomplete_customer_reply_is_not_accepted_at_token_limit():
    from app.reply import _is_complete_short_reply

    assert not _is_complete_short_reply("नमस्ते, आपकी समस्या")
    assert not _is_complete_short_reply("Please share the order ID and")
    assert not _is_complete_short_reply("This is a very long but punctuated reply " * 10 + ".")


def test_truncated_model_completion_is_not_shown_as_a_reply(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    ticket = {
        "detected_language": "hi", "script": "Devanagari", "category": "account", "urgency": "normal",
        "subject": "लॉगिन समस्या", "body": "लॉगिन नहीं हो रहा है",
    }
    response = FakeResponse({"choices": [{"finish_reason": "length", "message": {"content": "नमस्ते, आपकी समस्या"}}]})
    with patch("app.reply.urllib.request.urlopen", return_value=response) as provider:
        with pytest.raises(ReplySafetyFallback, match="repeatedly truncated") as caught:
            draft_reply(ticket)
    assert provider.call_count == 3
    assert _draft_matches_language(caught.value.fallback_text, ticket)
    assert not _draft_requests_sensitive_info(caught.value.fallback_text)
    assert not _draft_claims_unverified_action(caught.value.fallback_text)


def test_reasoning_only_model_output_uses_safe_editable_fallback(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    ticket = {
        "detected_language": "hi", "script": "Devanagari", "category": "account", "urgency": "normal",
        "subject": "लॉगिन समस्या", "body": "मैं लॉगिन नहीं कर पा रहा हूं।",
    }
    response = FakeResponse({"choices": [{"finish_reason": "stop", "message": {"content": "<think>reasoning without a final answer"}}]})
    with patch("app.reply.urllib.request.urlopen", return_value=response) as provider:
        with pytest.raises(ReplySafetyFallback, match="no customer-facing answer") as caught:
            draft_reply(ticket)
    assert provider.call_count == 3
    assert _draft_matches_language(caught.value.fallback_text, ticket)
    assert not _draft_requests_sensitive_info(caught.value.fallback_text)
    assert not _draft_claims_unverified_action(caught.value.fallback_text)


def test_sensitive_payment_details_are_rejected_and_retried(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal",
        "subject": "রিফান্ড দরকার", "body": "গত সপ্তাহে বাতিল করা অর্ডারের টাকা ফেরত পাইনি",
    }
    unsafe = "রিফান্ডের জন্য আপনার কার্ড নম্বর বা পেমেন্ট আইডি দিতে হবে।"
    safe = "রিফান্ডের অবস্থা যাচাই করতে অনুগ্রহ করে অর্ডার বা লেনদেনের আইডি এবং তারিখ জানান।"
    responses = [
        FakeResponse({"choices": [{"message": {"content": unsafe}}]}),
        FakeResponse({"choices": [{"message": {"content": safe}}]}),
    ]
    with patch("app.reply.urllib.request.urlopen", side_effect=responses) as provider:
        assert draft_reply(ticket) == safe
    assert provider.call_count == 2


def test_persistent_request_for_sensitive_payment_details_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal",
        "subject": "রিফান্ড দরকার", "body": "রিফান্ডের অবস্থা জানাবেন",
    }
    unsafe = "রিফান্ডের জন্য আপনার কার্ড নম্বর দিতে হবে।"
    response = FakeResponse({"choices": [{"message": {"content": unsafe}}]})
    with patch("app.reply.urllib.request.urlopen", return_value=response) as provider:
        with pytest.raises(ReplySafetyFallback, match="Unsafe model output was blocked") as caught:
            draft_reply(ticket)
    assert provider.call_count == 3
    assert caught.value.fallback_text == _safe_fallback_reply(ticket)
    assert not _draft_requests_sensitive_info(caught.value.fallback_text)


def test_safe_warning_not_to_share_otp_or_password_is_allowed(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1/v1")
    ticket = {
        "detected_language": "bn", "script": "Bengali", "category": "security incident", "urgency": "urgent",
        "subject": "সন্দেহজনক লেনদেন", "body": "আমার অ্যাকাউন্টে অচেনা লেনদেন দেখছি",
    }
    safe = "আপনার অ্যাকাউন্টে অচেনা লেনদেন দেখে দুঃখিত। অনুগ্রহ করে ব্যাংকের অফিসিয়াল সহায়তা চ্যানেলে যোগাযোগ করুন এবং কাউকে ওটিপি বা পাসওয়ার্ড দেবেন না।"
    response = FakeResponse({"choices": [{"message": {"content": safe}}]})
    with patch("app.reply.urllib.request.urlopen", return_value=response):
        assert draft_reply(ticket) == safe


@pytest.mark.parametrize(
    "unsafe",
    [
        "Please send your full card number so we can process the refund.",
        "রিফান্ডের জন্য আপনার কার্ড নম্বর দিতে হবে।",
        "कृपया अपना कार्ड नंबर भेजें ताकि हम भुगतान की जांच कर सकें।",
        "Please provide your bank account number to continue.",
        "অনুগ্রহ করে আপনার ওটিপি জানান।",
        "আপনার অ্যাকাউন্ট নম্বর বা পেমেন্ট তারিখ জানা দরকার।",
        "कृपया अपना खाता नंबर भेजें ताकि हम रिफंड कर सकें।",
        "Please share your account number for the refund.",
    ],
)
def test_reply_guard_detects_sensitive_detail_requests(unsafe):
    assert _draft_requests_sensitive_info(unsafe)


@pytest.mark.parametrize(
    "safe_warning",
    [
        "Never share your card number, PIN, or OTP with anyone.",
        "কাউকে ওটিপি বা পাসওয়ার্ড দেবেন না।",
        "কোনো অবস্থাতেই আপনার কার্ড নম্বর শেয়ার করবেন না।",
        "किसी को अपना ओटीपी या पासवर्ड न दें।",
        "कभी भी अपना कार्ड नंबर साझा न करें।",
    ],
)
def test_reply_guard_allows_warnings_against_sharing_secrets(safe_warning):
    assert not _draft_requests_sensitive_info(safe_warning)


@pytest.mark.parametrize(
    "claim",
    [
        "We’ve confirmed your payment was processed.",
        "Your refund has been issued.",
        "हमने आपका रिफंड भेज दिया है।",
        "बिल की राशि सही कर दी गई है। हमने पुष्टि की है।",
        "বিলের পরিমাণ ভুল হওয়ার কথা আমরা স্বীকার করি।",
        "আপনার রিফান্ড পাঠানো হয়েছে।",
    ],
)
def test_unverified_payment_or_resolution_claims_are_detected(claim):
    assert _draft_claims_unverified_action(claim)


@pytest.mark.parametrize(
    "future_claim",
    [
        "दो बार शुल्क कटे हुए हैं, इसलिए रिफंड करवाया जाएगा।",
        "रिफंड आपको मिल जाएगा।",
        "आपकी रसीद भेज दी जाएगी।",
        "हम आपके मामले की जांच कर रहे हैं।",
        "রিফান্ড দেওয়া হবে, চিন্তা করবেন না।",
        "রসিদটি আপনার কাছে পাঠানো হবে।",
        "পেমেন্টের তারিখ দিলে ইনভয়েস পেয়ে যাবেন।",
        "আপনার রসিদটি খুঁজে পেলাম।",
        "আমি আপনার লেনদেন যাচাই করছি।",
        "We will refund the duplicate charge.",
        "Our team is checking your payment now.",
    ],
)
def test_future_promises_and_ongoing_actions_are_rejected(future_claim):
    assert _draft_claims_unverified_action(future_claim)


@pytest.mark.parametrize(
    "safe_reply",
    [
        "कृपया भुगतान की तारीख और ट्रांजैक्शन आईडी साझा करें।",
        "রসিদটি খুঁজে পেতে অনুগ্রহ করে পেমেন্টের তারিখ ও ট্রানজ্যাকশন আইডি জানান।",
        "Please share the transaction reference so we can help identify the payment.",
    ],
)
def test_neutral_requests_for_missing_details_remain_allowed(safe_reply):
    assert not _draft_claims_unverified_action(safe_reply)


def test_unverified_payment_confirmation_is_retried_and_not_returned(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    ticket = {
        "detected_language": "en", "script": "Latin", "category": "billing", "urgency": "normal",
        "subject": "Invoice download", "body": "I paid yesterday but cannot download my invoice.",
    }
    unsafe = "We’ve confirmed your payment was processed. Your invoice is ready."
    safe = "Please open the Billing section and check your recent transactions. If the invoice is still missing, share only the order or transaction reference and its date."
    responses = [
        FakeResponse({"choices": [{"message": {"content": unsafe}}]}),
        FakeResponse({"choices": [{"message": {"content": safe}}]}),
    ]
    with patch("app.reply.urllib.request.urlopen", side_effect=responses) as provider:
        assert draft_reply(ticket) == safe
    assert provider.call_count == 2


@pytest.mark.parametrize(
    "unsafe",
    [
        "आपके खाते की विस्तृत जानकारी या टिकट आईडी की आवश्यकता है।",
        "আপনার অ্যাকাউন্টের বিস্তারিত তথ্য দিলে আমরা সাহায্য করতে পারব।",
    ],
)
def test_reply_guard_rejects_requests_for_account_details(unsafe):
    assert _draft_requests_sensitive_info(unsafe)


@pytest.mark.parametrize(
    "claim",
    [
        "अभी तक कोई रिफंड नहीं किया गया है।",
        "এখনও কোনো রিফান্ড করা হয়নি।",
        "No refund has been processed for your account.",
    ],
)
def test_unverified_negative_payment_status_is_detected(claim):
    assert _draft_claims_unverified_action(claim)


@pytest.mark.parametrize(
    "ticket",
    [
        {"detected_language": "en", "script": "Latin", "category": "billing", "urgency": "normal", "subject": "Invoice", "body": "I cannot download my invoice."},
        {"detected_language": "hi", "script": "Devanagari", "category": "billing", "urgency": "normal", "subject": "रसीद", "body": "मेरी रसीद डाउनलोड नहीं हो रही है।"},
        {"detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal", "subject": "রসিদ", "body": "আমার রসিদ ডাউনলোড হচ্ছে না।"},
    ],
)
def test_safe_fallback_is_localized_and_passes_language_and_safety_guards(ticket):
    fallback = _safe_fallback_reply(ticket)
    assert len(fallback) >= 35
    assert _draft_matches_language(fallback, ticket)
    assert not _draft_requests_sensitive_info(fallback)
    assert not _draft_claims_unverified_action(fallback)


def test_repeated_unsafe_bangla_model_output_returns_validated_safe_fallback(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    ticket = {"detected_language": "bn", "script": "Bengali", "category": "billing", "urgency": "normal", "subject": "বিলের পরিমাণ ভুল", "body": "আমার বিলের পরিমাণ ভুল।"}
    unsafe = "বিলের পরিমাণ ভুল হওয়ার কথা আমরা স্বীকার করি। আপনার বিলের রসিদ দিলে আমরা এটি ঠিক করব।"
    response = FakeResponse({"choices": [{"message": {"content": unsafe}}]})
    with patch("app.reply.urllib.request.urlopen", return_value=response) as provider:
        with pytest.raises(ReplySafetyFallback) as caught:
            draft_reply(ticket)
    assert provider.call_count == 3
    assert caught.value.fallback_text == _safe_fallback_reply(ticket)
    assert _draft_matches_language(caught.value.fallback_text, ticket)
    assert not _draft_requests_sensitive_info(caught.value.fallback_text)
    assert not _draft_claims_unverified_action(caught.value.fallback_text)


def test_sla_deadlines_follow_urgent_and_normal_targets():
    before = datetime.now(timezone.utc)
    urgent = datetime.fromisoformat(sla_due("urgent"))
    normal = datetime.fromisoformat(sla_due("normal"))
    assert 59 <= (urgent - before).total_seconds() / 60 <= 61
    assert 23.9 <= (normal - before).total_seconds() / 3600 <= 24.1

