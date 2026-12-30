import json

DEFAULT_LOCATIONS = ["Fridge", "Freezer", "Pantry", "Cupboard", "Counter"]


def user_locations(user) -> list[str]:
    """The user's own storage locations, or the defaults when they have not set any."""
    if user.custom_locations:
        try:
            locations = json.loads(user.custom_locations)
        except (json.JSONDecodeError, TypeError):
            locations = None
        if isinstance(locations, list) and locations:
            return locations
    return DEFAULT_LOCATIONS


def location_code(name: str | None) -> str | None:
    """Items store a location in lowercase; pages show it with the user's own spelling."""
    return (name or "").strip().lower() or None
