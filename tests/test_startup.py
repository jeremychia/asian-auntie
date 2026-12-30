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
