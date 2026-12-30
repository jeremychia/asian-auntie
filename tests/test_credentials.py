"""Tests for checking a username and password at login."""

from app.auth import credentials
from app.auth.credentials import user_for_login


def test_user_for_login_accepts_only_the_right_password(db, user):
    assert user_for_login(" testuser ", "password123") == user
    assert user_for_login("testuser", "wrong-password") is None


def test_unknown_username_still_runs_a_password_check(db, user, monkeypatch):
    # skipping bcrypt for unknown names made them fail ~300 times faster, revealing which names exist
    checked = []
    real_check = credentials.bcrypt.check_password_hash
    monkeypatch.setattr(
        credentials.bcrypt,
        "check_password_hash",
        lambda password_hash, password: checked.append(password_hash)
        or real_check(password_hash, password),
    )
    assert user_for_login("nobody-here", "password123") is None
    assert len(checked) == 1
