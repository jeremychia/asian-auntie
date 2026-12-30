from datetime import date

MAX_EXPIRY_YEARS = 5


def latest_allowed_expiry(today: date) -> date:
    """The furthest expiry date a user may enter; 29 February maps to 28 February in a non-leap year."""
    try:
        return today.replace(year=today.year + MAX_EXPIRY_YEARS)
    except ValueError:
        return today.replace(year=today.year + MAX_EXPIRY_YEARS, day=28)


# days an item of each type usually keeps, used when no date is printed on it
SHELF_LIFE_DAYS = {
    "produce": 5,
    "tofu": 7,
    "seafood": 7,
    "dairy": 7,
    "sauce": 180,
    "oil": 180,
    "condiment": 180,
    "dried": 180,
    "spice": 180,
    "other": 90,
    "unknown": 90,
}
