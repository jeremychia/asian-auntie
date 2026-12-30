"""Tests for keeping post-login and post-edit redirects on this site."""

import pytest

from app.redirects import same_site_path


@pytest.mark.parametrize("path", ["/dashboard", "/items/3?next=/audit", "/recipes#top"])
def test_same_site_path_keeps_paths_on_this_site(path):
    assert same_site_path(path) == path


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "dashboard",
        "//evil.com",
        "/\\evil.com",
        "/\\/evil.com",
        "https://evil.com",
        "javascript:alert(1)",
        "/\tevil",
        "/\n/evil.com",
    ],
)
def test_same_site_path_refuses_anything_that_leaves_the_site(url):
    assert same_site_path(url) is None


def test_login_ignores_a_backslash_next_address(client, db, user):
    # werkzeug escapes the backslash today; the check must not depend on that
    r = client.post(
        "/login?next=/\\evil.com",
        data={"username": user.username, "password": "password123"},
    )
    assert r.headers["Location"].endswith("/dashboard")
