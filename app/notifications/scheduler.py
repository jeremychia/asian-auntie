"""Daily expiry reminders, sent at 19:00 UTC.

A user with cooking days (weekday numbers, 0 = Monday) hears from us only on the evening
before one. A user without them hears every evening about items expiring in the next 3 days.
Each user gets at most 2 reminders a run, soonest expiry first.
"""

import json
import logging
from datetime import date, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None

MAX_NOTIFICATIONS_PER_RUN = 2


def _next_cooking_day(from_date: date, cooking_days: list[int]) -> date | None:
    """Return the soonest cooking day on or after from_date."""
    if not cooking_days:
        return None
    for offset in range(8):
        candidate = from_date + timedelta(days=offset)
        if candidate.weekday() in cooking_days:
            return candidate
    return None


def reminder_window(
    today: date, cooking_days: list[int] | None
) -> tuple[date, date, date | None] | None:
    """The first and last expiry dates to remind about tonight, and the cooking day they are for.

    None on an evening that is not the night before a cooking day.
    """
    tomorrow = today + timedelta(days=1)
    if not cooking_days:
        return tomorrow, today + timedelta(days=3), None
    if tomorrow.weekday() not in cooking_days:
        return None
    following = _next_cooking_day(tomorrow + timedelta(days=1), cooking_days)
    return tomorrow, following - timedelta(days=1), tomorrow


def _format_notification(
    item_name: str, expiry: date, cooking_day: date | None, today: date
) -> tuple[str, str]:
    days_left = (expiry - today).days
    urgency = "expires tomorrow" if days_left == 1 else f"expires in {days_left} days"
    if cooking_day:
        body = f"{item_name} {urgency} — use it {cooking_day.strftime('%A')}?"
    else:
        body = f"{item_name} {urgency} — use it soon?"
    return "Time to use something up", body


def _claim_run(db, job_name: str, run_date: date) -> bool:
    """Return True for the first worker to claim this job today, False for every other."""
    from app.models import JobRun

    db.session.add(JobRun(job_name=job_name, run_date=run_date))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return False
    return True


def run_notifications(app, today: date | None = None):
    """Send tonight's expiry reminders to every user with notifications on."""
    today = today or date.today()
    with app.app_context():
        from app.extensions import db
        from app.models import Item, User
        from app.notifications.routes import send_push_notification

        if not _claim_run(db, "notifications", today):
            logger.info("notification_job_already_claimed")
            return

        users = (
            db.session.query(User)
            .filter(User.notifications_enabled.is_(True))
            .filter(User.push_subscription.isnot(None))
            .all()
        )

        for user in users:
            try:
                cooking_days = (
                    json.loads(user.cooking_days) if user.cooking_days else None
                )
                window = reminder_window(today, cooking_days)
                if window is None:
                    continue
                window_start, window_end, cooking_day = window

                expiring_items = (
                    db.session.query(Item)
                    .filter(
                        Item.user_id == user.id,
                        Item.removed_at.is_(None),
                        Item.expiry_date >= window_start,
                        Item.expiry_date <= window_end,
                    )
                    .order_by(Item.expiry_date.asc())
                    .limit(MAX_NOTIFICATIONS_PER_RUN)
                    .all()
                )

                for item in expiring_items:
                    title, body = _format_notification(
                        item.name, item.expiry_date, cooking_day, today
                    )
                    send_push_notification(user, title, body, url="/")
                    logger.info(
                        "notification_sent",
                        extra={"user_id": user.id, "item": item.name},
                    )

            except Exception:
                logger.exception("notification_job_error", extra={"user_id": user.id})


def start_scheduler(app):
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(run_notifications, "cron", hour=19, minute=0, args=[app])
    _scheduler.start()
    logger.info("notification_scheduler_started")
