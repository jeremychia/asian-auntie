"""What a user can tell us about a recipe."""

MADE = "yes_made"
NOT_FOR_ME = "not_for_me"
FEEDBACK_VALUES = frozenset({MADE, NOT_FOR_ME})

# only a "not for me" answer carries a reason
SKIP_REASONS = frozenset({"too_complex", "missing_key_ingredient", "not_my_taste"})
