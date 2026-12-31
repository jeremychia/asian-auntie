from datetime import date

from sqlalchemy import text

from app.models import Item, ItemPhoto, User


def test_delete_account_removes_items_with_photos(auth_client, db, user):
    item = Item(
        user_id=user.id, name="Tofu", item_type="tofu", expiry_date=date.today()
    )
    db.session.add(item)
    db.session.flush()
    db.session.add(ItemPhoto(item_id=item.id, photo_path=f"users/{user.id}/a.jpg"))
    db.session.commit()
    user_id, item_id = user.id, item.id
    db.session.execute(text("PRAGMA foreign_keys=ON"))  # postgres always checks these

    try:
        auth_client.post(
            "/settings/delete-account", data={"confirm": "DELETE MY ACCOUNT"}
        )
    finally:
        db.session.execute(text("PRAGMA foreign_keys=OFF"))

    db.session.expire_all()
    assert db.session.get(User, user_id) is None
    assert ItemPhoto.query.filter_by(item_id=item_id).count() == 0


def test_settings_pages_load(auth_client):
    for path in ("/settings", "/settings/delete-account", "/items/add?skip=1"):
        assert auth_client.get(path).status_code == 200, path


def test_log_out_lives_in_settings_not_in_the_tab_bar(auth_client):
    dashboard = auth_client.get("/dashboard").get_data(as_text=True)
    tabbar = dashboard[dashboard.index('class="tabbar"') :]
    assert "/logout" not in tabbar[: tabbar.index("</nav>")]
    assert 'action="/logout"' in auth_client.get("/settings").get_data(as_text=True)


def test_the_coffee_link_is_the_last_section_in_settings(auth_client):
    page = auth_client.get("/settings").get_data(as_text=True)
    sections = page.split('<section class="settings-section')[1:]
    assert "buymeacoffee.com" in sections[-1]
    assert not any("buymeacoffee.com" in section for section in sections[:-1])


DELETED_WITH_THE_ACCOUNT = {
    "items",
    "item_photos",
    "recipe_engagements",
    "refresh_tokens",
}


def test_account_deletion_covers_every_table_that_holds_a_users_data(db):
    # a new table here must also be cleared in settings.routes.delete_account, then listed
    owners = {"users"}
    holding_user_data = set()
    for table in db.metadata.sorted_tables:
        if {key.column.table.name for key in table.foreign_keys} & owners:
            holding_user_data.add(table.name)
            owners.add(table.name)
    assert holding_user_data == DELETED_WITH_THE_ACCOUNT
