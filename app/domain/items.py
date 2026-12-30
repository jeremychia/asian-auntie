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

# null means not recorded, which the pantry shows as full
QUANTITY_STATES = frozenset({"full", "three_quarters", "half", "nearly_gone"})

# days since an item was last checked before it shows amber, then red, by how often it is used
STALE_AFTER_DAYS = {"high": (30, 60), "medium": (90, 180), "low": (180, 365)}
USAGE_FREQUENCIES = frozenset(STALE_AFTER_DAYS)

# what the pantry check can record about an item
PANTRY_ACTIONS = frozenset({"checkin", "used", "discard", "relocate"})
