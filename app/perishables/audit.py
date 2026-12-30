"""The pantry check: confirm which items are still there."""

from collections import defaultdict
from datetime import datetime, timezone
from flask import (
    abort,
    render_template,
    redirect,
    url_for,
    request,
    session as flask_session,
)
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Item
from app.domain.locations import user_locations
from app.logging_config import get_logger
from app.perishables import perishables_bp

logger = get_logger(__name__)


_GL_ORDER = {"red": 0, "amber": 1, None: 2}


def _build_audit_zones(raw_items):
    zones: dict = defaultdict(list)
    for item in raw_items:
        zones[item.location or "__unsorted__"].append(item)
    for key in zones:
        zones[key].sort(key=lambda i: (_GL_ORDER[i.ghost_level], -i.staleness_days))
    return dict(
        sorted(
            zones.items(),
            key=lambda kv: (-sum(1 for i in kv[1] if i.ghost_level), -len(kv[1])),
        )
    )


@perishables_bp.route("/audit")
@login_required
def audit():
    zone = request.args.get("zone", "").strip()
    done = request.args.get("done", "")

    if zone and done:
        stats = flask_session.pop(
            "audit_stats",
            {"checkin": 0, "used": 0, "relocate": 0, "discard": 0, "skipped": 0},
        )
        return render_template(
            "perishables/audit.html",
            view="summary",
            zone=zone,
            stats=stats,
        )

    if request.args.get("mode") == "batch":
        raw_items = (
            Item.query.filter_by(user_id=current_user.id)
            .filter(Item.removed_at.is_(None))
            .all()
        )
        sorted_zones = _build_audit_zones(raw_items)
        return render_template(
            "perishables/audit.html",
            view="batch",
            zones=sorted_zones,
            total_count=len(raw_items),
        )

    if zone:
        raw_items = (
            Item.query.filter_by(user_id=current_user.id)
            .filter(Item.removed_at.is_(None))
            .all()
        )
        if flask_session.get("audit_zone") != zone:
            zone_items = [
                i for i in raw_items if (i.location or "__unsorted__") == zone
            ]
            zone_items.sort(key=lambda i: (_GL_ORDER[i.ghost_level], -i.staleness_days))
            flask_session["audit_zone"] = zone
            flask_session["audit_queue"] = [i.id for i in zone_items]
            flask_session["audit_idx"] = 0
            flask_session["audit_stats"] = {
                "checkin": 0,
                "used": 0,
                "relocate": 0,
                "discard": 0,
                "skipped": 0,
            }

        queue = flask_session.get("audit_queue", [])
        idx = flask_session.get("audit_idx", 0)

        item = None
        while idx < len(queue):
            candidate = Item.query.filter_by(
                id=queue[idx], user_id=current_user.id
            ).first()
            if candidate and candidate.removed_at is None:
                item = candidate
                break
            idx += 1
        flask_session["audit_idx"] = idx

        if item is None:
            return redirect(url_for("perishables.audit", zone=zone, done=1))

        progress = {"idx": idx, "total": len(queue)}
        return render_template(
            "perishables/audit.html",
            view="session",
            zone=zone,
            item=item,
            progress=progress,
            user_locations=user_locations(current_user),
        )

    raw_items = (
        Item.query.filter_by(user_id=current_user.id)
        .filter(Item.removed_at.is_(None))
        .all()
    )
    sorted_zones = _build_audit_zones(raw_items)
    ghost_count = sum(1 for i in raw_items if i.ghost_level)
    return render_template(
        "perishables/audit.html",
        view="intro",
        zones=sorted_zones,
        ghost_count=ghost_count,
        total_count=len(raw_items),
    )


@perishables_bp.route("/audit/commit", methods=["POST"])
@login_required
def audit_commit():
    action = request.form.get("action", "").strip()
    item_id_str = request.form.get("item_id", "").strip()
    zone = request.form.get("zone", "").strip()
    new_location = request.form.get("new_location", "").strip().lower()

    if action not in {"checkin", "used", "discard", "relocate", "skip"}:
        abort(400)

    if action != "skip" and item_id_str.isdigit():
        item = Item.query.filter_by(
            id=int(item_id_str), user_id=current_user.id
        ).first_or_404()
        if item.removed_at is not None:
            action = "skip"  # removed elsewhere, for example in another tab
    if action != "skip" and item_id_str.isdigit():
        now = datetime.now(timezone.utc)
        if action == "checkin":
            item.last_checked_at = now
        elif action == "used":
            item.remove("used", at=now)
        elif action == "discard":
            item.remove("discarded", at=now)
        elif action == "relocate":
            if len(new_location) > 32:
                abort(400)
            item.location = new_location or None
        db.session.commit()

    stats = flask_session.get(
        "audit_stats",
        {"checkin": 0, "used": 0, "relocate": 0, "discard": 0, "skipped": 0},
    )
    key = "skipped" if action == "skip" else action
    stats[key] = stats.get(key, 0) + 1
    flask_session["audit_stats"] = stats

    idx = flask_session.get("audit_idx", 0) + 1
    flask_session["audit_idx"] = idx
    queue = flask_session.get("audit_queue", [])

    if idx >= len(queue):
        return redirect(url_for("perishables.audit", zone=zone, done=1))
    return redirect(url_for("perishables.audit", zone=zone))


@perishables_bp.route("/audit/batch-commit", methods=["POST"])
@login_required
def audit_batch_commit():
    now = datetime.now(timezone.utc)
    stats = {"checkin": 0, "used": 0, "discard": 0}
    for key, value in request.form.items():
        if not key.startswith("action_"):
            continue
        item_id_str = key[len("action_") :]
        if not item_id_str.isdigit():
            continue
        action = value.strip()
        if action not in {"checkin", "used", "discard"}:
            continue
        item = Item.query.filter_by(
            id=int(item_id_str), user_id=current_user.id
        ).first()
        if item is None or item.removed_at is not None:
            continue
        if action == "checkin":
            item.last_checked_at = now
            stats["checkin"] += 1
        elif action == "used":
            item.remove("used", at=now)
            stats["used"] += 1
        elif action == "discard":
            item.remove("discarded", at=now)
            stats["discard"] += 1
    db.session.commit()
    return render_template("perishables/audit.html", view="batch_summary", stats=stats)
