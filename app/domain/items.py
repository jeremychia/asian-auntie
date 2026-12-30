ITEM_TYPES = [
    ("unknown", "Unknown"),
    ("sauce", "Sauce"),
    ("oil", "Oil"),
    ("spice", "Spice"),
    ("condiment", "Condiment"),
    ("produce", "Produce"),
    ("dried", "Dried goods"),
    ("tofu", "Tofu"),
    ("seafood", "Seafood"),
    ("dairy", "Dairy"),
    ("other", "Other"),
]

ITEM_TYPE_VALUES = frozenset(value for value, _ in ITEM_TYPES)

REMOVAL_REASONS = frozenset({"used", "discarded", "unwanted", "mistake"})
