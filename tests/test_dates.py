from datetime import datetime, timezone

from app.domain.dates import local_today
from app.models import Item, User


def _zone_on_another_day():
    """A zone whose date differs from UTC right now: +14 from 10:00 UTC, −11 before 11:00 UTC."""
    utc_today = datetime.now(timezone.utc).date()
    for zone in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):
        if local_today(zone) != utc_today:
            return zone, utc_today, local_today(zone)


def test_an_unknown_time_zone_counts_days_in_utc():
    utc_today = datetime.now(timezone.utc).date()
    assert local_today(None) == utc_today
    assert local_today("../../etc/passwd") == utc_today


def test_clearing_expired_items_uses_the_users_own_today(auth_client, db, user):
    zone, utc_today, their_today = _zone_on_another_day()
    live = db.session.get(User, user.id)
    live.time_zone = zone
    # expired on exactly one of the two calendars
    item = Item(
        user_id=user.id,
        name="Tofu",
        item_type="tofu",
        expiry_date=min(utc_today, their_today),
    )
    db.session.add(item)
    db.session.commit()

    auth_client.post("/items/remove-expired")

    db.session.expire_all()
    removed = db.session.get(Item, item.id).removed_at is not None
    assert removed == (their_today > utc_today)


def test_time_zone_is_saved_only_when_it_is_a_real_zone(auth_client, db, user):
    assert (
        auth_client.post(
            "/settings/time-zone", json={"time_zone": "Asia/Singapore"}
        ).status_code
        == 200
    )
    assert (
        auth_client.post(
            "/settings/time-zone", json={"time_zone": "Mars/Olympus_Mons"}
        ).status_code
        == 400
    )

    db.session.expire_all()
    assert db.session.get(User, user.id).time_zone == "Asia/Singapore"
