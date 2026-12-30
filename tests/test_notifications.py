"""Tests for the daily notification job."""

from datetime import date, timedelta

from app.models import Item, JobRun
from app.notifications import routes as notification_routes
from app.notifications.scheduler import reminder_window, run_notifications


def test_notifications_send_once_when_every_worker_runs_the_job(
    app, db, user, monkeypatch
):
    sent = []
    monkeypatch.setattr(
        notification_routes,
        "send_push_notification",
        lambda user, title, body, url="/": sent.append(body),
    )
    user.notifications_enabled = True
    user.push_subscription = "{}"
    db.session.add(
        Item(
            user_id=user.id,
            name="Tofu",
            item_type="tofu",
            expiry_date=date.today() + timedelta(days=1),
        )
    )
    db.session.commit()

    run_notifications(app)
    run_notifications(app)

    assert len(sent) == 1
    JobRun.query.delete()
    db.session.commit()


THURSDAY = date(2027, 1, 7)
FRIDAY = date(2027, 1, 8)
SATURDAY, MONDAY, THURSDAY_NUMBER = 5, 0, 3


def test_reminder_window_waits_for_the_evening_before_a_cooking_day():
    assert reminder_window(THURSDAY, [SATURDAY]) is None


def test_reminder_window_runs_until_the_day_before_the_next_cooking_day():
    # on friday evening with saturday cooking, the next chance to cook is a week later
    assert reminder_window(FRIDAY, [SATURDAY]) == (
        date(2027, 1, 9),
        date(2027, 1, 15),
        date(2027, 1, 9),
    )
    # sunday evening with monday and thursday cooking covers monday to wednesday
    assert reminder_window(date(2027, 1, 10), [MONDAY, THURSDAY_NUMBER]) == (
        date(2027, 1, 11),
        date(2027, 1, 13),
        date(2027, 1, 11),
    )


def test_reminder_window_without_cooking_days_covers_the_next_three_days():
    expected = (date(2027, 1, 8), date(2027, 1, 10), None)
    assert reminder_window(THURSDAY, None) == expected
    assert reminder_window(THURSDAY, []) == expected


def test_notifications_skip_a_cooking_day_user_until_the_night_before(
    app, db, user, monkeypatch
):
    import json

    sent = []
    monkeypatch.setattr(
        notification_routes,
        "send_push_notification",
        lambda user, title, body, url="/": sent.append(body),
    )
    user.notifications_enabled = True
    user.push_subscription = "{}"
    user.cooking_days = json.dumps([SATURDAY])
    db.session.add(
        Item(
            user_id=user.id,
            name="Tofu",
            item_type="tofu",
            expiry_date=date(2027, 1, 10),
        )
    )
    db.session.commit()

    run_notifications(app, today=THURSDAY)
    run_notifications(app, today=FRIDAY)

    assert sent == ["Tofu expires in 2 days — use it Saturday?"]
    JobRun.query.delete()
    db.session.commit()
