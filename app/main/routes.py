from flask import Blueprint, render_template, redirect, url_for, request, jsonify
from flask_login import current_user

from pantry_core.items import PANTRY_ITEMS
from app.recipes.search import find_recipes, sort_recipes

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def landing():
    if current_user.is_authenticated:
        return redirect(url_for("perishables.dashboard"))
    return render_template("landing.html", pantry_vocab=PANTRY_ITEMS)


@main_bp.route("/search")
def search():
    raw = request.args.get("ingredients", "")
    ingredients = [i.strip() for i in raw.split(",") if i.strip()]
    if not ingredients:
        return jsonify({"results": []})

    results = sort_recipes(find_recipes(ingredients), "match")
    return jsonify({"results": results[:12]})
