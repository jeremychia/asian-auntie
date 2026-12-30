"""Map a raw ingredient name to one canonical PANTRY_ITEMS entry."""

import re
from functools import lru_cache

from pantry_core.items import PANTRY_ITEMS


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text)


def _letters_in_order(shorter: str, longer: str) -> bool:
    remaining = iter(longer)
    return all(letter in remaining for letter in shorter)


def _same_word(first: str, second: str) -> bool:
    """True for spellings of one word, such as soy and soya or chillies and chilies."""
    shorter, longer = sorted((first, second), key=len)
    return len(shorter) / len(longer) >= 0.75 and _letters_in_order(shorter, longer)


def _every_word_found(needed: list[str], given: list[str]) -> bool:
    return all(any(_same_word(need, word) for word in given) for need in needed)


@lru_cache(maxsize=512)
def normalize_ingredient(name: str) -> str | None:
    """Return the best-matching PANTRY_ITEMS entry for a given name, or None."""
    if not name:
        return None
    query = name.lower().strip()
    query_joined = query.replace(" ", "")
    query_words = _words(query)

    def score(candidate: str) -> float:
        item = candidate.lower()
        if query in item:
            # the name must cover most of the item, so "water" is not "Water chestnuts"
            coverage = len(query) / len(item)
            return (100 + coverage * 10) if coverage >= 0.55 else 0
        if item in query:
            # the item inside a longer name, such as "gochugaru" in "chilli powder/gochugaru"
            return 100 + len(item) / len(query) * 10
        item_joined = item.replace(" ", "")
        if item_joined in query_joined:
            # "beansprouts" for "Bean sprouts"
            return 50 + len(item_joined) / len(query_joined) * 10
        if query_joined in item_joined and len(query_joined) / len(item_joined) >= 0.85:
            # "beansprout" for "Bean sprouts", but "oysters" is not "Oyster sauce"
            return 50 + len(query_joined) / len(item_joined) * 10
        # spelling variants: letters in order, and every word of the item in the name,
        # so "light soya sauce" is "Light soy sauce" but "salt" is not "Shallots"
        shorter, longer = sorted((query, item), key=len)
        if len(shorter) / len(longer) < 0.5:
            return 0
        if _letters_in_order(shorter, longer) and _every_word_found(
            _words(item), query_words
        ):
            return 10 + len(shorter) / len(longer) * 10
        return 0

    best_score, best_item = max(
        ((score(item), item) for item in PANTRY_ITEMS), key=lambda scored: scored[0]
    )
    return best_item if best_score > 0 else None
