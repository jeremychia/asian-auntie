from datetime import date

MAX_EXPIRY_YEARS = 5


def latest_allowed_expiry(today: date) -> date:
    """The furthest expiry date a user may enter; 29 February maps to 28 February in a non-leap year."""
    try:
        return today.replace(year=today.year + MAX_EXPIRY_YEARS)
    except ValueError:
        return today.replace(year=today.year + MAX_EXPIRY_YEARS, day=28)
