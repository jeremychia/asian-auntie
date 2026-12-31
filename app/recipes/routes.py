from datetime import datetime, timezone

from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError
from app.domain.recipes import FEEDBACK_VALUES, MADE, NOT_FOR_ME, SKIP_REASONS
from app.extensions import db
from app.models import Item, RecipeEngagement
from app.logging_config import get_logger
from app.recipes.catalogue import ALL_CUISINES, ALL_SOURCES
from app.recipes.data import RECIPES
from pantry_core.items import PANTRY_ITEMS
from app.recipes.search import (
    _RECIPE_ID_TO_IDX,
    find_recipes,
    score_recipe,
    shown_cook_time,
    sort_recipes,
)

recipes_bp = Blueprint("recipes", __name__)
logger = get_logger(__name__)


def _skipped_and_made_recipe_ids(user_id):
    """The recipes this user said were not for them, and the ones they made."""
    answers = RecipeEngagement.query.filter(
        RecipeEngagement.user_id == user_id,
        RecipeEngagement.feedback.in_(FEEDBACK_VALUES),
    ).with_entities(RecipeEngagement.recipe_id, RecipeEngagement.feedback)
    by_feedback = {NOT_FOR_ME: [], MADE: []}
    for recipe_id, feedback in answers:
        by_feedback[feedback].append(recipe_id)
    return by_feedback[NOT_FOR_ME], by_feedback[MADE]


def _engagement_for(recipe_id):
    """This user's engagement row for the recipe, added to the session if new."""
    engagement = RecipeEngagement.query.filter_by(
        user_id=current_user.id, recipe_id=recipe_id
    ).first()
    if engagement is None:
        engagement = RecipeEngagement(
            user_id=current_user.id, recipe_id=recipe_id, view_count=0, click_count=0
        )
        db.session.add(engagement)
    engagement.engaged_at = datetime.now(timezone.utc)
    return engagement


def _save_engagement():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Conflict"}), 409
    return None


def _ingredient_names(pantry_items):
    """The name each item is matched to recipes by: its pantry ingredient, else what the user typed."""
    return [item.standard_name or item.name for item in pantry_items]


def _get_pantry_items(user, include_expired_days=None):
    """Get pantry items, optionally including expired items within N days."""
    today = user.today()
    query = (
        Item.query.filter_by(user_id=user.id)
        .filter(Item.removed_at.is_(None))
        .order_by(Item.name.asc())
    )

    if include_expired_days is None:
        include_expired_days = user.expired_items_days

    if include_expired_days > 0:
        from datetime import timedelta

        cutoff = today - timedelta(days=include_expired_days)
        query = query.filter(Item.expiry_date >= cutoff)
    else:
        query = query.filter(Item.expiry_date >= today)

    return query.all()


@recipes_bp.route("/recipes")
@login_required
def index():
    import json as _json

    pantry_items = _get_pantry_items(current_user)
    skipped_ids, made_ids = _skipped_and_made_recipe_ids(current_user.id)
    cuisine_prefs = (
        _json.loads(current_user.cuisine_prefs) if current_user.cuisine_prefs else []
    )
    return render_template(
        "recipes/index.html",
        pantry_items=pantry_items,
        pantry_names=_ingredient_names(pantry_items),
        pantry_vocab=PANTRY_ITEMS,
        skipped_ids=skipped_ids,
        made_ids=made_ids,
        user_expired_items_days=current_user.expired_items_days,
        cuisine_prefs=cuisine_prefs,
        all_cuisines=ALL_CUISINES,
        all_sources=ALL_SOURCES,
    )


PAGE_SIZE = 10


@recipes_bp.route("/recipes/search", methods=["POST"])
@login_required
def search():
    data = request.get_json(silent=True) or {}
    try:
        page = max(1, int(data.get("page", 1)))
        cook_time_min = int(data.get("cook_time_min", 0))
        cook_time_max = (
            int(data["cook_time_max"])
            if data.get("cook_time_max") is not None
            else None
        )
    except (TypeError, ValueError):
        return (
            jsonify({"error": "page, cook_time_min and cook_time_max must be numbers"}),
            422,
        )
    ingredients = [str(i).strip() for i in data.get("ingredients", []) if i]
    show_all = bool(data.get("show_all", False))
    results = sort_recipes(
        find_recipes(
            ingredients,
            title=str(data.get("title", "")).strip().lower(),
            cuisines=[str(c).strip() for c in data.get("cuisines", []) if c],
            website=str(data.get("website", "")).strip(),
            cook_time_min=cook_time_min,
            cook_time_max=cook_time_max,
        ),
        str(data.get("sort", "match")).strip(),
    )

    total = len(results)
    if show_all:
        page_results = results
        has_more = False
    else:
        start = (page - 1) * PAGE_SIZE
        end = start + PAGE_SIZE
        page_results = results[start:end]
        has_more = end < total

    logger.info(
        "recipe_search",
        user_id=current_user.id,
        ingredient_count=len(ingredients),
        result_count=total,
        page=page,
    )

    return jsonify({"results": page_results, "total": total, "has_more": has_more})


_RECIPE_IDS = {r["id"] for r in RECIPES}


@recipes_bp.route("/recipes/<recipe_id>")
@login_required
def detail(recipe_id: str):
    recipe_idx = _RECIPE_ID_TO_IDX.get(recipe_id)
    if recipe_idx is None:
        return "Recipe not found", 404

    recipe = RECIPES[recipe_idx]
    # score against the ingredients the search card used, so both pages agree
    user_ingredients = [
        name.strip() for name in request.args.getlist("with") if name.strip()
    ][:50] or _ingredient_names(_get_pantry_items(current_user))
    scored_recipe = score_recipe(recipe, recipe_idx, user_ingredients)

    if not scored_recipe:
        scored_recipe = {**recipe, "cook_time": shown_cook_time(recipe)}

    skipped_ids, made_ids = _skipped_and_made_recipe_ids(current_user.id)

    return render_template(
        "recipes/detail.html",
        recipe=scored_recipe,
        skipped_ids=skipped_ids,
        made_ids=made_ids,
    )


@recipes_bp.route("/recipes/<recipe_id>/view", methods=["POST"])
@login_required
def track_view(recipe_id: str):
    if recipe_id not in _RECIPE_IDS:
        return jsonify({"error": "Recipe not found"}), 404

    _engagement_for(recipe_id).view_count += 1
    conflict = _save_engagement()
    if conflict:
        return conflict

    return jsonify({"ok": True})


@recipes_bp.route("/recipes/<recipe_id>/click", methods=["POST"])
@login_required
def track_click(recipe_id: str):
    if recipe_id not in _RECIPE_IDS:
        return jsonify({"error": "Recipe not found"}), 404

    engagement = _engagement_for(recipe_id)
    engagement.click_count = (engagement.click_count or 0) + 1
    conflict = _save_engagement()
    if conflict:
        return conflict

    return jsonify({"ok": True})


@recipes_bp.route("/recipes/<recipe_id>/feedback", methods=["POST"])
@login_required
def feedback(recipe_id: str):
    if recipe_id not in _RECIPE_IDS:
        return jsonify({"error": "Recipe not found"}), 404

    data = request.get_json(silent=True) or {}
    fb = data.get("feedback")
    skip_reason = data.get("skip_reason")

    if fb not in FEEDBACK_VALUES:
        return jsonify({"error": "Invalid feedback value"}), 422
    if skip_reason is not None and skip_reason not in SKIP_REASONS:
        return jsonify({"error": "Invalid skip_reason value"}), 422

    engagement = _engagement_for(recipe_id)
    engagement.feedback = fb
    engagement.skip_reason = skip_reason if fb == NOT_FOR_ME else None
    conflict = _save_engagement()
    if conflict:
        return conflict

    logger.info(
        "recipe_feedback",
        user_id=current_user.id,
        recipe_id=recipe_id,
        feedback=fb,
        skip_reason=skip_reason,
    )

    return jsonify({"ok": True})


@recipes_bp.route("/recipes/pantry-items", methods=["GET"])
@login_required
def get_pantry_items():
    pantry_items = _get_pantry_items(current_user)
    items = _ingredient_names(pantry_items)
    return jsonify({"items": items})
