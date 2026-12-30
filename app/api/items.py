from datetime import date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from marshmallow import Schema, fields, validate, validates, ValidationError

from app.domain.items import ITEM_TYPE_VALUES, REMOVAL_REASONS
from app.domain.expiry import latest_allowed_expiry
from app.extensions import db, limiter
from app.models import ITEM_TEXT_LIMITS, Item, User
from app.recognition.service import recognize_item
from app.logging_config import get_logger

api_items_bp = Blueprint("api_items", __name__)
logger = get_logger(__name__)


def _check_expiry(value: date) -> None:
    """Past dates are allowed so an inventory can include items already expired."""
    if value > latest_allowed_expiry(date.today()):
        raise ValidationError("Expiry date cannot be more than 5 years in the future.")


class ItemCreateSchema(Schema):
    name = fields.Str(
        required=True, validate=validate.Length(min=1, max=ITEM_TEXT_LIMITS["name"])
    )
    expiry_date = fields.Date(required=True)
    item_type = fields.Str(load_default="unknown")

    @validates("item_type")
    def validate_item_type(self, value):
        if value not in ITEM_TYPE_VALUES:
            raise ValidationError(
                f"item_type must be one of: {', '.join(sorted(ITEM_TYPE_VALUES))}"
            )

    @validates("expiry_date")
    def validate_expiry_date(self, value):
        _check_expiry(value)


class ItemUpdateSchema(Schema):
    name = fields.Str(validate=validate.Length(min=1, max=ITEM_TEXT_LIMITS["name"]))
    expiry_date = fields.Date()
    item_type = fields.Str()

    @validates("expiry_date")
    def validate_expiry_date(self, value):
        _check_expiry(value)

    @validates("item_type")
    def validate_item_type(self, value):
        if value not in ITEM_TYPE_VALUES:
            raise ValidationError(
                f"item_type must be one of: {', '.join(sorted(ITEM_TYPE_VALUES))}"
            )


item_create_schema = ItemCreateSchema()
item_update_schema = ItemUpdateSchema()


def _item_to_dict(item: Item) -> dict:
    display = item.display_photo
    return {
        "id": item.id,
        "name": item.name,
        "item_type": item.item_type,
        "expiry_date": item.expiry_date.isoformat(),
        "has_photo": item.has_photo,
        "photo_url": display.photo_url if display else None,
        "photos": [{"url": p.photo_url, "type": p.photo_type} for p in item.photos],
        "confidence_score": item.confidence_score,
        "date_added": item.date_added.isoformat(),
    }


def _get_current_user() -> User:
    return db.session.get(User, int(get_jwt_identity()))


@api_items_bp.route("/items", methods=["GET"])
@jwt_required()
def list_items():
    user = _get_current_user()
    items = (
        Item.query.filter_by(user_id=user.id)
        .filter(Item.removed_at.is_(None))
        .order_by(Item.expiry_date.asc())
        .all()
    )
    return jsonify({"items": [_item_to_dict(i) for i in items]}), 200


@api_items_bp.route("/items", methods=["POST"])
@jwt_required()
def create_item():
    user = _get_current_user()

    try:
        data = item_create_schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return jsonify({"errors": err.messages}), 422

    item = Item(
        user_id=user.id,
        item_type=data["item_type"],
        expiry_date=data["expiry_date"],
    )
    item.set_name(data["name"])
    db.session.add(item)
    db.session.commit()

    logger.info(
        "api_item_created", user_id=user.id, item_id=item.id, item_name=item.name
    )
    return jsonify(_item_to_dict(item)), 201


@api_items_bp.route("/items/<int:item_id>", methods=["GET"])
@jwt_required()
def get_item(item_id):
    user = _get_current_user()
    item = (
        Item.query.filter_by(id=item_id, user_id=user.id)
        .filter(Item.removed_at.is_(None))
        .first()
    )
    if not item:
        return jsonify({"error": "Not found."}), 404
    return jsonify(_item_to_dict(item)), 200


@api_items_bp.route("/items/<int:item_id>", methods=["PATCH"])
@jwt_required()
def update_item(item_id):
    user = _get_current_user()
    item = (
        Item.query.filter_by(id=item_id, user_id=user.id)
        .filter(Item.removed_at.is_(None))
        .first()
    )
    if not item:
        return jsonify({"error": "Not found."}), 404

    try:
        data = item_update_schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return jsonify({"errors": err.messages}), 422

    if "name" in data:
        item.set_name(data["name"])
    if "expiry_date" in data:
        item.expiry_date = data["expiry_date"]
    if "item_type" in data:
        item.item_type = data["item_type"]

    db.session.commit()
    logger.info("api_item_updated", user_id=user.id, item_id=item.id)
    return jsonify(_item_to_dict(item)), 200


@api_items_bp.route("/items/<int:item_id>", methods=["DELETE"])
@jwt_required()
def delete_item(item_id):
    user = _get_current_user()
    item = (
        Item.query.filter_by(id=item_id, user_id=user.id)
        .filter(Item.removed_at.is_(None))
        .first()
    )
    if not item:
        return jsonify({"error": "Not found."}), 404

    body = request.get_json(silent=True, force=True) if request.data else None
    reason = body.get("reason", "used") if isinstance(body, dict) else "used"
    if reason not in REMOVAL_REASONS:
        return (
            jsonify(
                {
                    "errors": {
                        "reason": [
                            f"must be one of: {', '.join(sorted(REMOVAL_REASONS))}"
                        ]
                    }
                }
            ),
            422,
        )
    item.remove(reason)
    db.session.commit()

    logger.info(
        "api_item_deleted", user_id=user.id, item_id=item.id, reason=item.removal_reason
    )
    return jsonify({"message": "Item removed."}), 200


@api_items_bp.route("/items/recognize", methods=["POST"])
@jwt_required()
@limiter.limit("20 per hour", key_func=lambda: str(get_jwt_identity()))
def recognize():
    if "photo" not in request.files:
        return jsonify({"error": "No photo provided."}), 422

    photo = request.files["photo"]
    image_bytes = photo.read()
    if not image_bytes:
        return jsonify({"error": "Photo is empty."}), 422

    result = recognize_item(image_bytes)
    logger.info(
        "api_recognize",
        user_id=get_jwt_identity(),
        confidence=result.confidence,
        cache_hit=result.cache_hit,
        item_name=result.name,
    )
    return (
        jsonify(
            {
                "name": result.name,
                "item_type": result.item_type,
                "confidence": result.confidence,
                "shelf_life_days": result.shelf_life_days,
                "printed_expiry_date": (
                    result.printed_expiry_date.isoformat()
                    if result.printed_expiry_date
                    else None
                ),
                "cache_hit": result.cache_hit,
            }
        ),
        200,
    )
