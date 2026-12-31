from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, available_timezones

TIME_ZONES = frozenset(available_timezones())


def local_today(time_zone: str | None) -> date:
    """Expiry is counted in the user's own days; without a known time zone, in UTC."""
    zone = ZoneInfo(time_zone) if time_zone in TIME_ZONES else timezone.utc
    return datetime.now(zone).date()
