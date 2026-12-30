import pytest

from app.integrations import open_food_facts as off


def test_fetch_image_refuses_hosts_outside_open_food_facts(app):
    with pytest.raises(ValueError):
        off.fetch_image("https://example.com/internal.jpg")


def test_item_type_for_takes_the_first_matching_category():
    assert off.item_type_for(["en:soy-sauces", "en:condiments"]) == "sauce"
    assert off.item_type_for(["en:snacks"]) == "other"
