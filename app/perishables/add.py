"""Adding an item: photo recognition, barcode lookup, or the manual form."""

import json
from datetime import date, timedelta
from flask import (
    render_template,
    redirect,
    url_for,
    flash,
    request,
    jsonify,
)
from flask_login import login_required, current_user

from app.extensions import db, limiter
from app.integrations import open_food_facts as off
from app.models import Item
from app.photos.files import attach_photos, owned_photos, save_compressed, save_uploads
from app.domain.items import ITEM_TYPE_VALUES
from app.perishables.forms import (
    AddItemForm,
    INGREDIENT_TYPE_MAP,
)
from app.pantry_data import PANTRY_ITEMS
from app.domain.locations import user_locations
from app.recognition.service import recognize_items_multi
from app.domain.expiry import SHELF_LIFE_DAYS
from app.logging_config import get_logger
from app.perishables import perishables_bp
from app.ingredient_normalization import normalize_ingredient

logger = get_logger(__name__)


@perishables_bp.route("/items/barcode_lookup", methods=["POST"])
@login_required
def barcode_lookup():
    data = request.get_json(silent=True) or {}
    barcode = str(data.get("barcode", "")).strip()

    if not barcode.isdigit() or not (8 <= len(barcode) <= 14):
        return jsonify({"error": "Invalid barcode"}), 400

    product = off.lookup_product(barcode)
    if not product:
        return jsonify({"found": False})

    name = (product.get("product_name") or product.get("product_name_en") or "").strip()
    if not name:
        return jsonify({"found": False})

    categories = product.get("categories_tags") or []
    item_type = off.item_type_for(categories)
    shelf_life_days = SHELF_LIFE_DAYS.get(item_type, 90)

    image_path = None
    image_url = (
        product.get("image_front_url")
        or product.get("image_url")
        or product.get("image_front_small_url")
    )
    if image_url and off.is_image_url(image_url):
        try:
            image_bytes, _ = off.fetch_image(image_url)
            image_path = save_compressed(image_bytes, f"{barcode}.jpg")
        except Exception:
            image_path = image_url

    brands = (product.get("brands") or "").strip() or None
    quantity = (product.get("quantity") or "").strip() or None
    ingredients_text = (product.get("ingredients_text") or "").strip() or None
    labels_tags = json.dumps(product.get("labels_tags") or [])
    categories_tags = json.dumps(product.get("categories_tags") or [])
    allergens_tags = json.dumps(product.get("allergens_tags") or [])
    packaging_tags = json.dumps(product.get("packaging_tags") or [])
    data_quality_tags = json.dumps(product.get("data_quality_tags") or [])
    nutriscore_grade = (
        product.get("nutriscore_grade") or product.get("nutrition_grades") or ""
    ).upper()[:1] or None
    nutriscore_score_raw = product.get("nutriscore_score")
    nutriscore_score = (
        int(nutriscore_score_raw) if nutriscore_score_raw is not None else None
    )
    nova_group_raw = product.get("nova_group")
    nova_group = (
        int(nova_group_raw)
        if nova_group_raw is not None and str(nova_group_raw).isdigit()
        else None
    )
    ecoscore_grade = (product.get("ecoscore_grade") or "").lower()[:1] or None
    ecoscore_score_raw = product.get("ecoscore_score")
    ecoscore_score = int(ecoscore_score_raw) if ecoscore_score_raw is not None else None

    logger.info(
        "barcode_lookup",
        user_id=current_user.id,
        barcode=barcode,
        name=name,
        item_type=item_type,
        image_cached=image_path is not None,
    )
    return jsonify(
        {
            "found": True,
            "name": name,
            "item_type": item_type,
            "shelf_life_days": shelf_life_days,
            "image_path": image_path,
            "brands": brands,
            "quantity": quantity,
            "ingredients_text": ingredients_text,
            "labels_tags": labels_tags,
            "off_categories_tags": categories_tags,
            "off_allergens_tags": allergens_tags,
            "off_packaging_tags": packaging_tags,
            "off_data_quality_tags": data_quality_tags,
            "off_nutriscore_grade": nutriscore_grade,
            "off_nutriscore_score": nutriscore_score,
            "off_nova_group": nova_group,
            "off_ecoscore_grade": ecoscore_grade,
            "off_ecoscore_score": ecoscore_score,
        }
    )


@perishables_bp.route("/items/add", methods=["GET", "POST"])
@login_required
@limiter.limit("30 per hour", key_func=lambda: str(current_user.id), methods=["POST"])
def add_item():
    # ── GET: photo capture page (or skip directly to manual form) ─────────────
    if request.method == "GET":
        user_locs = user_locations(current_user)
        if request.args.get("skip"):
            return render_template(
                "perishables/add_item.html",
                step="manual",
                form=AddItemForm(),
                user_locations=user_locs,
                pantry_items=PANTRY_ITEMS,
                ingredient_type_map=INGREDIENT_TYPE_MAP,
            )
        return render_template(
            "perishables/add_item.html",
            step="photo",
            user_locations=user_locs,
            pantry_items=PANTRY_ITEMS,
            ingredient_type_map=INGREDIENT_TYPE_MAP,
        )

    step = request.form.get("step", "photo")
    logger.info(
        "add_item_post", step=step, num_files=len(request.files.getlist("photos"))
    )

    # ── POST step=photo: run recognition on all photos → show confirmation ────
    if step == "photo":
        photo_files = request.files.getlist("photos")
        photo_types = request.form.getlist("photo_types")

        logger.info("add_item_photo_start", num_files=len(photo_files))

        saved_photos = save_uploads(photo_files, photo_types)

        logger.info("add_item_photo_saved_count", count=len(saved_photos))

        if not saved_photos:
            logger.warning("add_item_photo_no_valid_photos")
            return render_template(
                "perishables/add_item.html",
                step="manual",
                form=AddItemForm(),
                user_locations=user_locations(current_user),
                pantry_items=PANTRY_ITEMS,
                ingredient_type_map=INGREDIENT_TYPE_MAP,
            )

        logger.info("add_item_recognition_start", num_photos=len(saved_photos))
        recognition = recognize_items_multi(
            [(p["bytes"], p["type"]) for p in saved_photos]
        )
        logger.info(
            "add_item_recognition_done",
            confidence=recognition.confidence if recognition else None,
            name=recognition.name if recognition else None,
        )

        confidence = recognition.confidence if recognition else 0.0
        form = AddItemForm()

        expiry_source = None
        if recognition and confidence >= 0.60 and recognition.name:
            form.name.data = recognition.name
            form.item_type.data = recognition.item_type
            if recognition.printed_expiry_date:
                form.expiry_date.data = recognition.printed_expiry_date
                expiry_source = "printed"
            elif recognition.shelf_life_days:
                form.expiry_date.data = date.today() + timedelta(
                    days=recognition.shelf_life_days
                )
                expiry_source = "estimated"
            else:
                form.expiry_date.data = date.today() + timedelta(
                    days=SHELF_LIFE_DAYS.get(recognition.item_type, 90)
                )
                expiry_source = "estimated"

        photo_data = [{"path": p["path"], "type": p["type"]} for p in saved_photos]
        form.photo_paths_json.data = json.dumps(photo_data)
        form.confidence_score.data = str(confidence)
        form.cache_hit.data = "1" if (recognition and recognition.cache_hit) else "0"
        form.source.data = "photo"
        if recognition and recognition.name:
            form.standard_name.data = normalize_ingredient(recognition.name)

        return render_template(
            "perishables/add_item.html",
            step="confirm",
            form=form,
            confidence=confidence,
            recognition=recognition,
            photo_items=photo_data,
            expiry_source=expiry_source,
            source="photo",
            user_locations=user_locations(current_user),
            pantry_items=PANTRY_ITEMS,
            ingredient_type_map=INGREDIENT_TYPE_MAP,
        )

    # ── POST step=barcode_confirm: barcode lookup result → show confirmation ──
    if step == "barcode_confirm":
        name = request.form.get("name", "").strip()
        item_type = request.form.get("item_type", "other")
        barcode_value = request.form.get("barcode", "").strip()
        try:
            shelf_life_days = int(request.form.get("shelf_life_days", 90))
        except (TypeError, ValueError):
            shelf_life_days = 90

        if item_type not in ITEM_TYPE_VALUES:
            item_type = "other"

        off_image_path = request.form.get("off_image_path", "").strip()
        photo_data = (
            [{"path": off_image_path, "type": "appearance"}] if off_image_path else []
        )

        form = AddItemForm()
        form.name.data = name
        form.item_type.data = item_type
        form.expiry_date.data = date.today() + timedelta(days=shelf_life_days)
        form.photo_paths_json.data = json.dumps(photo_data)
        form.confidence_score.data = "0.75"
        form.cache_hit.data = "0"
        form.source.data = "barcode"
        form.barcode.data = barcode_value
        form.standard_name.data = normalize_ingredient(name)
        form.brands.data = request.form.get("brands", "")
        form.quantity.data = request.form.get("quantity", "")
        form.ingredients_text.data = request.form.get("ingredients_text", "")
        form.labels_tags.data = request.form.get("labels_tags", "[]")
        form.product_data_source.data = "off"
        form.off_nutriscore_grade.data = request.form.get("off_nutriscore_grade", "")
        form.off_nutriscore_score.data = request.form.get("off_nutriscore_score", "")
        form.off_nova_group.data = request.form.get("off_nova_group", "")
        form.off_ecoscore_grade.data = request.form.get("off_ecoscore_grade", "")
        form.off_ecoscore_score.data = request.form.get("off_ecoscore_score", "")
        form.off_categories_tags.data = request.form.get("off_categories_tags", "[]")
        form.off_allergens_tags.data = request.form.get("off_allergens_tags", "[]")
        form.off_packaging_tags.data = request.form.get("off_packaging_tags", "[]")
        form.off_data_quality_tags.data = request.form.get(
            "off_data_quality_tags", "[]"
        )

        return render_template(
            "perishables/add_item.html",
            step="confirm",
            form=form,
            confidence=0.75,
            recognition=None,
            photo_items=photo_data,
            expiry_source="estimated",
            source="barcode",
            user_locations=user_locations(current_user),
            pantry_items=PANTRY_ITEMS,
            ingredient_type_map=INGREDIENT_TYPE_MAP,
        )

    # ── POST step=confirm: save item from confirmation card ───────────────────
    if step == "confirm":
        form = AddItemForm()
        if form.validate_on_submit():
            try:
                confidence_score = float(form.confidence_score.data)
            except (TypeError, ValueError):
                confidence_score = None
            cache_hit = (
                (form.cache_hit.data == "1") if confidence_score is not None else None
            )

            def _int_or_none(val):
                try:
                    return int(val) if val else None
                except (TypeError, ValueError):
                    return None

            item = Item(
                user_id=current_user.id,
                item_type=form.item_type.data,
                expiry_date=form.expiry_date.data,
                confidence_score=confidence_score,
                cache_hit=cache_hit,
                location=(
                    form.location.data.strip().lower() if form.location.data else None
                ),
                barcode=form.barcode.data or None,
                brands=form.brands.data or None,
                quantity=form.quantity.data or None,
                ingredients_text=form.ingredients_text.data or None,
                labels_tags=form.labels_tags.data or None,
                product_data_source=form.product_data_source.data or None,
                off_nutriscore_grade=form.off_nutriscore_grade.data or None,
                off_nutriscore_score=_int_or_none(form.off_nutriscore_score.data),
                off_nova_group=_int_or_none(form.off_nova_group.data),
                off_ecoscore_grade=form.off_ecoscore_grade.data or None,
                off_ecoscore_score=_int_or_none(form.off_ecoscore_score.data),
                off_categories_tags=form.off_categories_tags.data or None,
                off_allergens_tags=form.off_allergens_tags.data or None,
                off_packaging_tags=form.off_packaging_tags.data or None,
                off_data_quality_tags=form.off_data_quality_tags.data or None,
            )
            item.set_name(form.name.data, form.standard_name.data)
            db.session.add(item)
            db.session.flush()  # get item.id before creating photos

            try:
                photo_data = json.loads(form.photo_paths_json.data or "[]")
            except (json.JSONDecodeError, TypeError):
                photo_data = []
            if not isinstance(photo_data, list):
                photo_data = []
            photo_data = owned_photos(photo_data)

            photo_data += save_uploads(
                request.files.getlist("confirm_photos"),
                request.form.getlist("confirm_photo_types"),
            )
            attach_photos(item, photo_data)
            db.session.commit()

            logger.info(
                "item_added",
                user_id=current_user.id,
                item_id=item.id,
                item_name=item.name,
                photo_count=len(photo_data),
                item_type=item.item_type,
                confidence_score=item.confidence_score,
                cache_hit=item.cache_hit,
            )
            flash(f'"{item.name}" added to your pantry.', "success")
            if "add_another" in request.form:
                return redirect(url_for("perishables.add_item"))
            return redirect(url_for("perishables.dashboard"))

        try:
            confidence = float(form.confidence_score.data or 0)
        except ValueError:
            confidence = 0.0
        try:
            photo_items = json.loads(form.photo_paths_json.data or "[]")
        except (json.JSONDecodeError, TypeError):
            photo_items = []
        return render_template(
            "perishables/add_item.html",
            step="confirm",
            form=form,
            confidence=confidence,
            recognition=None,
            photo_items=photo_items,
            source=form.source.data or "photo",
            user_locations=user_locations(current_user),
            pantry_items=PANTRY_ITEMS,
            ingredient_type_map=INGREDIENT_TYPE_MAP,
        )

    # ── POST step=manual: save item from manual form ──────────────────────────
    if step == "manual":
        form = AddItemForm()
        if form.validate_on_submit():
            item = Item(
                user_id=current_user.id,
                item_type=form.item_type.data,
                expiry_date=form.expiry_date.data,
                location=form.location.data or None,
                barcode=(
                    form.barcode.data.strip() or None if form.barcode.data else None
                ),
            )
            item.set_name(form.name.data, form.standard_name.data)
            db.session.add(item)
            db.session.flush()

            manual_photo_data = save_uploads(request.files.getlist("manual_photos"))
            attach_photos(item, manual_photo_data)
            db.session.commit()

            logger.info(
                "item_added",
                user_id=current_user.id,
                item_id=item.id,
                item_name=item.name,
                photo_count=len(item.photos),
                item_type=item.item_type,
            )
            flash(f'"{item.name}" added to your pantry.', "success")
            return redirect(url_for("perishables.dashboard"))

        return render_template(
            "perishables/add_item.html",
            step="manual",
            form=form,
            user_locations=user_locations(current_user),
            pantry_items=PANTRY_ITEMS,
            ingredient_type_map=INGREDIENT_TYPE_MAP,
        )

    return redirect(url_for("perishables.add_item"))
