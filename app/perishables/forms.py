from datetime import date
from uuid import uuid4
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, SelectField, SubmitField, HiddenField
from wtforms.fields import DateField
from wtforms.validators import AnyOf, DataRequired, Length, Optional, ValidationError

from app.domain.expiry import latest_allowed_expiry
from app.domain.items import ITEM_TYPES
from app.models import ITEM_TEXT_LIMITS

NUTRISCORE_GRADES = ("A", "B", "C", "D", "E")
NOVA_GROUPS = ("1", "2", "3", "4")


def _strip(value):
    return value.strip() if isinstance(value, str) else value


INGREDIENT_TYPE_MAP: dict[str, str] = {
    # Sauces
    "Oyster sauce": "sauce",
    "Hoisin sauce": "sauce",
    "Sweet soy sauce": "sauce",
    "Kecap manis": "sauce",
    "XO sauce": "sauce",
    "Black bean sauce": "sauce",
    "Char siu sauce": "sauce",
    "Plum sauce": "sauce",
    "Sweet chilli sauce": "sauce",
    "Teriyaki sauce": "sauce",
    "Pad Thai sauce": "sauce",
    "Green curry paste": "sauce",
    "Massaman paste": "sauce",
    "Red curry paste": "sauce",
    "Sesame paste": "sauce",
    "Tomato puree": "sauce",
    "Vegetarian oyster sauce": "sauce",
    # Oils
    "Sesame oil": "oil",
    "Chilli oil": "oil",
    "Olive oil": "oil",
    "Peanut oil": "oil",
    "Vegetable oil": "oil",
    "Lard": "oil",
    # Condiments
    "Fish sauce": "condiment",
    "Light soy sauce": "condiment",
    "Dark soy sauce": "condiment",
    "Rice vinegar": "condiment",
    "Black vinegar": "condiment",
    "Chinkiang vinegar": "condiment",
    "Mirin": "condiment",
    "Miso paste": "condiment",
    "White miso": "condiment",
    "Red miso": "condiment",
    "Gochujang": "condiment",
    "Doenjang": "condiment",
    "Sambal oelek": "condiment",
    "Sriracha": "condiment",
    "Doubanjiang": "condiment",
    "Chilli bean paste": "condiment",
    "Ponzu": "condiment",
    "Maggi seasoning": "condiment",
    "Shrimp paste": "condiment",
    "Belacan": "condiment",
    "Tamarind paste": "condiment",
    "Laksa paste": "condiment",
    "Dashi powder": "condiment",
    "Dashi stock": "condiment",
    "Lemongrass paste": "condiment",
    "Ketchup": "condiment",
    "Mayonnaise": "condiment",
    "Peanut butter": "condiment",
    "White vinegar": "condiment",
    "Red vinegar": "condiment",
    "Chicken bouillon": "condiment",
    "Fermented bean curd": "condiment",
    "Red fermented bean curd": "condiment",
    "Kimchi": "condiment",
    "Taucheo": "condiment",
    "Tahini": "condiment",
    "Tamari": "condiment",
    "Honey": "condiment",
    "Cooking wine": "condiment",
    # Spices & dried herbs
    "Gochugaru": "spice",
    "Five spice powder": "spice",
    "Curry powder": "spice",
    "Turmeric powder": "spice",
    "White pepper": "spice",
    "Sichuan peppercorn": "spice",
    "Star anise": "spice",
    "Dried chillies": "spice",
    "Chilli flakes": "spice",
    "Togarashi": "spice",
    "Galangal powder": "spice",
    "Garam masala": "spice",
    "Candlenut": "spice",
    "MSG": "spice",
    "Bay leaves": "spice",
    "Cardamom": "spice",
    "Chaat masala": "spice",
    "Cinnamon": "spice",
    "Cumin seeds": "spice",
    "Mango powder": "spice",
    "Oregano": "spice",
    "Paprika": "spice",
    "Red chilli powder": "spice",
    "Sand ginger powder": "spice",
    "Annatto": "spice",
    "Sesame seeds": "spice",
    "Black sesame seeds": "spice",
    # Dried goods
    "Agar agar": "dried",
    "Jasmine rice": "dried",
    "Glutinous rice": "dried",
    "Brown rice": "dried",
    "Rice flour": "dried",
    "Tapioca starch": "dried",
    "Cornstarch": "dried",
    "Potato starch": "dried",
    "Panko breadcrumbs": "dried",
    "Rice noodles": "dried",
    "Glass noodles": "dried",
    "Egg noodles": "dried",
    "Udon noodles": "dried",
    "Soba noodles": "dried",
    "Instant noodles": "dried",
    "Wonton wrappers": "dried",
    "Spring roll wrappers": "dried",
    "Dumpling wrappers": "dried",
    "Dried shiitake mushrooms": "dried",
    "Wood ear mushrooms": "dried",
    "Dried shrimp": "dried",
    "Dried scallops": "dried",
    "Fermented black beans": "dried",
    "Lily buds": "dried",
    "Bean curd skin": "dried",
    "Dried red dates": "dried",
    "Kombu": "dried",
    "Nori": "dried",
    "Wakame": "dried",
    "Bonito flakes": "dried",
    "Lap cheong": "dried",
    "Desiccated coconut": "dried",
    "Grated coconut": "dried",
    "Toasted coconut": "dried",
    "Active dry yeast": "dried",
    "Baking powder": "dried",
    "Baking soda": "dried",
    "Glutinous rice flour": "dried",
    "Gram flour": "dried",
    "All-purpose flour": "dried",
    "Breadcrumbs": "dried",
    "Whole wheat flour": "dried",
    "Whole wheat noodles": "dried",
    "Rice vermicelli": "dried",
    "Flat rice noodles": "dried",
    "Dried mandarin orange peel": "dried",
    "Dried red beans": "dried",
    "Goji berry": "dried",
    "Mung bean": "dried",
    "Peanuts": "dried",
    "Salted fish": "dried",
    # Tofu & soy
    "Silken tofu": "tofu",
    "Firm tofu": "tofu",
    "Tofu puffs": "tofu",
    "Soft tofu": "tofu",
    "Tempeh": "tofu",
    # Seafood
    "Fish balls": "seafood",
    "Fish cakes": "seafood",
    # Dairy
    "Coconut milk": "other",
    "Coconut cream": "other",
    "Condensed milk": "dairy",
    "Evaporated milk": "dairy",
    "Milk": "dairy",
    "Butter": "dairy",
    "Paneer": "dairy",
    # Produce
    "Capsicum": "produce",
    "Chilli": "produce",
    "Galangal": "produce",
    "Garlic": "produce",
    "Ginger": "produce",
    "Lemongrass": "produce",
    "Onion": "produce",
    "Red onion": "produce",
    "Shallots": "produce",
    "Spring onions": "produce",
    "Turmeric": "produce",
    "Water chestnuts": "produce",
    "Bamboo shoots": "produce",
    "Baby corn": "produce",
    "Pandan leaves": "produce",
    "Kaffir lime leaves": "produce",
    "Curry leaves": "produce",
    "King oyster mushroom": "produce",
    "Seafood mushroom": "produce",
    # Other
    "Eggs": "other",
    "Nutmeg": "spice",
    "Sugar": "other",
    "Sake": "other",
    "Shaoxing wine": "other",
    "Coconut sugar": "other",
    "Palm sugar": "other",
    "Rock sugar": "other",
    "Pandan extract": "other",
    "Rice wine": "other",
    "Vanilla extract": "other",
}


class ItemFieldsForm(FlaskForm):
    """The item fields a person sets, checked the same way when adding and editing."""

    name = StringField(
        "Item name",
        filters=[_strip],
        validators=[
            DataRequired("Item name is required."),
            Length(max=ITEM_TEXT_LIMITS["name"], message="Item name is too long."),
        ],
    )
    standard_name = StringField(
        "Standard ingredient name",
        filters=[_strip],
        validators=[
            Length(
                max=ITEM_TEXT_LIMITS["standard_name"],
                message="Ingredient name is too long.",
            )
        ],
    )
    item_type = SelectField("Type", choices=ITEM_TYPES, default="unknown")
    location = StringField(
        "Location",
        filters=[_strip],
        validators=[
            Length(
                max=ITEM_TEXT_LIMITS["location"], message="Location name is too long."
            )
        ],
    )
    expiry_date = DateField("Expiry date", validators=[DataRequired()])
    barcode = StringField(
        "Barcode (optional)",
        filters=[_strip],
        validators=[
            Length(max=ITEM_TEXT_LIMITS["barcode"], message="Barcode is too long.")
        ],
    )
    brands = HiddenField(
        filters=[_strip],
        validators=[
            Length(max=ITEM_TEXT_LIMITS["brands"], message="Brand name is too long.")
        ],
    )
    quantity = HiddenField(
        filters=[_strip],
        validators=[
            Length(max=ITEM_TEXT_LIMITS["quantity"], message="Size is too long.")
        ],
    )
    off_nutriscore_grade = HiddenField(
        filters=[lambda value: (value or "").strip().upper()],
        validators=[Optional(), AnyOf(NUTRISCORE_GRADES, "Invalid Nutri-Score grade.")],
    )
    off_nova_group = HiddenField(
        filters=[_strip],
        validators=[Optional(), AnyOf(NOVA_GROUPS, "Invalid NOVA group.")],
    )

    def validate_expiry_date(self, field):
        max_date = latest_allowed_expiry(date.today())
        if field.data > max_date:
            raise ValidationError(
                "Expiry date cannot be more than 5 years in the future."
            )


class AddItemForm(ItemFieldsForm):
    photo = FileField(
        "Photo (optional)", validators=[FileAllowed(["jpg", "jpeg", "png", "webp"])]
    )
    photo_paths_json = (
        HiddenField()
    )  # JSON: [{"path": "...", "type": "appearance"}, ...]
    confidence_score = HiddenField()
    cache_hit = HiddenField()
    source = HiddenField()  # "barcode", "photo", or "manual"
    # one per form shown, so a second save of the same form adds nothing
    save_token = HiddenField(default=lambda: uuid4().hex)

    # Product detail fields — passed through hidden fields from barcode lookup
    ingredients_text = HiddenField()
    labels_tags = HiddenField()  # JSON list
    product_data_source = HiddenField()  # "off" or "ocr"
    off_nutriscore_score = HiddenField()
    # the column holds one letter, as the barcode lookup sends it
    off_ecoscore_grade = HiddenField(
        filters=[lambda value: (value or "").strip().lower()[:1]]
    )
    off_ecoscore_score = HiddenField()
    off_categories_tags = HiddenField()  # JSON list
    off_allergens_tags = HiddenField()  # JSON list
    off_packaging_tags = HiddenField()  # JSON list
    off_data_quality_tags = HiddenField()  # JSON list

    submit = SubmitField("Save item")
