from flask import Blueprint

perishables_bp = Blueprint("perishables", __name__)

from app.perishables import add, audit, items  # noqa: E402, F401
