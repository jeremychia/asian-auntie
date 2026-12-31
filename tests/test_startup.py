"""Smoke tests that catch import errors before they reach production."""


def test_app_factory_runs(app):
    assert app is not None


def test_pantry_core_imports_without_flask():
    import subprocess
    import sys

    code = "import sys, pantry_core.matching; assert 'flask' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True)


def test_pantry_items_importable_from_canonical_location():
    from pantry_core.items import PANTRY_ITEMS

    assert isinstance(PANTRY_ITEMS, list)
    assert len(PANTRY_ITEMS) > 0


def test_pantry_items_not_in_forms():
    import importlib

    forms = importlib.import_module("app.perishables.forms")
    assert not hasattr(
        forms, "PANTRY_ITEMS"
    ), "PANTRY_ITEMS should live in pantry_core.items, not app.perishables.forms"


def test_service_worker_may_control_every_page(client):
    response = client.get("/static/sw.js")
    assert response.headers.get("Service-Worker-Allowed") == "/"


def test_pages_link_static_files_with_a_version(client):
    page = client.get("/login").get_data(as_text=True)
    assert "/static/style.css?v=" in page


def test_behind_a_proxy_each_visitor_gets_their_own_address(monkeypatch):
    import config
    from app import create_app

    monkeypatch.setattr(config.DevelopmentConfig, "PROXY_HOPS", 1)
    proxied = create_app()

    @proxied.route("/_address")
    def address():
        from flask import request

        return f"{request.remote_addr} {request.scheme}"

    response = proxied.test_client().get(
        "/_address",
        headers={
            # a visitor can write the first entry; the proxy adds the last one
            "X-Forwarded-For": "198.51.100.9, 203.0.113.5",
            "X-Forwarded-Proto": "https",
        },
    )
    assert response.get_data(as_text=True) == "203.0.113.5 https"


def test_production_trusts_one_proxy():
    from config import DevelopmentConfig, ProductionConfig

    assert (ProductionConfig.PROXY_HOPS, DevelopmentConfig.PROXY_HOPS) == (1, 0)


def test_every_migration_has_its_own_revision_id():
    # two files with one id make alembic see two heads, and the deploy's upgrade stops
    import pathlib
    import re
    from collections import Counter

    versions = pathlib.Path(__file__).parent.parent / "migrations" / "versions"
    ids = Counter(
        re.search(r'^revision = "(\w+)"', path.read_text(), re.M).group(1)
        for path in versions.glob("*.py")
    )
    assert [revision for revision, count in ids.items() if count > 1] == []


def test_a_missing_page_leads_back_into_the_app(auth_client, client):
    page = auth_client.get("/items/99999")
    assert page.status_code == 404
    assert 'href="/dashboard"' in page.get_data(as_text=True)


def test_a_missing_api_route_answers_in_json(client):
    response = client.get("/api/v1/no-such-thing")
    assert response.status_code == 404
    assert response.is_json
