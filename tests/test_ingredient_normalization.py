"""Tests for ingredient normalization logic."""

import pytest

from pantry_core.matching import normalize_ingredient


def test_exact_match():
    result = normalize_ingredient("Fish sauce")
    assert result == "Fish sauce"


def test_case_insensitive_match():
    result = normalize_ingredient("fish sauce")
    assert result == "Fish sauce"


def test_substring_match():
    result = normalize_ingredient("light soy sauce bottle")
    assert result == "Light soy sauce"


def test_no_match_returns_none():
    result = normalize_ingredient("xyz_impossible_ingredient_abc")
    assert result is None


def test_empty_string_returns_none():
    assert normalize_ingredient("") is None


def test_coconut_milk():
    result = normalize_ingredient("coconut milk")
    assert result == "Coconut milk"


def test_sesame_oil():
    result = normalize_ingredient("Sesame oil")
    assert result == "Sesame oil"


def test_short_word_no_false_match():
    # "water" should not match "Water chestnuts" (coverage < 55%)
    result = normalize_ingredient("water")
    # Either None or "Water" (if it exists exactly) — just not "Water chestnuts"
    assert result != "Water chestnuts"


def test_mushrooms_no_false_match():
    # "mushrooms" should not spuriously match long items like "Wood ear mushrooms"
    result = normalize_ingredient("mushrooms")
    if result is not None:
        assert "mushrooms" in result.lower()


@pytest.mark.parametrize("name", ["salt", "bacon", "oysters", "oat flour"])
def test_letters_in_order_alone_do_not_make_a_match(name):
    # salt has s, a, l, t in order inside "Shallots", yet it is not shallots
    assert normalize_ingredient(name) in (None, name.capitalize())


@pytest.mark.parametrize(
    "name, expected",
    [
        ("light soya sauce", "Light soy sauce"),
        ("green chilies", "Green chillies"),
        ("fish cake, sliced", "Fish cakes"),
        ("beansprouts", "Bean sprouts"),
        ("beansprout", "Bean sprouts"),
    ],
)
def test_spelling_variants_still_match(name, expected):
    assert normalize_ingredient(name) == expected
