from app import storage


def test_gcs_photo_with_old_full_url_is_read_by_object_name(app, monkeypatch):
    requested = []
    monkeypatch.setattr(
        storage,
        "download_photo",
        lambda name, bucket, credentials: requested.append(name) or b"jpeg",
    )
    monkeypatch.setitem(app.config, "GCS_BUCKET_NAME", "bucket")

    data = storage.read_photo_file(
        "https://storage.googleapis.com/bucket/users/1/abc.jpg"
    )

    assert (data, requested) == (b"jpeg", ["users/1/abc.jpg"])


def test_open_food_facts_photo_is_not_deleted_from_storage(app, monkeypatch):
    deleted = []
    monkeypatch.setattr(storage, "delete_photo", lambda *args: deleted.append(args))
    monkeypatch.setitem(app.config, "GCS_BUCKET_NAME", "bucket")

    storage.delete_photo_file("https://images.openfoodfacts.org/images/front.jpg")

    assert deleted == []
