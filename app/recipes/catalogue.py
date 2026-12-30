"""The cuisines and websites in the recipe data, so filters only offer what exists."""

from collections import Counter

from app.recipes.data import RECIPES

CUISINE_COUNTS = dict(Counter(recipe["cuisine"] for recipe in RECIPES))
ALL_CUISINES = sorted(CUISINE_COUNTS)
ALL_SOURCES = sorted({recipe["source"] for recipe in RECIPES})
