"""Tests for turning the vision model's answer into a recognition result."""

from datetime import date

from app.models import RecognitionCache
from app.recognition.service import _get_cached_result, _result_from_json


def test_result_keeps_a_well_formed_answer():
    result = _result_from_json(
        {
            "name": " Fish sauce ",
            "item_type": "sauce",
            "confidence": 0.9,
            "shelf_life_days": 365,
            "printed_expiry_date": "2027-06-01",
        },
        cache_hit=False,
    )
    assert (result.name, result.item_type, result.confidence) == (
        "Fish sauce",
        "sauce",
        0.9,
    )
    assert (result.shelf_life_days, result.printed_expiry_date) == (
        365,
        date(2027, 6, 1),
    )


def test_result_replaces_unusable_values_with_not_known():
    # each value here once reached the add page as-is; a text shelf life crashed it
    result = _result_from_json(
        {
            "name": 42,
            "item_type": "beverage",
            "confidence": "very sure",
            "shelf_life_days": "7 days",
            "printed_expiry_date": "next june",
        },
        cache_hit=False,
    )
    assert (result.name, result.item_type, result.confidence) == (None, "unknown", 0.0)
    assert (result.shelf_life_days, result.printed_expiry_date) == (None, None)


def test_result_clamps_confidence_and_refuses_an_endless_shelf_life():
    result = _result_from_json(
        {"confidence": 7, "shelf_life_days": 10**9}, cache_hit=False
    )
    assert (result.confidence, result.shelf_life_days) == (1.0, None)


def test_cached_answers_saved_before_these_checks_are_cleaned_on_read(db):
    db.session.add(
        RecognitionCache(
            image_hash="a" * 64,
            result_json='{"name": "Tofu", "item_type": "tofu", "shelf_life_days": "a week"}',
        )
    )
    db.session.commit()
    cached = _get_cached_result("a" * 64)
    assert (cached.name, cached.shelf_life_days) == ("Tofu", None)


def test_photos_stop_being_read_once_the_time_budget_is_spent(monkeypatch):
    from app.recognition import service

    clock = [0.0]
    calls = []

    def slow_recognition(image_bytes):
        calls.append(image_bytes)
        clock[0] += 40  # a slow provider: 40 seconds a photo
        return service._stub_result()

    monkeypatch.setattr(service.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(service, "recognize_item", slow_recognition)

    service.recognize_items_multi([(b"a", "label"), (b"b", "label"), (b"c", "label")])
    assert calls == [b"a", b"b"]


def test_vision_calls_do_not_retry(monkeypatch):
    import openai

    from app.recognition import service

    made = {}

    class RecordingClient:
        def __init__(self, **settings):
            made.update(settings)
            raise RuntimeError("stop before the network")

    monkeypatch.setattr(openai, "OpenAI", RecordingClient)
    try:
        service._call_vision_api("key", None, "model", "groq", b"x", "hash")
    except RuntimeError:
        pass
    assert (made["max_retries"], made["timeout"]) == (0, 20)
