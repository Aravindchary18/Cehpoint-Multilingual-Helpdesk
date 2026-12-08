from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from .constants import CATEGORIES, LANGUAGES
from .settings import ROOT

DATASET_PATH = ROOT / "data" / "synthetic_tickets.jsonl"


def load_dataset(path: Path = DATASET_PATH) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _pipeline() -> object:
    return make_pipeline(
        TfidfVectorizer(analyzer="char", ngram_range=(2, 5), min_df=1, max_features=30000, sublinear_tf=True),
        LogisticRegression(max_iter=1200, C=4.0, random_state=7),
    )


@lru_cache(maxsize=1)
def models() -> tuple[object, object, object]:
    rows = load_dataset()
    texts = [f"{row['subject']} {row['body']}" for row in rows]
    language = _pipeline().fit(texts, [row["language"] for row in rows])
    category = _pipeline().fit(texts, [row["category"] for row in rows])
    urgency = _pipeline().fit(texts, [row["urgency"] for row in rows])
    return language, category, urgency


def detect_script(text: str) -> tuple[str, str | None]:
    has_devanagari = any(char.isalpha() and "\u0900" <= char <= "\u097f" for char in text)
    has_bengali = any(char.isalpha() and "\u0980" <= char <= "\u09ff" for char in text)
    has_latin = any(char.isalpha() and ("A" <= char <= "Z" or "a" <= char <= "z") for char in text)
    scripts = sum((has_devanagari, has_bengali, has_latin))
    if scripts > 1 or (has_devanagari and has_bengali):
        return "Mixed", None
    if has_devanagari:
        return "Devanagari", "hi"
    if has_bengali:
        return "Bengali", "bn"
    return "Latin", None


_SECURITY_TERMS = re.compile(
    r"\b(ransomware|ransom ware|hacked|hacking|hack|breach|unauthori[sz]ed access|stole my password|data leak)\b"
    r"|हैक|हैकिंग|रैनसमवेयर|बिना अनुमति.*(खाता|अकाउंट)|खाता.*हैक"
    r"|হ্যাক|র‍?্যানসমওয়্যার|অনুমতি ছাড়া.*(অ্যাকাউন্ট|অ্যাকাউন্টে)|অ্যাকাউন্ট.*হ্যাক",
    re.IGNORECASE,
)
_URGENCY_TERMS = re.compile(
    r"\b(urgent|urgently|immediately|emergency|right now|asap|critical)\b"
    r"|\b(zaroori|zaruri|turant|abhi|joruri|ekhoni|ekhon|tatkhonat|taratari)\b"
    r"|तुरंत|अभी|आपातकाल|बहुत जरूरी|जल्दी"
    r"|জরুরি|এখনই|অবিলম্বে|খুব জরুরি|তাড়াতাড়ি",
    re.IGNORECASE,
)


def classify(text: str, subject: str = "") -> dict:
    combined = f"{subject.strip()} {text.strip()}".strip()
    if len(combined) < 2 or not any(char.isalpha() for char in combined):
        raise ValueError("Enter a support request containing at least one letter.")

    script, script_language = detect_script(combined)
    lang_model, category_model, urgency_model = models()
    if script_language:
        language = script_language
        language_confidence = 0.995
    else:
        language_probs = lang_model.predict_proba([combined])[0]
        lang_idx = int(language_probs.argmax())
        language = str(lang_model.classes_[lang_idx])
        language_confidence = float(language_probs[lang_idx])

    category_probs = category_model.predict_proba([combined])[0]
    category_idx = int(category_probs.argmax())
    category = str(category_model.classes_[category_idx])
    category_confidence = float(category_probs[category_idx])

    urgency_probs = urgency_model.predict_proba([combined])[0]
    urgency_idx = int(urgency_probs.argmax())
    urgency = str(urgency_model.classes_[urgency_idx])
    urgency_confidence = float(urgency_probs[urgency_idx])

    if _SECURITY_TERMS.search(combined):
        category, category_confidence = "security incident", max(category_confidence, 0.98)
        urgency, urgency_confidence = "urgent", max(urgency_confidence, 0.98)
    elif _URGENCY_TERMS.search(combined):
        urgency, urgency_confidence = "urgent", max(urgency_confidence, 0.93)
    else:
        # In the absence of explicit urgency language, routine support starts as normal.
        normal_index = list(urgency_model.classes_).index("normal")
        urgency, urgency_confidence = "normal", float(urgency_probs[normal_index])

    if category not in CATEGORIES:
        category, category_confidence = "other", min(category_confidence, 0.5)
    return {
        "language": language,
        "language_name": LANGUAGES.get(language, "Unknown"),
        "script": script,
        "category": category,
        "urgency": urgency,
        "language_confidence": round(language_confidence, 4),
        "category_confidence": round(category_confidence, 4),
        "urgency_confidence": round(urgency_confidence, 4),
        "confidence": round(min(language_confidence, category_confidence, urgency_confidence), 4),
    }


def evaluate_dataset() -> dict:
    """Evaluate held-out samples without using them to fit the models."""
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import accuracy_score

    rows = load_dataset()
    indices = list(range(len(rows)))
    train_idx, test_idx = train_test_split(
        indices, test_size=0.2, random_state=2026, stratify=[row["language"] for row in rows]
    )
    train = [rows[i] for i in train_idx]
    test = [rows[i] for i in test_idx]
    texts_train = [f"{row['subject']} {row['body']}" for row in train]
    texts_test = [f"{row['subject']} {row['body']}" for row in test]
    fitted = [_pipeline().fit(texts_train, [row[key] for row in train]) for key in ("language", "category", "urgency")]
    output = {}
    for name, key, model in zip(("language", "category", "urgency"), ("language", "category", "urgency"), fitted):
        output[name] = {"overall": accuracy_score([row[key] for row in test], model.predict(texts_test)), "by_language": {}}
        for lang in LANGUAGES:
            positions = [i for i, row in enumerate(test) if row["language"] == lang]
            output[name]["by_language"][lang] = accuracy_score(
                [test[i][key] for i in positions], model.predict([texts_test[i] for i in positions])
            )
    output["by_script"] = {}
    for script in sorted({row["script"] for row in test}):
        positions = [i for i, row in enumerate(test) if row["script"] == script]
        group_texts = [texts_test[i] for i in positions]
        script_result = {
            "count": len(positions),
            "script_detection": sum(detect_script(text)[0] == test[i]["script"] for i, text in zip(positions, group_texts)) / len(positions),
        }
        for name, key, model in zip(("language", "category", "urgency"), ("language", "category", "urgency"), fitted):
            script_result[name] = accuracy_score([test[i][key] for i in positions], model.predict(group_texts))
        output["by_script"][script] = script_result
    output["by_variant"] = {}
    for language, script in sorted({(row["language"], row["script"]) for row in test}):
        positions = [i for i, row in enumerate(test) if row["language"] == language and row["script"] == script]
        group_texts = [texts_test[i] for i in positions]
        variant_key = f"{language}:{script}"
        variant_result = {
            "count": len(positions),
            "script_detection": sum(detect_script(text)[0] == test[i]["script"] for i, text in zip(positions, group_texts)) / len(positions),
        }
        for name, key, model in zip(("language", "category", "urgency"), ("language", "category", "urgency"), fitted):
            variant_result[name] = accuracy_score([test[i][key] for i in positions], model.predict(group_texts))
        output["by_variant"][variant_key] = variant_result
    output["held_out_count"] = len(test)
    output["dataset_count"] = len(rows)
    return output

