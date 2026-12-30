import pytest
from structlog.testing import capture_logs

from app.integrations import open_food_facts as off


def test_fetch_image_refuses_hosts_outside_open_food_facts(app):
    with pytest.raises(ValueError):
        off.fetch_image("https://example.com/internal.jpg")


def test_item_type_for_takes_the_first_matching_category():
    assert off.item_type_for(["en:soy-sauces", "en:condiments"]) == "sauce"
    assert off.item_type_for(["en:snacks"]) == "other"


def test_lookup_logs_when_open_food_facts_cannot_be_reached(app, monkeypatch):
    def unreachable(request, timeout):
        raise TimeoutError

    monkeypatch.setattr(off.urllib.request, "urlopen", unreachable)
    with app.app_context(), capture_logs() as logs:
        assert off.lookup_product("12345678") is None
    failures = [log for log in logs if log["event"] == "off_lookup_failed"]
    assert len(failures) == len(off.PRODUCT_DOMAINS)
    assert failures[0]["error"] == "TimeoutError"
