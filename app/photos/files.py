"""Turning uploads into stored, compressed photo files and ItemPhoto rows."""

import hashlib
from flask_login import current_user
from PIL import UnidentifiedImageError
from werkzeug.utils import secure_filename

from app.extensions import db
from app.images import jpeg_bytes, upright_image
from app.integrations import open_food_facts as off
from app.logging_config import get_logger
from app.models import ItemPhoto
from app.storage import save_photo_file

logger = get_logger(__name__)

MAX_PHOTO_KB = 100
MAX_PHOTO_SIDE = 1280


def owned_photos(photo_data: list) -> list[dict]:
    """Keep only this user's uploads and Open Food Facts images; the list comes back from the browser."""
    own_prefix = f"users/{current_user.id}/"
    owned = []
    for photo in photo_data:
        path = photo.get("path") if isinstance(photo, dict) else None
        if not isinstance(path, str):
            continue
        if (path.startswith(own_prefix) and ".." not in path) or off.is_image_url(path):
            owned.append(photo)
        else:
            logger.warning("photo_path_rejected", user_id=current_user.id)
    return owned


def save_compressed(image_bytes: bytes, original_filename: str) -> str:
    """Store the picture upright as a jpeg under MAX_PHOTO_KB in the user's folder and return its path."""
    image = upright_image(image_bytes, MAX_PHOTO_SIDE)
    quality = 85
    compressed_bytes = jpeg_bytes(image, quality)
    while len(compressed_bytes) > MAX_PHOTO_KB * 1024 and quality > 50:
        quality -= 5
        compressed_bytes = jpeg_bytes(image, quality)

    filename = secure_filename(original_filename) or "photo.jpg"
    if not filename.lower().endswith((".jpg", ".jpeg")):
        filename = (
            filename.rsplit(".", 1)[0] + ".jpg"
            if "." in filename
            else filename + ".jpg"
        )

    content_hash = hashlib.sha256(compressed_bytes).hexdigest()[:16]
    unique_name = f"users/{current_user.id}/{content_hash}_{filename}"

    return save_photo_file(compressed_bytes, unique_name)


def save_uploads(uploads, photo_types: list[str] | None = None) -> list[dict]:
    """Store each non-empty upload; photo_types lines up with uploads by position."""
    photo_types = photo_types or []
    saved = []
    for index, upload in enumerate(uploads):
        if not (upload and upload.filename):
            continue
        image_bytes = upload.read()
        if not image_bytes:
            continue
        try:
            path = save_compressed(image_bytes, upload.filename)
        except UnidentifiedImageError:
            logger.warning("photo_upload_not_a_picture", user_id=current_user.id)
            continue
        photo_type = photo_types[index] if index < len(photo_types) else "appearance"
        if photo_type not in ItemPhoto.VALID_TYPES:
            photo_type = "appearance"
        saved.append({"path": path, "type": photo_type, "bytes": image_bytes})
    return saved


def attach_photos(item, photo_data: list[dict]) -> None:
    """Add ItemPhoto rows after the item's existing photos."""
    first_order = len(item.photos)
    for offset, photo in enumerate(photo_data):
        photo_type = photo.get("type", "appearance")
        if photo_type not in ItemPhoto.VALID_TYPES:
            photo_type = "appearance"
        db.session.add(
            ItemPhoto(
                item_id=item.id,
                photo_path=photo["path"],
                photo_type=photo_type,
                display_order=first_order + offset,
            )
        )
