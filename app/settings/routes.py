import json
from datetime import datetime, timezone

from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required, logout_user

from app.domain.dates import TIME_ZONES
from app.domain.locations import DEFAULT_LOCATIONS, user_locations
from app.extensions import db
from app.models import (
    ITEM_TEXT_LIMITS,
    Item,
    ItemPhoto,
    RecipeEngagement,
    RefreshToken,
    User,
)
from app.recipes.catalogue import ALL_CUISINES, CUISINE_COUNTS
from app.settings import settings_bp
from app.storage import delete_photo_file


@settings_bp.route("/settings", methods=["GET"])
@login_required
def settings():
    cooking_days = (
        json.loads(current_user.cooking_days) if current_user.cooking_days else None
    )
    cuisine_prefs = (
        json.loads(current_user.cuisine_prefs) if current_user.cuisine_prefs else []
    )
    return render_template(
        "settings.html",
        cooking_days=cooking_days,
        notifications_enabled=current_user.notifications_enabled,
        all_cuisines=ALL_CUISINES,
        cuisine_counts=CUISINE_COUNTS,
        cuisine_prefs=cuisine_prefs,
        expired_items_days=current_user.expired_items_days,
        user_locations=user_locations(current_user),
        default_locations=DEFAULT_LOCATIONS,
    )


@settings_bp.route("/settings/cuisine-prefs", methods=["POST"])
@login_required
def save_cuisine_prefs():
    data = request.get_json(silent=True) or {}
    raw = data.get("cuisine_prefs", [])
    if not isinstance(raw, list):
        return jsonify({"error": "invalid cuisine_prefs"}), 400
    valid = set(ALL_CUISINES)
    current_user.cuisine_prefs = json.dumps([c for c in raw if c in valid])
    db.session.commit()
    return jsonify({"ok": True})


@settings_bp.route("/settings/cooking-days", methods=["POST"])
@login_required
def save_cooking_days():
    data = request.get_json(silent=True) or {}
    days = data.get("cooking_days", [])
    if not isinstance(days, list) or not all(
        isinstance(d, int) and 0 <= d <= 6 for d in days
    ):
        return jsonify({"error": "invalid cooking_days"}), 400
    current_user.cooking_days = json.dumps(days)
    db.session.commit()
    return jsonify({"ok": True})


@settings_bp.route("/settings/expired-items", methods=["POST"])
@login_required
def save_expired_items():
    data = request.get_json(silent=True) or {}
    days = data.get("days")
    if days is None or not isinstance(days, int):
        return jsonify({"error": "invalid days value"}), 400
    if days < 0 or days > 90:
        return jsonify({"error": "days must be between 0 and 90"}), 400
    current_user.expired_items_days = days
    db.session.commit()
    return jsonify({"ok": True})


@settings_bp.route("/settings/time-zone", methods=["POST"])
@login_required
def save_time_zone():
    time_zone = (request.get_json(silent=True) or {}).get("time_zone")
    if time_zone not in TIME_ZONES:
        return jsonify({"error": "unknown time zone"}), 400
    current_user.time_zone = time_zone
    db.session.commit()
    return jsonify({"ok": True})


@settings_bp.route("/settings/locations", methods=["POST"])
@login_required
def save_locations():
    data = request.get_json(silent=True) or {}
    locs = data.get("locations", [])
    if not isinstance(locs, list):
        return jsonify({"error": "invalid"}), 400
    cleaned = [
        str(loc).strip()[: ITEM_TEXT_LIMITS["location"]]
        for loc in locs
        if str(loc).strip()
    ][:20]
    if not cleaned:
        current_user.custom_locations = None
    else:
        current_user.custom_locations = json.dumps(cleaned)
    db.session.commit()
    return jsonify({"ok": True})


@settings_bp.route("/settings/delete-account", methods=["GET"])
@login_required
def delete_account_confirm():
    now = datetime.now(timezone.utc)
    joined = current_user.created_at
    if joined.tzinfo is None:
        joined = joined.replace(tzinfo=timezone.utc)
    days_since_joined = (now - joined).days

    items_tracked = Item.query.filter_by(user_id=current_user.id).count()
    items_used = Item.query.filter_by(
        user_id=current_user.id, removal_reason="used"
    ).count()
    recipes_explored = RecipeEngagement.query.filter_by(user_id=current_user.id).count()
    photo_count = (
        ItemPhoto.query.join(Item).filter(Item.user_id == current_user.id).count()
    )

    return render_template(
        "settings_delete.html",
        days_since_joined=days_since_joined,
        items_tracked=items_tracked,
        items_used=items_used,
        recipes_explored=recipes_explored,
        photo_count=photo_count,
    )


@settings_bp.route("/settings/delete-account", methods=["POST"])
@login_required
def delete_account():
    if request.form.get("confirm") != "DELETE MY ACCOUNT":
        flash("Confirmation text didn't match. Account not deleted.", "error")
        return redirect(url_for("settings.delete_account_confirm"))

    user_id = current_user.id
    user_item_ids = db.select(Item.id).where(Item.user_id == user_id)
    photo_paths = [
        path
        for (path,) in db.session.query(ItemPhoto.photo_path).filter(
            ItemPhoto.item_id.in_(user_item_ids)
        )
    ]

    # bulk deletes skip the orm cascade, so photo rows go before their items
    ItemPhoto.query.filter(ItemPhoto.item_id.in_(user_item_ids)).delete(
        synchronize_session=False
    )
    RecipeEngagement.query.filter_by(user_id=user_id).delete()
    RefreshToken.query.filter_by(user_id=user_id).delete()
    Item.query.filter_by(user_id=user_id).delete()
    user = db.session.get(User, user_id)
    logout_user()
    db.session.delete(user)
    db.session.commit()

    # files go only once the rows are gone, so a failed delete leaves the account whole
    for path in photo_paths:
        delete_photo_file(path)

    flash(
        "Your account and all your data have been permanently deleted. "
        "Thanks for the time you spent here — take care.",
        "info",
    )
    return redirect(url_for("main.landing"))
