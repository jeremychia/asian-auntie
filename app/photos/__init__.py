from flask import Blueprint

photos_bp = Blueprint("photos", __name__)

from app.photos import routes  # noqa: E402, F401
