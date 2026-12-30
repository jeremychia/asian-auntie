"""Tests for the daily notification job."""

import json
from datetime import date, timedelta

import pytest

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


BROWSER_SUBSCRIPTION = json.dumps(
    {
        "endpoint": "https://fcm.googleapis.com/fcm/send/abc123",
        "keys": {"p256dh": "BNc-key", "auth": "auth-secret"},
    }
)


def _push_failing_with(monkeypatch, status):
    from types import SimpleNamespace

    from pywebpush import WebPushException

    def refuse(**kwargs):
        raise WebPushException("refused", response=SimpleNamespace(status_code=status))

    monkeypatch.setattr(notification_routes, "webpush", refuse)


def test_push_drops_a_subscription_the_push_service_no_longer_has(
    app, db, user, monkeypatch
):
    _push_failing_with(monkeypatch, 410)
    user.notifications_enabled = True
    user.push_subscription = BROWSER_SUBSCRIPTION
    db.session.commit()

    assert notification_routes.send_push_notification(user, "t", "b") is False
    assert (user.push_subscription, user.notifications_enabled) == (None, True)


def test_push_keeps_the_subscription_after_a_passing_failure(
    app, db, user, monkeypatch
):
    _push_failing_with(monkeypatch, 500)
    user.notifications_enabled = True
    user.push_subscription = BROWSER_SUBSCRIPTION
    db.session.commit()

    assert notification_routes.send_push_notification(user, "t", "b") is False
    assert user.push_subscription == BROWSER_SUBSCRIPTION


def test_pages_tell_the_browser_whether_to_save_a_subscription(auth_client, db, user):
    import re

    def push_state():
        page = auth_client.get("/settings").get_data(as_text=True)
        return re.search(r'name="push-state" content="(\w+)"', page).group(1)

    user.notifications_enabled, user.push_subscription = False, "{}"
    db.session.commit()
    assert push_state() == "off"
    user.notifications_enabled = True
    db.session.commit()
    assert push_state() == "saved"
    user.push_subscription = None
    db.session.commit()
    assert push_state() == "missing"


def test_subscribe_keeps_only_a_browser_push_subscription(auth_client, db, user):
    subscription = json.loads(BROWSER_SUBSCRIPTION)
    response = auth_client.post(
        "/notifications/subscribe",
        json={"subscription": {**subscription, "expirationTime": None}},
    )
    db.session.refresh(user)
    assert response.status_code == 200
    assert json.loads(user.push_subscription) == subscription


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://169.254.169.254/latest/meta-data",
        "https://internal.example.com/push",
        "https://fcm.googleapis.com.evil.example/push",
        "http://fcm.googleapis.com/fcm/send/abc",
    ],
)
def test_subscribe_refuses_an_endpoint_that_is_not_a_push_service(
    auth_client, db, user, endpoint
):
    subscription = {**json.loads(BROWSER_SUBSCRIPTION), "endpoint": endpoint}
    response = auth_client.post(
        "/notifications/subscribe", json={"subscription": subscription}
    )
    assert response.status_code == 400


def test_push_never_contacts_a_saved_endpoint_that_is_not_a_push_service(
    app, db, user, monkeypatch
):
    contacted = []
    monkeypatch.setattr(
        notification_routes, "webpush", lambda **kwargs: contacted.append(kwargs)
    )
    user.notifications_enabled = True
    user.push_subscription = json.dumps(
        {**json.loads(BROWSER_SUBSCRIPTION), "endpoint": "http://10.0.0.5/admin"}
    )
    db.session.commit()

    assert notification_routes.send_push_notification(user, "t", "b") is False
    assert contacted == []
