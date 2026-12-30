"""Tests for the daily notification job."""

from datetime import date, timedelta

from app.models import Item, JobRun
from app.notifications import routes as notification_routes
from app.notifications.scheduler import run_notifications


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
