"""Tests for perishables (pantry) routes: dashboard, add, edit, remove items."""

import json
import re
from datetime import date, timedelta

import pytest

from app.models import Item, ItemPhoto, User
from app.extensions import db as _db


@pytest.fixture
def group_items(db, user):
    """Two items sharing the same standard_name (a group) in the pantry."""
    items = [
        Item(
            user_id=user.id,
            name="Soy Sauce",
            standard_name="Light soy sauce",
            item_type="condiment",
            expiry_date=date.today() + timedelta(days=30),
            location="pantry",
        ),
        Item(
            user_id=user.id,
            name="Soy Sauce",
            standard_name="Light soy sauce",
            item_type="condiment",
            expiry_date=date.today() + timedelta(days=60),
            location="pantry",
        ),
    ]
    db.session.add_all(items)
    db.session.commit()
    yield items
    for i in items:
        fresh = _db.session.get(Item, i.id)
        if fresh:
            db.session.delete(fresh)
    db.session.commit()


def future_date(days=30):
    return (date.today() + timedelta(days=days)).isoformat()


@pytest.fixture
def item(db, user):
    i = Item(
        user_id=user.id,
        name="Soy Sauce",
        standard_name="Light soy sauce",
        item_type="condiment",
        expiry_date=date.today() + timedelta(days=30),
        location="pantry",
    )
    db.session.add(i)
    db.session.commit()
    yield i
    refreshed = _db.session.get(Item, i.id)
    if refreshed:
        db.session.delete(refreshed)
        db.session.commit()


def test_dashboard_loads(auth_client):
    r = auth_client.get("/dashboard")
    assert r.status_code == 200


def test_dashboard_shows_item(auth_client, item):
    r = auth_client.get("/dashboard")
    assert r.status_code == 200
    assert b"Soy Sauce" in r.data


def test_dashboard_thumbnails_are_lazy(auth_client, db, user, item):
    photo = ItemPhoto(
        item_id=item.id,
        photo_path=f"users/{user.id}/fakephoto.jpg",
        photo_type="appearance",
        display_order=0,
    )
    db.session.add(photo)
    db.session.commit()
    r = auth_client.get("/dashboard")
    assert b'loading="lazy"' in r.data


def test_dashboard_css_scoping(auth_client):
    assert b"dashboard.css" not in auth_client.get("/items/add").data
    assert b"dashboard.css" in auth_client.get("/dashboard").data


def test_add_item_css_scoping(auth_client):
    assert b"add-item.css" not in auth_client.get("/dashboard").data
    assert b"add-item.css" in auth_client.get("/items/add").data


def test_edit_photos_css_scoping(auth_client, item):
    assert b"edit-photos.css" not in auth_client.get("/dashboard").data
    assert b"edit-photos.css" in auth_client.get(f"/items/{item.id}/photos").data


def test_dashboard_js_extracted(auth_client):
    html = auth_client.get("/dashboard").data.decode()
    assert "applyKanbanHeight" not in html
    assert "dashboard.js" in html


def test_camera_js_not_on_dashboard(auth_client):
    r = auth_client.get("/dashboard")
    assert b"camera.js" not in r.data


def test_camera_js_on_add_item(auth_client):
    r = auth_client.get("/items/add")
    assert b"camera.js" in r.data


def test_add_item_page_loads(auth_client):
    r = auth_client.get("/items/add")
    assert r.status_code == 200


def test_add_item_manual(auth_client, db, user):
    r = auth_client.post(
        "/items/add",
        data={
            "step": "confirm",
            "name": "Fish Sauce",
            "standard_name": "Fish sauce",
            "item_type": "condiment",
            "expiry_date": future_date(60),
            "location": "pantry",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    created = Item.query.filter_by(user_id=user.id, name="Fish Sauce").first()
    assert created is not None
    db.session.delete(created)
    db.session.commit()


def test_manual_add_keeps_the_ingredient_the_user_picked(auth_client, db, user):
    auth_client.post(
        "/items/add",
        data={
            "step": "manual",
            "name": "Kokomilch",
            "standard_name": "Coconut milk",
            "item_type": "other",
            "expiry_date": future_date(60),
        },
    )
    created = Item.query.filter_by(user_id=user.id, name="Kokomilch").one()
    assert created.standard_name == "Coconut milk"
    db.session.delete(created)
    db.session.commit()


def test_confirm_drops_photo_paths_owned_by_another_user(auth_client, db, user):
    import json

    own = f"users/{user.id}/abc_own.jpg"
    off = "https://images.openfoodfacts.org/images/products/123/front.jpg"
    photos = [
        {"path": own, "type": "appearance"},
        {"path": f"users/{user.id + 1}/def_theirs.jpg", "type": "appearance"},
        {"path": off, "type": "appearance"},
    ]
    auth_client.post(
        "/items/add",
        data={
            "step": "confirm",
            "name": "Photo Test",
            "item_type": "sauce",
            "expiry_date": future_date(60),
            "photo_paths_json": json.dumps(photos),
        },
    )
    created = Item.query.filter_by(user_id=user.id, name="Photo Test").one()
    assert [photo.photo_path for photo in created.photos] == [own, off]
    db.session.delete(created)
    db.session.commit()


def test_item_detail_loads(auth_client, item):
    r = auth_client.get(f"/items/{item.id}")
    assert r.status_code == 200
    assert b"Soy Sauce" in r.data


def test_item_detail_requires_login(auth_client, item):
    # Log out, then verify the item detail requires a session
    auth_client.post("/logout", follow_redirects=False)
    r = auth_client.get(f"/items/{item.id}", follow_redirects=False)
    assert r.status_code == 302


def test_item_ownership_enforced_via_api(client, db, item):
    # Create a second user and verify they cannot access the item via the API
    from app.models import User, RefreshToken
    from app.extensions import bcrypt

    other = User(
        username="otherapiuser",
        password_hash=bcrypt.generate_password_hash("apipass123").decode(),
        onboarding_done=True,
    )
    db.session.add(other)
    db.session.commit()

    r_login = client.post(
        "/api/v1/auth/login",
        json={"username": "otherapiuser", "password": "apipass123"},
    )
    assert r_login.status_code == 200
    token = r_login.get_json()["access_token"]

    r = client.get(
        f"/api/v1/items/{item.id}", headers={"Authorization": f"Bearer {token}"}
    )
    assert r.status_code in (403, 404)

    RefreshToken.query.filter_by(user_id=other.id).delete()
    db.session.delete(other)
    db.session.commit()


def test_mark_item_used(auth_client, db, user, item):
    r = auth_client.post(f"/items/{item.id}/use", follow_redirects=True)
    assert r.status_code == 200
    db.session.refresh(item)
    assert item.removed_at is not None
    assert item.removal_reason == "used"


def test_remove_item(auth_client, db, item):
    r = auth_client.post(
        f"/items/{item.id}/remove",
        data={"reason": "discarded"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    db.session.refresh(item)
    assert item.removed_at is not None


def test_update_item_location(auth_client, db, item):
    r = auth_client.post(
        f"/items/{item.id}/location",
        data={"location": "fridge"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    db.session.refresh(item)
    assert item.location == "fridge"


def test_update_item_type(auth_client, db, item):
    r = auth_client.post(
        f"/items/{item.id}/type",
        data={"item_type": "sauce"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    db.session.refresh(item)
    assert item.item_type == "sauce"


def test_edit_item_page_loads(auth_client, item):
    r = auth_client.get(f"/items/{item.id}/edit")
    assert r.status_code == 200


def test_edit_page_offers_the_users_own_locations(auth_client, db, user, item):
    live = db.session.get(User, user.id)
    live.custom_locations = json.dumps(["Wine Cellar"])
    db.session.commit()

    r = auth_client.get(f"/items/{item.id}/edit")
    assert b'<option value="Wine Cellar">' in r.data
    assert b'<option value="Fridge">' not in r.data


def test_update_item_name_and_expiry(auth_client, db, item):
    new_expiry = future_date(90)
    r = auth_client.post(
        f"/items/{item.id}/edit",
        data={
            "name": "Dark Soy Sauce",
            "expiry_date": new_expiry,
            "item_type": "condiment",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    db.session.refresh(item)
    assert item.name == "Dark Soy Sauce"


def test_expired_banner_offers_to_clear_them_not_the_pantry_check(
    auth_client, db, user, item
):
    db.session.add(
        Item(
            user_id=user.id,
            name="Old Sauce",
            item_type="sauce",
            expiry_date=date.today() - timedelta(days=5),
        )
    )
    db.session.commit()

    page = auth_client.get("/dashboard").get_data(as_text=True)
    banner = page[page.index('id="expiry-banner"') :]
    banner = banner[: banner.index("</div>")]
    assert 'action="/items/remove-expired"' in banner
    assert "data-confirm=" in banner
    assert "/audit" not in banner


def test_remove_expired_items(auth_client, db, user):
    expired = Item(
        user_id=user.id,
        name="Old Sauce",
        item_type="sauce",
        expiry_date=date.today() - timedelta(days=5),
        location="pantry",
    )
    db.session.add(expired)
    db.session.commit()
    expired_id = expired.id

    r = auth_client.post("/items/remove-expired", follow_redirects=True)
    assert r.status_code == 200

    refreshed = _db.session.get(Item, expired_id)
    assert refreshed is not None
    assert refreshed.removed_at is not None
    db.session.delete(refreshed)
    db.session.commit()


def test_pantry_tab_is_lit_in_the_pantry_but_not_on_the_add_page(auth_client):
    def pantry_tab(path):
        page = auth_client.get(path).get_data(as_text=True)
        tab_start = page.index('class="tabbar"')
        return page[
            page.index("<a", tab_start) : page.index('aria-label="Pantry"', tab_start)
        ]

    assert "tab--active" in pantry_tab("/dashboard")
    assert "tab--active" not in pantry_tab("/items/add?skip=1")


def test_audit_page_loads(auth_client):
    r = auth_client.get("/audit")
    assert r.status_code == 200


def test_barcode_confirm_renders_off_image_url(auth_client):
    # OFF image URL should appear in the confirm step img tag
    off_url = "https://images.openfoodfacts.org/images/products/123/test.jpg"
    r = auth_client.post(
        "/items/add",
        data={
            "step": "barcode_confirm",
            "name": "Test Product",
            "item_type": "other",
            "shelf_life_days": "90",
            "off_image_path": off_url,
            "barcode": "12345678",
        },
    )
    assert r.status_code == 200
    assert off_url.encode() in r.data


def test_barcode_confirm_no_image_when_off_image_path_empty(auth_client):
    # No photo section when off_image_path is absent
    r = auth_client.post(
        "/items/add",
        data={
            "step": "barcode_confirm",
            "name": "No Image Product",
            "item_type": "other",
            "shelf_life_days": "90",
            "off_image_path": "",
            "barcode": "12345678",
        },
    )
    assert r.status_code == 200
    assert b"add-review-photo" not in r.data


def test_csp_allows_off_image_hosts(auth_client):
    r = auth_client.get("/dashboard")
    csp = r.headers.get("Content-Security-Policy", "")
    assert "images.openfoodfacts.org" in csp


def test_csp_blocks_inline_scripts(auth_client):
    csp = auth_client.get("/dashboard").headers["Content-Security-Policy"]
    script_src = next(part for part in csp.split(";") if "script-src" in part)
    assert "'unsafe-inline'" not in script_src


def test_templates_have_no_inline_scripts():
    """The policy blocks inline code, so any left in a template silently does nothing."""
    import pathlib
    import re

    inline_script = re.compile(r"<script(?![^>]*\bsrc=)(?![^>]*application/json)[^>]*>")
    inline_handler = re.compile(r"\son[a-z]+\s*=", re.IGNORECASE)
    offenders = [
        f"{template.name}: {match.group(0).strip()}"
        for template in pathlib.Path("templates").rglob("*.html")
        for pattern in (inline_script, inline_handler)
        for match in pattern.finditer(template.read_text())
    ]
    assert offenders == []


def test_add_item_uses_user_custom_locations(auth_client, db, user):
    import json
    from app.models import User as _User

    # auth_client's login request causes session.remove(), detaching the user
    # fixture object. Re-query to get a session-attached instance before modifying.
    live = db.session.get(_User, user.id)
    live.custom_locations = json.dumps(["Spice Rack", "Basement Freezer"])
    db.session.commit()

    r = auth_client.get("/items/add?skip=1")
    assert r.status_code == 200
    assert b"Spice Rack" in r.data
    assert b"Basement Freezer" in r.data

    live.custom_locations = None
    db.session.commit()


def test_add_item_confirm_uses_user_custom_locations(auth_client, db, user):
    import json
    from app.models import User as _User

    live = db.session.get(_User, user.id)
    live.custom_locations = json.dumps(["Wine Cellar", "Counter"])
    db.session.commit()

    r = auth_client.post(
        "/items/add",
        data={
            "step": "barcode_confirm",
            "name": "Test Wine",
            "item_type": "other",
            "shelf_life_days": "365",
            "barcode": "12345678",
        },
    )
    assert r.status_code == 200
    assert b"Wine Cellar" in r.data

    live.custom_locations = None
    db.session.commit()


@pytest.fixture
def item_group(db, user):
    """Two items with the same standard_name, sorted by expiry (soonest first)."""
    items = [
        Item(
            user_id=user.id,
            name="Coconut Milk A",
            standard_name="Coconut milk",
            item_type="other",
            expiry_date=date.today() + timedelta(days=10),
        ),
        Item(
            user_id=user.id,
            name="Coconut Milk B",
            standard_name="Coconut milk",
            item_type="other",
            expiry_date=date.today() + timedelta(days=30),
        ),
    ]
    db.session.add_all(items)
    db.session.commit()
    yield items
    for i in items:
        refreshed = _db.session.get(Item, i.id)
        if refreshed:
            db.session.delete(refreshed)
    db.session.commit()


def test_group_detail_loads(auth_client, item_group):
    r = auth_client.get("/items/group/Coconut milk")
    assert r.status_code == 200
    assert b"Coconut milk" in r.data


def test_group_detail_reserve_has_quantity_selector(auth_client, item_group):
    r = auth_client.get("/items/group/Coconut milk")
    assert r.status_code == 200
    # The "How much is left?" section must appear in the action sheets
    assert b"How much is left?" in r.data
    # All four quantity options must be present
    for val in [b"full", b"three_quarters", b"half", b"nearly_gone"]:
        assert val in r.data


def test_group_page_returns_to_itself_when_the_name_has_a_hash(auth_client, db, user):
    batches = [
        Item(
            user_id=user.id, name="Kaya #2", item_type="other", expiry_date=date.today()
        )
        for _ in range(2)
    ]
    db.session.add_all(batches)
    db.session.commit()

    page = auth_client.get("/items/group/Kaya%20%232").get_data(as_text=True)
    next_path = re.search(r'name="next" value="([^"]+)"', page).group(1)
    r = auth_client.post(
        f"/items/{batches[0].id}/quantity",
        data={"quantity_state": "half", "next": next_path},
        follow_redirects=True,
    )
    assert r.status_code == 200


def test_group_detail_quantity_state_update(auth_client, db, item_group):
    reserve = item_group[1]
    r = auth_client.post(
        f"/items/{reserve.id}/quantity",
        data={"quantity_state": "half", "next": "/items/group/Coconut milk"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    db.session.refresh(reserve)
    assert reserve.quantity_state == "half"


def test_bulk_action_mark_used(auth_client, db, user):
    items = [
        Item(
            user_id=user.id,
            name=f"Bulk Item {i}",
            item_type="other",
            expiry_date=date.today() + timedelta(days=10),
        )
        for i in range(2)
    ]
    db.session.add_all(items)
    db.session.commit()
    item_ids = [i.id for i in items]

    r = auth_client.post(
        "/items/bulk-action",
        data={"action": "used", "item_ids": [str(i) for i in item_ids]},
        follow_redirects=True,
    )
    assert r.status_code == 200
    for item_id in item_ids:
        refreshed = _db.session.get(Item, item_id)
        if refreshed:
            assert refreshed.removed_at is not None
            db.session.delete(refreshed)
    db.session.commit()


def test_dashboard_by_location_groups_items(auth_client, db, user):
    fridge_item = Item(
        user_id=user.id,
        name="Oat Milk",
        item_type="dairy",
        expiry_date=date.today() + timedelta(days=5),
        location="fridge",
    )
    pantry_item = Item(
        user_id=user.id,
        name="Fish Sauce",
        item_type="sauce",
        expiry_date=date.today() + timedelta(days=60),
        location="pantry",
    )
    db.session.add_all([fridge_item, pantry_item])
    db.session.commit()

    r = auth_client.get("/dashboard")
    assert r.status_code == 200
    assert b"Fridge" in r.data
    assert b"Pantry" in r.data
    assert b"Oat Milk" in r.data
    assert b"Fish Sauce" in r.data

    db.session.delete(fridge_item)
    db.session.delete(pantry_item)
    db.session.commit()


def test_dashboard_expired_banner_shown(auth_client, db, user):
    expired_item = Item(
        user_id=user.id,
        name="Old Kewpie",
        item_type="condiment",
        expiry_date=date.today() - timedelta(days=3),
        location="fridge",
    )
    db.session.add(expired_item)
    db.session.commit()

    r = auth_client.get("/dashboard")
    assert r.status_code == 200
    assert b"expired" in r.data
    assert b"Old Kewpie" in r.data

    db.session.delete(expired_item)
    db.session.commit()


def test_dashboard_no_location_goes_to_other(auth_client, db, user):
    unlabelled_item = Item(
        user_id=user.id,
        name="Mystery Paste",
        item_type="other",
        expiry_date=date.today() + timedelta(days=20),
        location=None,
    )
    db.session.add(unlabelled_item)
    db.session.commit()

    r = auth_client.get("/dashboard")
    assert r.status_code == 200
    assert b"Mystery Paste" in r.data
    assert b"Other" in r.data

    db.session.delete(unlabelled_item)
    db.session.commit()


def test_dashboard_kanban_columns_equal_class(auth_client, db, user):
    """Every rendered kanban column uses the same CSS class so CSS can enforce equal widths."""
    import re

    items = [
        Item(
            user_id=user.id,
            name="Oat Milk",
            item_type="dairy",
            expiry_date=date.today() + timedelta(days=5),
            location="fridge",
        ),
        Item(
            user_id=user.id,
            name="Fish Sauce",
            item_type="sauce",
            expiry_date=date.today() + timedelta(days=30),
            location="pantry",
        ),
        Item(
            user_id=user.id,
            name="Frozen Peas",
            item_type="other",
            expiry_date=date.today() + timedelta(days=90),
            location="freezer",
        ),
    ]
    db.session.add_all(items)
    db.session.commit()

    r = auth_client.get("/dashboard")
    assert r.status_code == 200

    html = r.data.decode()
    # Each column is an opening div with class="kanban__col"; count them
    cols = re.findall(r'<div\s+class="kanban__col"', html)
    assert len(cols) == 3, f"Expected 3 equal-width columns, found {len(cols)}"
    # All must use exactly "kanban__col" — no per-column variant class that would break equal widths
    variant_cols = re.findall(r'<div\s+class="kanban__col\s+[^"]+"', html)
    assert len(variant_cols) == 0, "Columns must not have per-column variant classes"

    for item in items:
        db.session.delete(item)
    db.session.commit()


# ── move_group ────────────────────────────────────────────────────────────────


def test_move_group_single_item(auth_client, db, item):
    r = auth_client.post(
        "/items/move-group",
        json={"item_ids": [item.id], "location": "fridge"},
    )
    assert r.status_code == 200
    assert r.get_json()["ok"] is True
    db.session.refresh(item)
    assert item.location == "fridge"


def test_move_group_moves_all_items(auth_client, db, group_items):
    ids = [i.id for i in group_items]
    r = auth_client.post(
        "/items/move-group",
        json={"item_ids": ids, "location": "freezer"},
    )
    assert r.status_code == 200
    data = r.get_json()
    assert data["ok"] is True
    assert data["moved"] == 2
    for i in group_items:
        db.session.refresh(i)
        assert i.location == "freezer"


def test_move_group_rejects_other_users_items(client, db, item, user):
    from app.models import User
    from app.extensions import bcrypt

    other = User(
        username="other_move_user",
        password_hash=bcrypt.generate_password_hash("pass123").decode(),
        onboarding_done=True,
    )
    db.session.add(other)
    db.session.commit()

    client.post(
        "/login",
        data={"username": "other_move_user", "password": "pass123"},
        follow_redirects=True,
    )
    r = client.post(
        "/items/move-group",
        json={"item_ids": [item.id], "location": "fridge"},
    )
    assert r.status_code == 404

    db.session.delete(other)
    db.session.commit()


def test_move_group_rejects_empty_ids(auth_client):
    r = auth_client.post(
        "/items/move-group",
        json={"item_ids": [], "location": "fridge"},
    )
    assert r.status_code == 400


def test_move_group_rejects_missing_ids(auth_client):
    r = auth_client.post(
        "/items/move-group",
        json={"location": "fridge"},
    )
    assert r.status_code == 400


def test_move_group_rejects_long_location(auth_client, item):
    r = auth_client.post(
        "/items/move-group",
        json={"item_ids": [item.id], "location": "x" * 33},
    )
    assert r.status_code == 400


def test_move_group_requires_login(client, item):
    r = client.post(
        "/items/move-group",
        json={"item_ids": [item.id], "location": "fridge"},
    )
    assert r.status_code in (302, 401)


def test_barcode_confirm_shows_the_stored_photo(auth_client, user):
    r = auth_client.post(
        "/items/add",
        data={
            "step": "barcode_confirm",
            "name": "Kecap Manis",
            "off_image_path": f"users/{user.id}/abc_front.jpg",
        },
    )
    assert r.status_code == 200
    assert f"/uploads/users/{user.id}/abc_front.jpg".encode() in r.data


@pytest.mark.parametrize(
    "name, confidence, heading",
    [
        ("Fish sauce", 0.9, "Does this look right?"),
        # nothing was read, so the page must not claim it filled anything in
        (None, 0.0, "Add the details"),
    ],
)
def test_photo_step_fills_the_confirm_card_from_recognition(
    auth_client, monkeypatch, name, confidence, heading
):
    import io

    from PIL import Image

    from app.perishables import add
    from app.recognition.service import RecognitionResult

    monkeypatch.setattr(
        add,
        "recognize_items_multi",
        lambda photos: RecognitionResult(
            name=name,
            item_type="condiment",
            confidence=confidence,
            shelf_life_days=None,
            printed_expiry_date=None,
            cache_hit=False,
        ),
    )
    image = io.BytesIO()
    Image.new("RGB", (10, 10)).save(image, format="JPEG")
    image.seek(0)

    r = auth_client.post(
        "/items/add",
        data={"step": "photo", "photos": (image, "bottle.jpg")},
        content_type="multipart/form-data",
    )

    assert r.status_code == 200
    assert heading in r.get_data(as_text=True)
    assert (b'value="Fish sauce"' in r.data) == (name is not None)


def test_pantry_check_card_says_only_what_is_true(auth_client, db, user):
    db.session.add(
        Item(
            user_id=user.id,
            name="Old Sauce",
            item_type="sauce",
            location="cupboard",
            expiry_date=date.today() - timedelta(days=3),
        )
    )
    db.session.commit()

    page = auth_client.get("/audit?zone=cupboard").get_data(as_text=True)
    assert "Expired " in page
    assert "Last seen today" in page
    # the user never said how often they use it, and it has a place
    assert "you said" not in page
    assert "Unsorted item" not in page


def test_audit_counts_a_single_item_in_the_singular(auth_client, item):
    page = auth_client.get("/audit").get_data(as_text=True)
    assert "See all 1 item at once" in page


def test_audit_leaves_an_item_removed_elsewhere_unchanged(auth_client, db, user):
    item = Item(
        user_id=user.id,
        name="Old Miso",
        item_type="condiment",
        expiry_date=date.today(),
        location="fridge",
    )
    db.session.add(item)
    db.session.commit()
    auth_client.get("/audit?zone=fridge")
    item.remove("discarded")  # in another tab, after the check showed it
    db.session.commit()
    removed_at = item.removed_at

    auth_client.post(
        "/audit/commit", data={"action": "used", "item_id": item.id, "zone": "fridge"}
    )

    db.session.refresh(item)
    assert (item.removal_reason, item.removed_at) == ("discarded", removed_at)
    db.session.delete(item)
    db.session.commit()


def test_update_item_refuses_expiry_beyond_five_years(auth_client, db, item):
    original_expiry = item.expiry_date
    auth_client.post(
        f"/items/{item.id}/edit",
        data={"name": item.name, "expiry_date": "9999-12-31", "item_type": "sauce"},
    )
    db.session.refresh(item)
    assert item.expiry_date == original_expiry


def test_update_item_keeps_a_brand_as_long_as_the_column_allows(auth_client, db, item):
    # open food facts brands can run past 128 characters; the column holds 256
    long_brand = "B" * 200
    auth_client.post(
        f"/items/{item.id}/edit",
        data={
            "name": item.name,
            "expiry_date": future_date(30),
            "item_type": "sauce",
            "brands": long_brand,
        },
    )
    db.session.refresh(item)
    assert item.brands == long_brand


def test_barcode_lookup_trims_open_food_facts_text_to_the_column(
    auth_client, monkeypatch
):
    import app.perishables.add as add_module

    monkeypatch.setattr(
        add_module.off,
        "lookup_product",
        lambda barcode: {
            "product_name": "Soy",
            "brands": "B" * 300,
            "quantity": "Q" * 80,
        },
    )
    found = auth_client.post(
        "/items/barcode_lookup", json={"barcode": "12345678"}
    ).get_json()
    assert (len(found["brands"]), len(found["quantity"])) == (256, 64)


def test_move_group_ignores_ids_that_are_not_numbers(auth_client, db, item):
    # postgres refuses a text or object id in the query, so it must never reach it
    r = auth_client.post(
        "/items/move-group",
        json={"item_ids": [item.id, {"id": 1}, "abc"], "location": "fridge"},
    )
    assert r.get_json() == {"ok": True, "moved": 1}


def test_batch_check_records_each_action_and_ignores_a_move(auth_client, db, user):
    def pantry_item(name):
        return Item(
            user_id=user.id, name=name, item_type="sauce", expiry_date=date.today()
        )

    kept, used, tossed, moved = items = [
        pantry_item(name) for name in ("Kept", "Used", "Tossed", "Moved")
    ]
    db.session.add_all(items)
    db.session.commit()

    auth_client.post(
        "/audit/batch-commit",
        data={
            f"action_{kept.id}": "checkin",
            f"action_{used.id}": "used",
            f"action_{tossed.id}": "discard",
            f"action_{moved.id}": "relocate",
        },
    )

    for each in items:
        db.session.refresh(each)
    assert kept.last_checked_at is not None and kept.removed_at is None
    assert (used.removal_reason, tossed.removal_reason) == ("used", "discarded")
    assert (moved.removed_at, moved.last_checked_at) == (None, None)
    for each in items:
        db.session.delete(each)
    db.session.commit()


def test_apply_action_refuses_an_unknown_action(item):
    with pytest.raises(ValueError):
        item.apply_action("skip", at=None)


def test_a_zone_can_be_checked_again_after_it_is_finished(auth_client, db, user):
    def fridge_item(name):
        item = Item(
            user_id=user.id,
            name=name,
            item_type="dairy",
            expiry_date=date.today(),
            location="fridge",
        )
        db.session.add(item)
        db.session.commit()
        return item

    first = fridge_item("Milk")
    auth_client.get("/audit?zone=fridge")
    auth_client.post(
        "/audit/commit",
        data={"action": "checkin", "item_id": first.id, "zone": "fridge"},
    )
    auth_client.get("/audit?zone=fridge&done=1")
    second = fridge_item("Yoghurt")

    page = auth_client.get("/audit?zone=fridge")

    with auth_client.session_transaction() as session:
        queue = session["audit_queue"]
    assert page.status_code == 200 and set(queue) == {first.id, second.id}
    for each in (first, second):
        db.session.delete(each)
    db.session.commit()


def test_a_double_tap_in_the_check_does_not_skip_the_next_item(auth_client, db, user):
    items = [
        Item(
            user_id=user.id,
            name=name,
            item_type="sauce",
            expiry_date=date.today(),
            location="cupboard",
        )
        for name in ("A", "B", "C")
    ]
    db.session.add_all(items)
    db.session.commit()
    auth_client.get("/audit?zone=cupboard")
    with auth_client.session_transaction() as session:
        first_id = session["audit_queue"][0]

    for _ in range(2):
        auth_client.post(
            "/audit/commit",
            data={"action": "used", "item_id": first_id, "zone": "cupboard"},
        )

    with auth_client.session_transaction() as session:
        assert session["audit_idx"] == 1
        assert session["audit_stats"]["skipped"] == 0
    for each in items:
        db.session.delete(each)
    db.session.commit()


def test_manual_add_saves_the_location_in_lowercase(auth_client, db, user):
    # the pantry check groups zones by the saved value, so "Fridge" would be a second fridge
    auth_client.post(
        "/items/add",
        data={
            "step": "manual",
            "name": "Kaya",
            "item_type": "condiment",
            "expiry_date": future_date(30),
            "location": "Fridge",
        },
    )
    created = Item.query.filter_by(user_id=user.id, name="Kaya").one()
    assert created.location == "fridge"
    db.session.delete(created)
    db.session.commit()


def test_saving_the_same_add_form_twice_adds_one_item(auth_client, db, user):
    form = {
        "step": "manual",
        "name": "Kecap Twice",
        "item_type": "sauce",
        "expiry_date": future_date(30),
        "save_token": "0123456789abcdef0123456789abcdef",
    }
    auth_client.post("/items/add", data=form)
    repeat = auth_client.post("/items/add", data=form)

    assert repeat.status_code == 302
    created = Item.query.filter_by(user_id=user.id, name="Kecap Twice").all()
    assert len(created) == 1
    db.session.delete(created[0])
    db.session.commit()


def test_group_page_lists_the_items_its_dashboard_card_counts(auth_client, db, user):
    # the barcoded tin has its own card on the dashboard, so it is not in this group
    def coconut_milk(name, barcode=None):
        return Item(
            user_id=user.id,
            name=name,
            standard_name="Coconut milk",
            barcode=barcode,
            item_type="sauce",
            expiry_date=date.today() + timedelta(days=30),
        )

    items = [
        coconut_milk("Ayam Tin", barcode="9556041612001"),
        coconut_milk("Kara Pack One"),
        coconut_milk("Kara Pack Two"),
    ]
    db.session.add_all(items)
    db.session.commit()

    page = auth_client.get("/items/group/Coconut milk").get_data(as_text=True)

    assert "· 2 batches" in page
    for each in items:
        db.session.delete(each)
    db.session.commit()


def test_an_id_with_a_superscript_digit_is_ignored_not_an_error(auth_client):
    # "²".isdigit() is true, yet int("²") fails
    bulk = auth_client.post(
        "/items/bulk-action", data={"action": "used", "item_ids": ["²"]}
    )
    batch = auth_client.post("/audit/batch-commit", data={"action_²": "used"})
    assert (bulk.status_code, batch.status_code) == (400, 200)


def test_confirm_keeps_one_letter_of_an_eco_score_grade(auth_client, db, user):
    # the column holds one letter, which postgres enforces
    auth_client.post(
        "/items/add",
        data={
            "step": "confirm",
            "name": "Eco Kecap",
            "item_type": "sauce",
            "expiry_date": future_date(30),
            "off_ecoscore_grade": "not-applicable",
        },
    )
    created = Item.query.filter_by(user_id=user.id, name="Eco Kecap").one()
    assert created.off_ecoscore_grade == "n"
    db.session.delete(created)
    db.session.commit()


@pytest.mark.parametrize(
    "name, sent_ingredient, expected",
    [
        # the page sends the current ingredient back; a new name is matched again
        ("Fish Sauce", "Light soy sauce", "Fish sauce"),
        # an emptied ingredient field is matched again from the name
        ("Soy Sauce", "", None),
        # an ingredient the user changed is kept
        ("Soy Sauce", "Dark soy sauce", "Dark soy sauce"),
    ],
)
def test_edit_page_ingredient_follows_the_name_unless_the_user_picks_one(
    auth_client, db, item, name, sent_ingredient, expected
):
    from pantry_core.matching import normalize_ingredient

    auth_client.post(
        f"/items/{item.id}/edit",
        data={
            "name": name,
            "standard_name": sent_ingredient,
            "expiry_date": future_date(30),
            "item_type": "sauce",
        },
    )
    db.session.refresh(item)
    assert item.standard_name == (expected or normalize_ingredient(name))


@pytest.mark.parametrize("page", ["item", "group"])
def test_detail_pages_name_the_location_once_in_the_header(auth_client, db, item, page):
    item.location = "spice rack"
    db.session.commit()
    url = f"/items/{item.id}" if page == "item" else "/items/group/Light soy sauce"
    r = auth_client.get(url)
    assert r.status_code == 200
    # once beside the type under the name, once in the details list
    assert r.data.count(b"Spice rack") == 2


def test_a_new_item_starts_as_other_rather_than_unknown(auth_client):
    page = auth_client.get("/items/add?skip=1").get_data(as_text=True)
    assert '<option selected value="other">' in page
    assert 'value="unknown"' not in page
