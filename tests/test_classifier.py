from app.classifier import classify, evaluate_dataset, load_dataset


def test_included_corpus_has_600_labeled_tickets_and_required_scripts():
    rows = load_dataset()
    assert len(rows) == 600
    assert {row["language"] for row in rows} == {"en", "hi", "bn"}
    assert {row["category"] for row in rows} == {"billing", "technical", "security incident", "account", "other"}
    assert {row["urgency"] for row in rows} == {"urgent", "normal"}
    assert any(row["language"] == "hi" and row["script"] == "Latin" for row in rows)
    assert any(row["language"] == "bn" and row["script"] == "Latin" for row in rows)
    assert all(row["sample_id"] for row in rows)


def test_held_out_accuracy_is_reported_per_language():
    report = evaluate_dataset()
    assert report["dataset_count"] == 600
    assert report["held_out_count"] == 120
    assert {"Latin", "Devanagari", "Bengali"}.issubset(report["by_script"])
    for task in ("language", "category", "urgency"):
        assert set(report[task]["by_language"]) == {"en", "hi", "bn"}
    assert min(report["language"]["by_language"].values()) >= 0.95


def test_native_and_romanised_language_detection_and_unicode():
    cases = [
        ("मेरा अकाउंट हैक हो गया है", "hi", "Devanagari"),
        ("Amar account theke taka kete geche kintu receipt paini", "bn", "Latin"),
        ("My card payment failed and I need a refund", "en", "Latin"),
        ("আমার অ্যাকাউন্ট থেকে টাকা কেটে গেছে", "bn", "Bengali"),
        ("Mera account login nahi ho raha", "hi", "Latin"),
    ]
    for text, language, script in cases:
        result = classify(text)
        assert result["language"] == language
        assert result["script"] == script
        assert text.encode("utf-8").decode("utf-8") == text


def test_hacked_account_and_ransomware_are_urgent_security():
    for text in (
        "My account was hacked and there is a suspicious login",
        "मेरा अकाउंट हैक हो गया है",
        "র‍্যানসমওয়্যার আমার কাজের ফাইল লক করেছে",
        "Amar account hack hoyeche, suspicious login dekhchi",
    ):
        result = classify(text)
        assert result["category"] == "security incident"
        assert result["urgency"] == "urgent"
        assert result["category_confidence"] >= 0.98


def test_empty_and_nonletter_requests_are_rejected():
    for text in ("", "123456 !!!"):
        try:
            classify(text)
        except ValueError as exc:
            assert "letter" in str(exc)
        else:
            raise AssertionError("Invalid text was accepted")

