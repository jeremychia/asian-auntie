from datetime import date, datetime, timezone
from flask import abort
from flask_login import UserMixin
from app.domain.dates import local_today
from app.domain.items import PANTRY_ACTIONS, REMOVAL_REASONS, STALE_AFTER_DAYS
from app.extensions import db
from pantry_core.matching import normalize_ingredient


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    # Notification preferences
    # cooking_days: JSON list of weekday ints (0=Mon … 6=Sun), null = use 3-day fallback
    cooking_days = db.Column(db.Text, nullable=True)
    push_subscription = db.Column(db.Text, nullable=True)  # Web Push subscription JSON
    notifications_enabled = db.Column(db.Boolean, nullable=False, default=False)

    # Onboarding / user profile
    # location: short region code — MY, SG, TH, VN, ID, PH, CN, GB, EU, AU, US, OTHER
    location = db.Column(db.String(16), nullable=True)
    # cuisine_prefs: JSON list of cuisine names e.g. ["Malaysian", "Thai"]
    cuisine_prefs = db.Column(db.Text, nullable=True)
    # household_size: "solo", "2-3", "4-5", "6+"
    household_size = db.Column(db.String(16), nullable=True)
    # gdpr_consent + consent_date: explicit consent record for EU/UK users;
    # set for all users when they complete onboarding (True = agreed)
    gdpr_consent = db.Column(db.Boolean, nullable=True)
    consent_date = db.Column(db.DateTime, nullable=True)
    onboarding_done = db.Column(db.Boolean, nullable=False, default=False)
    # Cuisines outside our current corpus that users want to cook — user research signal
    other_cuisine_requests = db.Column(db.Text, nullable=True)  # JSON list of strings

    # Recipe expiry preference: 0 = exclude expired, >0 = include up to N days past expiry
    expired_items_days = db.Column(db.Integer, nullable=False, default=0)

    # Storage locations for this user — JSON list of strings; null = use app defaults
    custom_locations = db.Column(db.Text, nullable=True)

    # IANA name sent by the browser, e.g. "Asia/Singapore"; null until the first page visit
    time_zone = db.Column(db.String(64), nullable=True)

    items = db.relationship("Item", back_populates="user", lazy="dynamic")
    refresh_tokens = db.relationship(
        "RefreshToken", back_populates="user", lazy="dynamic"
    )

    def today(self) -> date:
        return local_today(self.time_zone)

    def __repr__(self):
        return f"<User {self.username}>"


class Item(db.Model):
    __tablename__ = "items"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False, index=True
    )

    name = db.Column(db.String(256), nullable=False)
    item_type = db.Column(
        db.String(32),
        nullable=False,
        default="unknown",
        # valid values: app/domain/items.py ITEM_TYPES
    )
    expiry_date = db.Column(db.Date, nullable=False)

    # Recognition metadata
    confidence_score = db.Column(db.Float, nullable=True)
    cache_hit = db.Column(db.Boolean, nullable=True)

    date_added = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    # Storage location — fridge, freezer, pantry, cupboard, counter
    location = db.Column(db.String(32), nullable=True)

    # Canonical pantry ingredient name for recipe matching (e.g. "Coconut milk")
    standard_name = db.Column(db.String(256), nullable=True)

    # Barcode value if item was identified via barcode scan
    barcode = db.Column(db.String(64), nullable=True)

    # the add form that saved this item; unique, so a double tap on save adds one item
    save_token = db.Column(db.String(32), nullable=True)

    # values in QUANTITY_STATES, app/domain/items.py
    quantity_state = db.Column(db.String(16), nullable=True)

    # Audit fields — usage_frequency drives ghost thresholds; last_checked_at resets on "Still Here"
    usage_frequency = db.Column(db.String(16), nullable=True)  # USAGE_FREQUENCIES
    last_checked_at = db.Column(db.DateTime, nullable=True)

    # Soft delete — set on removal, null while in inventory
    removed_at = db.Column(db.DateTime, nullable=True)
    removal_reason = db.Column(db.String(32), nullable=True)  # REMOVAL_REASONS

    # Product detail fields — populated from OFF barcode lookup or future OCR
    brands = db.Column(db.String(256), nullable=True)
    quantity = db.Column(db.String(64), nullable=True)
    ingredients_text = db.Column(db.Text, nullable=True)
    labels_tags = db.Column(db.Text, nullable=True)  # JSON list
    product_data_source = db.Column(db.String(16), nullable=True)  # "off" or "ocr"

    # OFF analytics fields — scores and classifications from Open Food Facts
    off_nutriscore_grade = db.Column(db.String(1), nullable=True)
    off_nutriscore_score = db.Column(db.Integer, nullable=True)
    off_nova_group = db.Column(db.Integer, nullable=True)
    off_ecoscore_grade = db.Column(db.String(1), nullable=True)
    off_ecoscore_score = db.Column(db.Integer, nullable=True)
    off_categories_tags = db.Column(db.Text, nullable=True)  # JSON list
    off_allergens_tags = db.Column(db.Text, nullable=True)  # JSON list
    off_packaging_tags = db.Column(db.Text, nullable=True)  # JSON list
    off_data_quality_tags = db.Column(
        db.Text, nullable=True
    )  # JSON list — drives future contribution

    user = db.relationship("User", back_populates="items")
    photos = db.relationship(
        "ItemPhoto",
        back_populates="item",
        order_by="ItemPhoto.display_order",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    __table_args__ = (db.UniqueConstraint("save_token", name="uq_items_save_token"),)

    @property
    def group_key(self) -> str:
        """Batches of one product share a dashboard card: same barcode, else same ingredient, else same name."""
        return self.barcode or self.standard_name or self.name

    @classmethod
    def owned(cls, item_id: int, user_id: int, removed: bool = False):
        """The user's item, in the pantry by default or already removed when removed=True; None if neither."""
        query = cls.query.filter_by(id=item_id, user_id=user_id)
        if removed:
            query = query.filter(cls.removed_at.isnot(None))
        else:
            query = query.filter(cls.removed_at.is_(None))
        return query.first()

    @classmethod
    def owned_or_404(cls, item_id: int, user_id: int, removed: bool = False):
        """Item.owned, or a 404 page."""
        item = cls.owned(item_id, user_id, removed)
        if item is None:
            abort(404)
        return item

    @property
    def is_active(self):
        return self.removed_at is None

    def set_name(self, name: str, standard_name: str | None = None) -> None:
        """Recipe matching reads standard_name, so it follows the name unless the user picked one."""
        name = name.strip()
        picked = (standard_name or "").strip()
        # the edit page sends the current ingredient back, which on a rename is not a pick
        sent_back_unchanged = picked == self.standard_name and name != self.name
        if picked and not sent_back_unchanged:
            self.standard_name = picked
        # an empty standard_name was cleared by the user; None was not sent at all
        elif (
            standard_name is not None or name != self.name or self.standard_name is None
        ):
            self.standard_name = normalize_ingredient(name)
        self.name = name

    def remove(self, reason: str, at: datetime | None = None) -> None:
        if reason not in REMOVAL_REASONS:
            raise ValueError(f"unknown removal reason: {reason!r}")
        self.removed_at = at or datetime.now(timezone.utc)
        self.removal_reason = reason

    def apply_action(
        self, action: str, at: datetime, location: str | None = None
    ) -> None:
        """Record what the pantry check found: still here, used up, tossed or moved."""
        if action not in PANTRY_ACTIONS:
            raise ValueError(f"unknown pantry action: {action!r}")
        if action == "checkin":
            self.last_checked_at = at
        elif action == "used":
            self.remove("used", at=at)
        elif action == "discard":
            self.remove("discarded", at=at)
        elif action == "relocate":
            self.location = location or None

    def restore(self) -> None:
        self.removed_at = None
        self.removal_reason = None

    @property
    def has_photo(self):
        return bool(self.photos)

    @property
    def display_photo(self):
        """Best photo for display — prefer appearance type over barcode/label."""
        appearance = [p for p in self.photos if p.photo_type == "appearance"]
        if appearance:
            return appearance[0]
        return self.photos[0] if self.photos else None

    @property
    def effective_last_seen(self):
        return self.last_checked_at or self.date_added

    @property
    def staleness_days(self):
        now = datetime.now(timezone.utc)
        base = self.effective_last_seen
        if base.tzinfo is None:
            base = base.replace(tzinfo=timezone.utc)
        return (now - base).days

    @property
    def ghost_level(self):
        d = self.staleness_days
        amber_t, red_t = STALE_AFTER_DAYS.get(
            self.usage_frequency, STALE_AFTER_DAYS["medium"]
        )
        if d > red_t:
            return "red"
        if d > amber_t:
            return "amber"
        return None

    def __repr__(self):
        return f"<Item {self.name} expires={self.expiry_date}>"


# the longest text each item column holds, so forms and the api refuse what the database would
ITEM_TEXT_LIMITS = {
    name: Item.__table__.c[name].type.length
    for name in ("name", "standard_name", "location", "barcode", "brands", "quantity")
}


class ItemPhoto(db.Model):
    __tablename__ = "item_photos"

    VALID_TYPES = {"barcode", "appearance", "nutritional_label", "expiry_date", "other"}

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(
        db.Integer, db.ForeignKey("items.id"), nullable=False, index=True
    )
    photo_path = db.Column(db.String(512), nullable=False)
    photo_type = db.Column(db.String(32), nullable=False, default="appearance")
    display_order = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    item = db.relationship("Item", back_populates="photos")

    @property
    def photo_url(self) -> str:
        return f"/photo/{self.id}"

    def __repr__(self):
        return f"<ItemPhoto {self.photo_type} {self.photo_path[:32]}>"


class RecognitionCache(db.Model):
    __tablename__ = "recognition_cache"

    id = db.Column(db.Integer, primary_key=True)
    image_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    result_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    def __repr__(self):
        return f"<RecognitionCache {self.image_hash[:16]}>"


class RecipeEngagement(db.Model):
    __tablename__ = "recipe_engagements"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False, index=True
    )
    recipe_id = db.Column(db.String(64), nullable=False, index=True)
    # values in app/domain/recipes.py
    feedback = db.Column(db.String(32), nullable=True)
    skip_reason = db.Column(db.String(64), nullable=True)
    view_count = db.Column(db.Integer, nullable=False, default=0)
    click_count = db.Column(db.Integer, nullable=True)  # clicks to external recipe link
    engaged_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    user = db.relationship(
        "User", backref=db.backref("recipe_engagements", lazy="dynamic")
    )

    __table_args__ = (
        db.UniqueConstraint("user_id", "recipe_id", name="uq_recipe_engagement"),
    )

    def __repr__(self):
        return f"<RecipeEngagement user={self.user_id} recipe={self.recipe_id} feedback={self.feedback}>"


class RefreshToken(db.Model):
    __tablename__ = "refresh_tokens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False, index=True
    )
    token_jti = db.Column(db.String(36), unique=True, nullable=False, index=True)
    issued_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    expires_at = db.Column(db.DateTime, nullable=False)
    revoked = db.Column(db.Boolean, nullable=False, default=False)

    user = db.relationship("User", back_populates="refresh_tokens")

    def __repr__(self):
        return f"<RefreshToken jti={self.token_jti} revoked={self.revoked}>"


class JobRun(db.Model):
    """One row per scheduled job per day; every web worker runs the scheduler, and only the one that inserts first does the work."""

    __tablename__ = "job_runs"

    id = db.Column(db.Integer, primary_key=True)
    job_name = db.Column(db.String(64), nullable=False)
    run_date = db.Column(db.Date, nullable=False)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (db.UniqueConstraint("job_name", "run_date", name="uq_job_run"),)

    def __repr__(self):
        return f"<JobRun {self.job_name} {self.run_date}>"
