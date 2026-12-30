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
