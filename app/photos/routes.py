from flask import Response, abort, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.integrations import open_food_facts as off
from app.logging_config import get_logger
from app.models import Item, ItemPhoto
from app.photos import photos_bp
from app.photos.files import attach_photos, save_uploads
from app.storage import delete_photo_file, read_photo_file

logger = get_logger(__name__)


def _photo_response(photo_path: str):
    try:
        data = read_photo_file(photo_path)
    except FileNotFoundError:
        abort(404)
    response = Response(data, content_type="image/jpeg")
    response.headers["Cache-Control"] = "private, max-age=604800"
    return response


@photos_bp.route("/photo/<int:photo_id>")
@login_required
def serve_photo(photo_id):
    photo = db.session.get(ItemPhoto, photo_id)
    if not photo or photo.item.user_id != current_user.id:
        abort(403)

    # an open food facts image is stored as its url when the download failed at add time
    if photo.photo_path.startswith("https://") and not photo.photo_path.startswith(
        "https://storage.googleapis.com/"
    ):
        try:
            data, content_type = off.fetch_image(photo.photo_path, timeout=10)
        except Exception:
            abort(404)
        response = Response(data, content_type=content_type)
        response.headers["Cache-Control"] = "private, max-age=604800"
        return response

    return _photo_response(photo.photo_path)


# the confirm step shows photos before the item exists, so these are checked by folder
@photos_bp.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    expected_prefix = f"users/{current_user.id}/"
    if not filename.startswith(expected_prefix):
        abort(403)
    return _photo_response(filename)


@photos_bp.route("/items/<int:item_id>/photos/<int:photo_id>/type", methods=["POST"])
@login_required
def update_photo_type(item_id, photo_id):
    item = Item.owned_or_404(item_id, current_user.id)
    photo = ItemPhoto.query.filter_by(id=photo_id, item_id=item.id).first_or_404()
    new_type = request.form.get("photo_type", "appearance")
    if new_type not in ItemPhoto.VALID_TYPES:
        new_type = "appearance"
    photo.photo_type = new_type
    db.session.commit()
    return redirect(url_for("photos.edit_photos", item_id=item_id))


@photos_bp.route("/items/<int:item_id>/photos", methods=["GET"])
@login_required
def edit_photos(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    return render_template("perishables/edit_photos.html", item=item)


@photos_bp.route("/items/<int:item_id>/photos/add", methods=["POST"])
@login_required
def add_photo(item_id):
    item = Item.owned_or_404(item_id, current_user.id)
    saved = save_uploads(
        request.files.getlist("photos"), request.form.getlist("photo_types")
    )
    attach_photos(item, saved)
    added = len(saved)
    if added:
        db.session.commit()
        logger.info(
            "photo_added", user_id=current_user.id, item_id=item.id, count=added
        )
    return redirect(url_for("photos.edit_photos", item_id=item_id))


@photos_bp.route("/items/<int:item_id>/photos/<int:photo_id>/delete", methods=["POST"])
@login_required
def delete_photo(item_id, photo_id):
    item = Item.owned_or_404(item_id, current_user.id)
    photo = ItemPhoto.query.filter_by(id=photo_id, item_id=item.id).first_or_404()

    # the same picture saved for two items is one file, so keep it while another photo uses it
    shared = (
        ItemPhoto.query.filter(
            ItemPhoto.photo_path == photo.photo_path, ItemPhoto.id != photo.id
        ).count()
        > 0
    )
    if not shared:
        delete_photo_file(photo.photo_path)

    db.session.delete(photo)
    remaining = (
        ItemPhoto.query.filter_by(item_id=item.id)
        .filter(ItemPhoto.id != photo_id)
        .order_by(ItemPhoto.display_order)
        .all()
    )
    for idx, p in enumerate(remaining):
        p.display_order = idx
    db.session.commit()
    logger.info(
        "photo_deleted", user_id=current_user.id, item_id=item.id, photo_id=photo_id
    )
    return redirect(url_for("photos.edit_photos", item_id=item_id))
