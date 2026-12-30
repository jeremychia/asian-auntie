"""Photo files: Google Cloud Storage when GCS_BUCKET_NAME is set, the local upload folder otherwise."""

import json
import os

from flask import current_app
from werkzeug.security import safe_join

from app.logging_config import get_logger

logger = get_logger(__name__)


def _gcs_client(credentials_json: str | None):
    from google.cloud import storage as gcs

    if credentials_json:
        from google.oauth2 import service_account

        creds = service_account.Credentials.from_service_account_info(
            json.loads(credentials_json)
        )
        return gcs.Client(credentials=creds)
    return gcs.Client()


def download_photo(
    object_name: str, bucket_name: str, credentials_json: str | None = None
) -> bytes:
    return (
        _gcs_client(credentials_json)
        .bucket(bucket_name)
        .blob(object_name)
        .download_as_bytes()
    )


def delete_photo(
    object_name: str, bucket_name: str, credentials_json: str | None = None
) -> None:
    _gcs_client(credentials_json).bucket(bucket_name).blob(object_name).delete()


def upload_photo(
    image_bytes: bytes,
    object_name: str,
    bucket_name: str,
    credentials_json: str | None = None,
) -> str:
    """Upload to a private bucket and return the object name; /photo/<id> serves it."""
    blob = _gcs_client(credentials_json).bucket(bucket_name).blob(object_name)
    blob.upload_from_string(image_bytes, content_type="image/jpeg")
    return object_name


def _bucket_settings() -> tuple[str, str | None]:
    return (
        current_app.config.get("GCS_BUCKET_NAME") or "",
        current_app.config.get("GCS_CREDENTIALS_JSON") or None,
    )


def _object_name(photo_path: str, bucket_name: str) -> str:
    """Older rows stored the full public URL rather than the object name."""
    prefix = f"https://storage.googleapis.com/{bucket_name}/"
    return photo_path[len(prefix) :] if photo_path.startswith(prefix) else photo_path


def _local_path(photo_path: str) -> str:
    path = safe_join(current_app.config["UPLOAD_FOLDER"], photo_path)
    if path is None:
        raise FileNotFoundError(photo_path)
    return path


def save_photo_file(image_bytes: bytes, photo_path: str) -> str:
    bucket_name, credentials_json = _bucket_settings()
    if bucket_name:
        return upload_photo(image_bytes, photo_path, bucket_name, credentials_json)
    path = _local_path(photo_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as file:
        file.write(image_bytes)
    return photo_path


def read_photo_file(photo_path: str) -> bytes:
    """Raise FileNotFoundError when the photo cannot be read."""
    bucket_name, credentials_json = _bucket_settings()
    if bucket_name:
        try:
            return download_photo(
                _object_name(photo_path, bucket_name), bucket_name, credentials_json
            )
        except Exception as error:
            raise FileNotFoundError(photo_path) from error
    with open(_local_path(photo_path), "rb") as file:
        return file.read()


def delete_photo_file(photo_path: str) -> None:
    """Log and carry on when the file is already gone, so the database row can still be deleted."""
    bucket_name, credentials_json = _bucket_settings()
    if _object_name(photo_path, bucket_name).startswith("https://"):
        return  # an Open Food Facts image we never stored
    try:
        if bucket_name:
            delete_photo(
                _object_name(photo_path, bucket_name), bucket_name, credentials_json
            )
        else:
            os.remove(_local_path(photo_path))
    except Exception:
        logger.warning(
            "photo_file_delete_failed", storage="gcs" if bucket_name else "local"
        )
