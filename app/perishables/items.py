"""The pantry dashboard and changes to items already in it."""

import json
from collections import defaultdict, OrderedDict
from datetime import datetime, timezone, date
from urllib.parse import urlparse
from flask import (
    abort,
    render_template,
    redirect,
    url_for,
    flash,
    request,
    jsonify,
)
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Item
from app.domain.items import ITEM_TYPE_VALUES
from pantry_core.items import PANTRY_ITEMS
from app.domain.locations import user_locations
from app.logging_config import get_logger
from app.perishables import perishables_bp

logger = get_logger(__name__)


def _safe_next(url):
    parsed = urlparse(url)
    return url if (url and not parsed.netloc and url.startswith("/")) else None


@perishables_bp.route("/")
@perishables_bp.route("/dashboard")
@login_required
def dashboard():
    raw_items = (
        Item.query.filter_by(user_id=current_user.id)
        .filter(Item.removed_at.is_(None))
        .order_by(Item.expiry_date.asc())
        .all()
    )
    today = date.today()

    # Group by most-specific available key: barcode > standard_name > name.
    # defaultdict preserves insertion order (Python 3.7+) and raw_items is
    # already sorted by expiry_date, so items[0] in each group is always the
    # soonest-expiring — no re-sort needed.
    groups: dict = defaultdict(list)
    for item in raw_items:
        key = item.barcode or item.standard_name or item.name
        groups[key].append(item)

    user_locs = user_locations(current_user)
    location_lookup = {loc.lower(): loc for loc in user_locs}

    by_location: dict = OrderedDict()
    for loc_label in user_locs:
        by_location[loc_label] = []
    by_location["Other"] = []

    expired_groups = []

    for key, items in groups.items():
        loc_buckets: dict = {}
        for item in items:
            loc_key = (item.location or "").lower()
            label = location_lookup.get(loc_key, "Other")
            loc_buckets.setdefault(label, []).append(item)

        for loc_label, loc_items in loc_buckets.items():
            entry = {
                "key": key,
                "items": loc_items,
                "representative": loc_items[0],
                "count": len(loc_items),
            }
            by_location[loc_label].append(entry)
            if loc_items[0].expiry_date < today:
                expired_groups.append(entry)

    if not by_location["Other"]:
        del by_location["Other"]

    # Remove empty location buckets so we don't render empty columns
    by_location = OrderedDict((loc, gs) for loc, gs in by_location.items() if gs)

    total_count = sum(len(gs) for gs in by_location.values())
    all_expired = bool(total_count) and all(
        g["representative"].expiry_date < today
        for gs in by_location.values()
        for g in gs
    )
    ghost_count = sum(1 for item in raw_items if item.ghost_level)
    return render_template(
        "perishables/dashboard.html",
        by_location=by_location,
        today=today,
        all_expired=all_expired,
        ghost_count=ghost_count,
        expired_groups=expired_groups,
        total_count=total_count,
    )


@perishables_bp.route("/items/group/<path:group_key>")
@login_required
def group_detail(group_key):
    today = date.today()
    items = (
        Item.query.filter(
            Item.user_id == current_user.id,
            Item.removed_at.is_(None),
            db.or_(
                Item.barcode == group_key,
                Item.standard_name == group_key,
                Item.name == group_key,
            ),
        )
        .order_by(Item.expiry_date.asc())
        .all()
    )
    if not items:
        abort(404)
    return render_template(
        "perishables/group_detail.html",
        items=items,
        group_key=group_key,
        today=today,
        tags=_parse_tags(items[0].labels_tags),
    )


def _parse_tags(labels_tags_json: str | None) -> list[str]:
    """Parse labels_tags JSON into display-ready strings, stripping language prefixes."""
    if not labels_tags_json:
        return []
    try:
        raw = json.loads(labels_tags_json)
    except (json.JSONDecodeError, TypeError):
        return []
    result = []
    for tag in raw:
        if ":" in tag:
            tag = tag.split(":", 1)[1]
        tag = tag.replace("-", " ").capitalize()
        if tag:
            result.append(tag)
    return result


@perishables_bp.route("/items/<int:item_id>")
@login_required
def item_detail(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    today = date.today()
    return render_template(
        "perishables/item_detail.html",
        item=item,
        today=today,
        is_editing=False,
        pantry_items_list=PANTRY_ITEMS,
        tags=_parse_tags(item.labels_tags),
    )


@perishables_bp.route("/items/<int:item_id>/fragment")
@login_required
def item_fragment(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    today = date.today()
    return render_template(
        "perishables/item_fragment.html",
        item=item,
        today=today,
    )


@perishables_bp.route("/items/<int:item_id>/edit", methods=["GET"])
@login_required
def edit_item(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    today = date.today()
    return render_template(
        "perishables/item_detail.html",
        item=item,
        today=today,
        is_editing=True,
        pantry_items_list=PANTRY_ITEMS,
        next_url=request.args.get("next"),
        tags=_parse_tags(item.labels_tags),
    )


@perishables_bp.route("/items/<int:item_id>/location", methods=["POST"])
@login_required
def update_location(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    new_location = request.form.get("location", "").strip().lower()
    wants_json = request.headers.get("Accept") == "application/json"
    if len(new_location) > 32:
        if wants_json:
            return jsonify({"ok": False, "error": "Location name is too long."}), 400
        flash("Location name is too long.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    item.location = new_location or None
    db.session.commit()
    if wants_json:
        return jsonify({"ok": True})
    return redirect(url_for("perishables.item_detail", item_id=item_id))


@perishables_bp.route("/items/move-group", methods=["POST"])
@login_required
def move_group():
    data = request.get_json(silent=True) or {}
    item_ids = data.get("item_ids", [])
    location = (data.get("location") or "").strip().lower()
    if not isinstance(item_ids, list) or not item_ids:
        return jsonify({"ok": False, "error": "No items specified."}), 400
    if len(location) > 32:
        return jsonify({"ok": False, "error": "Location name is too long."}), 400
    items = Item.query.filter(
        Item.id.in_(item_ids),
        Item.user_id == current_user.id,
        Item.removed_at.is_(None),
    ).all()
    if not items:
        return jsonify({"ok": False, "error": "No matching items found."}), 404
    for item in items:
        item.location = location or None
    db.session.commit()
    return jsonify({"ok": True, "moved": len(items)})


_VALID_QUANTITY_STATES = {"full", "three_quarters", "half", "nearly_gone"}


@perishables_bp.route("/items/<int:item_id>/quantity", methods=["POST"])
@login_required
def update_quantity_state(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    new_state = request.form.get("quantity_state", "").strip()
    if new_state not in _VALID_QUANTITY_STATES:
        flash("Invalid quantity state.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    item.quantity_state = new_state
    db.session.commit()
    return redirect(
        _safe_next(request.form.get("next"))
        or url_for("perishables.item_detail", item_id=item_id)
    )


@perishables_bp.route("/items/<int:item_id>/edit", methods=["POST"])
@login_required
def update_item(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    new_name = request.form.get("name", "").strip()
    new_expiry = request.form.get("expiry_date", "").strip()
    new_item_type = request.form.get("item_type", "").strip()
    new_location = request.form.get("location", "").strip().lower()
    new_standard_name = request.form.get("standard_name", "").strip()
    new_barcode = request.form.get("barcode", "").strip()
    new_brands = request.form.get("brands", "").strip()
    new_quantity = request.form.get("quantity", "").strip()
    new_nutriscore = request.form.get("off_nutriscore_grade", "").strip().upper()
    new_nova = request.form.get("off_nova_group", "").strip()
    if not new_name or len(new_name) > 256:
        flash("Item name is required and must be under 256 characters.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    if new_standard_name and len(new_standard_name) > 256:
        flash("Ingredient name is too long.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    if new_barcode and len(new_barcode) > 64:
        flash("Barcode is too long.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    if new_brands and len(new_brands) > 128:
        flash("Brand name is too long.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    if new_quantity and len(new_quantity) > 64:
        flash("Size is too long.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    if new_nutriscore and new_nutriscore not in ("A", "B", "C", "D", "E"):
        flash("Invalid Nutri-Score grade.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    if new_nova and new_nova not in ("1", "2", "3", "4"):
        flash("Invalid NOVA group.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    try:
        parsed_expiry = date.fromisoformat(new_expiry)
    except ValueError:
        flash("Invalid expiry date.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    if new_item_type not in ITEM_TYPE_VALUES:
        flash("Invalid item type.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    if len(new_location) > 32:
        flash("Location name is too long.", "error")
        return redirect(url_for("perishables.item_detail", item_id=item_id))
    item.set_name(new_name, new_standard_name)
    item.expiry_date = parsed_expiry
    item.item_type = new_item_type
    item.location = new_location or None
    item.barcode = new_barcode or None
    item.brands = new_brands or None
    item.quantity = new_quantity or None
    item.off_nutriscore_grade = new_nutriscore or None
    item.off_nova_group = int(new_nova) if new_nova else None
    db.session.commit()
    return redirect(
        _safe_next(request.form.get("next"))
        or url_for("perishables.item_detail", item_id=item_id)
    )


@perishables_bp.route("/items/<int:item_id>/use", methods=["POST"])
@login_required
def mark_used(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    item_name = item.name
    item_expiry = item.expiry_date.strftime("%-d %b")
    item.remove("used")
    db.session.commit()
    logger.info(
        "item_marked_used",
        user_id=current_user.id,
        item_id=item.id,
        item_name=item_name,
    )
    return redirect(
        url_for(
            "perishables.dashboard",
            undo=item.id,
            undo_name=item_name,
            undo_expiry=item_expiry,
        )
    )


@perishables_bp.route("/items/<int:item_id>/undo", methods=["POST"])
@login_required
def undo_use(item_id):
    item = Item.owned_or_404(item_id, current_user.id, removed=True)
    item.restore()
    db.session.commit()
    logger.info(
        "item_use_undone",
        user_id=current_user.id,
        item_id=item.id,
        item_name=item.name,
    )
    flash(f'"{item.name}" restored to your pantry.', "success")
    return redirect(url_for("perishables.dashboard"))


@perishables_bp.route("/items/<int:item_id>/remove", methods=["POST"])
@login_required
def remove_item(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    reason = request.form.get("reason", "unwanted")
    if reason not in ("discarded", "unwanted", "mistake"):
        reason = "unwanted"
    item_name = item.name
    today = date.today()
    days_overdue = (today - item.expiry_date).days if item.expiry_date < today else None
    item.remove(reason)
    db.session.commit()
    logger.info(
        "item_removed",
        user_id=current_user.id,
        item_id=item.id,
        item_name=item_name,
        item_type=item.item_type,
        expiry_date=item.expiry_date.isoformat(),
        days_overdue=days_overdue,
        reason=reason,
    )
    return redirect(url_for("perishables.dashboard", undo=item.id, undo_name=item_name))


@perishables_bp.route("/items/remove-expired", methods=["POST"])
@login_required
def remove_expired():
    today = date.today()
    expired = (
        Item.query.filter_by(user_id=current_user.id)
        .filter(Item.removed_at.is_(None))
        .filter(Item.expiry_date < today)
        .all()
    )
    count = len(expired)
    now = datetime.now(timezone.utc)
    for item in expired:
        item.remove("discarded", at=now)
    db.session.commit()
    logger.info("bulk_remove_expired", user_id=current_user.id, count=count)
    flash(f"Removed {count} expired item{'s' if count != 1 else ''}.", "success")
    return redirect(url_for("perishables.dashboard"))


_VALID_FREQUENCIES = {"high", "medium", "low"}
_VALID_BULK_ACTIONS = {"used", "discard", "checkin", "relocate"}


@perishables_bp.route("/items/<int:item_id>/type", methods=["POST"])
@login_required
def update_type(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    new_type = request.form.get("item_type", "").strip()
    if new_type not in ITEM_TYPE_VALUES:
        return jsonify({"ok": False, "error": "Invalid type."}), 400
    item.item_type = new_type
    db.session.commit()
    return jsonify({"ok": True})


@perishables_bp.route("/items/<int:item_id>/frequency", methods=["POST"])
@login_required
def update_frequency(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    freq = request.form.get("usage_frequency", "").strip()
    item.usage_frequency = freq if freq in _VALID_FREQUENCIES else None
    db.session.commit()
    return jsonify({"ok": True})


@perishables_bp.route("/items/bulk-action", methods=["POST"])
@login_required
def bulk_action():
    raw_ids = request.form.getlist("item_ids")
    item_ids = [int(i) for i in raw_ids if i.strip().isdigit()]
    action = request.form.get("action", "").strip()

    if action not in _VALID_BULK_ACTIONS or not item_ids:
        return jsonify({"ok": False, "error": "Nothing to do."}), 400

    items = Item.query.filter(
        Item.id.in_(item_ids),
        Item.user_id == current_user.id,
        Item.removed_at.is_(None),
    ).all()
    now = datetime.now(timezone.utc)
    count = len(items)

    if action == "used":
        for item in items:
            item.remove("used", at=now)
    elif action == "discard":
        for item in items:
            item.remove("discarded", at=now)
    elif action == "checkin":
        for item in items:
            item.last_checked_at = now
    elif action == "relocate":
        new_location = request.form.get("new_location", "").strip().lower()
        if len(new_location) > 32:
            return jsonify({"ok": False, "error": "Location too long."}), 400
        for item in items:
            item.location = new_location or None

    db.session.commit()
    logger.info("bulk_action", user_id=current_user.id, action=action, count=count)
    return jsonify({"ok": True, "count": count, "action": action})
