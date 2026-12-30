from datetime import date

from app.domain.expiry import latest_allowed_expiry


def test_latest_allowed_expiry_on_leap_day_falls_back_to_28_february():
    assert latest_allowed_expiry(date(2028, 2, 29)) == date(2033, 2, 28)


def test_latest_allowed_expiry_is_five_years_ahead():
    assert latest_allowed_expiry(date(2026, 12, 30)) == date(2031, 12, 30)
