from collections import Counter

from app.recipes.data import RECIPES

CUISINE_COUNTS = dict(Counter(recipe["cuisine"] for recipe in RECIPES))
ALL_CUISINES = sorted(CUISINE_COUNTS)
