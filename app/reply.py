from __future__ import annotations

import json
import urllib.error
import urllib.request

from .constants import LANGUAGES
from .settings import env, setting
from .classifier import detect_script, models


class ReplyProviderError(RuntimeError):
    pass


def _endpoint(base_url: str) -> str:
    base_url = base_url.rstrip("/")
    return base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"


def _draft_matches_language(text: str, ticket: dict) -> bool:
    expected = ticket["detected_language"]
    script, _ = detect_script(text)
    has_hindi = any(char.isalpha() and "\u0900" <= char <= "\u097f" for char in text)
    has_bangla = any(char.isalpha() and "\u0980" <= char <= "\u09ff" for char in text)
    if expected == "hi" and ticket.get("script") != "Latin":
        return has_hindi and not has_bangla
    if expected == "bn" and ticket.get("script") != "Latin":
        return has_bangla and not has_hindi
    if script != "Latin":
        return False
    language_model = models()[0]
    probabilities = language_model.predict_proba([text])[0]
    best = int(probabilities.argmax())
    return language_model.classes_[best] == expected and float(probabilities[best]) >= 0.5


def draft_reply(ticket: dict, conversation: list[dict] | None = None) -> str:
    base_url = env("LLM_BASE_URL", str(setting("llm", "base_url", "http://localhost:11434/v1"))).strip()
    model = env("LLM_MODEL", str(setting("llm", "model", "llama3.2"))).strip()
    api_key = env("LLM_API_KEY", "").strip()
    timeout = float(env("LLM_TIMEOUT_SECONDS", str(setting("llm", "timeout_seconds", 25))))
    if not base_url or not model:
        raise ReplyProviderError("Configure LLM_BASE_URL and LLM_MODEL in .env or config/settings.toml.")

    language = LANGUAGES.get(ticket["detected_language"], "the customer's language")
    if ticket.get("script") == "Latin" and ticket["detected_language"] in ("hi", "bn"):
        script_note = " Use the customer's romanised script and natural wording."
    else:
        script_note = " Use the customer's usual native script."
    prior = "\n".join(f"{m.get('visibility','public')}: {m['body']}" for m in (conversation or [])[-6:])
    prompt = (
        f"Draft a concise, empathetic customer-support reply in {language}. {script_note} "
        "Do not claim that an action has already been completed. Ask only for information necessary to resolve the issue. "
        "Return only the reply text, with no label or explanation.\n\n"
        f"Category: {ticket['category']}\nUrgency: {ticket['urgency']}\nSubject: {ticket['subject']}\n"
        f"Customer message: {ticket['body']}\nConversation so far:\n{prior}"
    )
    payload = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a careful multilingual helpdesk reply drafter."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 300,
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(_endpoint(base_url), data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1000).decode("utf-8", errors="replace")
        raise ReplyProviderError(f"The configured model endpoint returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ReplyProviderError(
            "The reply model is unavailable. Start the configured local model or check the API endpoint and credentials."
        ) from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ReplyProviderError("The model endpoint returned invalid JSON.") from exc
    try:
        draft = result["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ReplyProviderError("The model endpoint response did not contain a chat reply.") from exc
    if not draft or len(draft) > 8000:
        raise ReplyProviderError("The model endpoint returned an empty or oversized draft.")
    if not _draft_matches_language(draft, ticket):
        raise ReplyProviderError(
            f"The model draft did not appear to be in {LANGUAGES.get(ticket['detected_language'], 'the customer language')}. "
            "Generate another draft or write one manually before sending."
        )
    return draft

