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
