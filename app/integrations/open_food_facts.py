"""Open Food Facts: barcode lookups and product images."""

import json
import urllib.request
from urllib.parse import urlparse

from flask import current_app

from app.logging_config import get_logger

logger = get_logger(__name__)

# tried in order; all three share one api
PRODUCT_DOMAINS = [
    "world.openfoodfacts.org",
    "world.openbeautyfacts.org",
    "world.openproductsfacts.org",
]

IMAGE_HOSTS = (
    "images.openfoodfacts.org",
    "images.openfoodfacts.net",
    "static.openfoodfacts.org",
)

# first match wins
_CATEGORY_TO_ITEM_TYPE: list[tuple[frozenset[str], str]] = [
    (
        frozenset(
            {
                "en:dairy-products",
                "en:cheeses",
                "en:milks",
                "en:yogurts",
                "en:cream",
                "en:butter",
            }
        ),
        "dairy",
    ),
    (
        frozenset(
            {
                "en:sauces",
                "en:hot-sauces",
                "en:fish-sauces",
                "en:soy-sauces",
                "en:cooking-sauces",
                "en:pasta-sauces",
            }
        ),
        "sauce",
    ),
    (
        frozenset(
            {
                "en:oils-and-fats",
                "en:vegetable-oils",
                "en:cooking-oils",
                "en:olive-oils",
                "en:sesame-oils",
            }
        ),
        "oil",
    ),
    (frozenset({"en:spices", "en:herbs", "en:spice-mixes", "en:seasonings"}), "spice"),
    (
        frozenset(
            {
                "en:condiments",
                "en:vinegars",
                "en:mustards",
                "en:ketchup",
                "en:mayonnaises",
                "en:relishes",
            }
        ),
        "condiment",
    ),
    (
        frozenset(
            {
                "en:fresh-produce",
                "en:vegetables",
                "en:fruits",
                "en:fresh-vegetables",
                "en:fresh-fruits",
            }
        ),
        "produce",
    ),
    (
        frozenset(
            {
                "en:dried-products",
                "en:cereals",
                "en:legumes",
                "en:pasta",
                "en:rice",
                "en:noodles",
                "en:dried-foods",
            }
        ),
        "dried",
    ),
    (
        frozenset({"en:seafood", "en:fish", "en:shellfish", "en:fish-products"}),
        "seafood",
    ),
    (frozenset({"en:tofu", "en:soy-products", "en:tempeh"}), "tofu"),
]


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(
        url, headers={"User-Agent": current_app.config["OFF_USER_AGENT"]}
    )


def is_image_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.netloc in IMAGE_HOSTS


def item_type_for(categories: list[str]) -> str:
    category_set = set(categories)
    for categories_for_type, item_type in _CATEGORY_TO_ITEM_TYPE:
        if category_set & categories_for_type:
            return item_type
    return "other"


def lookup_product(barcode: str) -> dict | None:
    for domain in PRODUCT_DOMAINS:
        url = f"https://{domain}/api/v2/product/{barcode}.json"
        try:
            with urllib.request.urlopen(_request(url), timeout=5) as response:
                body = json.loads(response.read())
        except Exception as error:
            # a barcode that is simply unknown answers normally; this is the service failing
            logger.warning(
                "off_lookup_failed", domain=domain, error=type(error).__name__
            )
            continue
        if body.get("status") == 1 and body.get("product"):
            return body["product"]
    return None


def fetch_image(url: str, timeout: int = 8) -> tuple[bytes, str]:
    """Return the image bytes and content type; raise ValueError for a host outside IMAGE_HOSTS."""
    if not is_image_url(url):
        raise ValueError(f"not an open food facts image: {url}")
    with urllib.request.urlopen(_request(url), timeout=timeout) as response:
        return response.read(), response.headers.get("Content-Type", "image/jpeg")
