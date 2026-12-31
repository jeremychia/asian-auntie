import os
import time
from flask import Flask, g, jsonify, render_template, request
from flask_login import current_user
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from config import get_config
from app.extensions import db, login_manager, bcrypt, jwt, limiter, cors, migrate, csrf
from app.logging_config import configure_logging, get_logger

logger = get_logger(__name__)

# settings stays open so a user can still delete an account they never finished setting up
PAGES_AFTER_ONBOARDING = {"perishables", "recipes", "photos"}

ERROR_PAGES = {
    400: (
        "That didn't go through",
        "The page may have been open too long. Go back, reload it and try again.",
    ),
    403: ("That isn't yours", "It belongs to another account."),
    404: ("We couldn't find that", "It may have been removed, or the link is wrong."),
    429: ("Too many tries", "Wait a minute, then try again."),
    500: ("Something went wrong on our side", "Try again in a moment."),
}


def create_app():
    configure_logging()

    root = os.path.dirname(os.path.dirname(__file__))
    app = Flask(
        __name__,
        template_folder=os.path.join(root, "templates"),
        static_folder=os.path.join(root, "static"),
        instance_relative_config=True,
    )
    app.config.from_object(get_config())
    if app.config["PROXY_HOPS"]:
        hops = app.config["PROXY_HOPS"]
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops)

    # Create local upload folder only when GCS is not configured
    if not app.config.get("GCS_BUCKET_NAME"):
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.instance_path, exist_ok=True)

    # Initialise extensions
    db.init_app(app)
    login_manager.init_app(app)
    bcrypt.init_app(app)
    jwt.init_app(app)
    limiter.init_app(app)
    cors.init_app(
        app, resources={r"/api/*": {"origins": app.config["ALLOWED_ORIGINS"]}}
    )
    migrate.init_app(app, db)
    csrf.init_app(app)

    # Flask-Login config
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to continue."
    login_manager.login_message_category = "info"

    @login_manager.user_loader
    def load_user(user_id):
        from app.models import User

        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        from flask import redirect, url_for

        next_url = request.args.get("next") or request.referrer
        if next_url:
            return redirect(url_for("auth.login", next=next_url))
        return redirect(url_for("auth.login"))

    # a token whose account was deleted gets a 401, not a missing user
    @jwt.user_lookup_loader
    def load_api_user(jwt_header, jwt_payload):
        from app.models import User

        return db.session.get(User, int(jwt_payload["sub"]))

    # JWT token revocation check
    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(jwt_header, jwt_payload):
        # Access tokens expire naturally (15 min) and are not stored in the DB.
        # Only refresh tokens need server-side revocation checking.
        if jwt_payload.get("type") != "refresh":
            return False
        from app.models import RefreshToken

        jti = jwt_payload.get("jti")
        token = db.session.query(RefreshToken).filter_by(token_jti=jti).first()
        if token is None:
            return True  # Unknown refresh token — treat as revoked
        return token.revoked

    # Request logging
    @app.before_request
    def before_request():
        g.start_time = time.monotonic()
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            method=request.method,
            path=request.path,
        )

    # the app's pages need the consent given on the last onboarding step
    @app.before_request
    def finish_onboarding_first():
        from flask import redirect, url_for

        if (
            request.method == "GET"
            and request.blueprint in PAGES_AFTER_ONBOARDING
            and current_user.is_authenticated
            and not current_user.onboarding_done
        ):
            return redirect(url_for("onboarding.index"))

    # the api answers in json; a person gets a page that leads back into the app
    @app.errorhandler(HTTPException)
    def error_page(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": error.description}), error.code
        if error.code not in ERROR_PAGES:
            logger.warning("error_without_a_page", status=error.code)
            return error
        if error.code == 500:
            db.session.rollback()
        heading, message = ERROR_PAGES[error.code]
        return (
            render_template("error.html", heading=heading, message=message),
            error.code,
        )

    @app.after_request
    def after_request(response):
        duration_ms = None
        if hasattr(g, "start_time"):
            duration_ms = round((time.monotonic() - g.start_time) * 1000, 1)
        user_id = current_user.id if current_user.is_authenticated else None
        logger.info(
            "request",
            status=response.status_code,
            duration_ms=duration_ms,
            user_id=user_id,
        )
        if request.path == "/static/sw.js":
            # the worker lives in /static/ but has to receive pushes for every page
            response.headers["Service-Worker-Allowed"] = "/"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "geolocation=(), microphone=(), camera=(self)"
        )
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' https://unpkg.com; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
            "img-src 'self' https://storage.googleapis.com https://images.openfoodfacts.org https://images.openfoodfacts.net https://static.openfoodfacts.org data:; "
            "connect-src 'self'; "
            "font-src 'self' https://fonts.gstatic.com; "
            "frame-ancestors 'none';"
        )
        if not app.debug:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response

    # Register blueprints
    from app.main.routes import main_bp
    from app.auth.routes import auth_bp
    from app.perishables import perishables_bp
    from app.recipes.routes import recipes_bp
    from app.api.auth import api_auth_bp
    from app.api.items import api_items_bp
    from app.notifications import notifications_bp
    from app.onboarding import onboarding_bp
    from app.settings import settings_bp
    from app.photos import photos_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(perishables_bp)
    app.register_blueprint(recipes_bp)
    app.register_blueprint(api_auth_bp, url_prefix="/api/v1/auth")
    app.register_blueprint(api_items_bp, url_prefix="/api/v1")
    app.register_blueprint(notifications_bp)
    app.register_blueprint(onboarding_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(photos_bp)

    @app.context_processor
    def inject_vapid_public_key():
        return {"vapid_public_key": app.config.get("VAPID_PUBLIC_KEY", "")}

    _static_path = os.path.join(root, "static")

    @app.context_processor
    def inject_asset_url():
        from flask import url_for

        def asset(filename: str) -> str:
            """A static file's url with its change time, so browsers fetch it again after a deploy."""
            try:
                version = int(os.path.getmtime(os.path.join(_static_path, filename)))
            except OSError:
                version = 0
            return url_for("static", filename=filename, v=version)

        return {"asset": asset}

    # Start notification scheduler (skip in testing / flask db commands)
    if not app.config.get("TESTING") and os.environ.get("FLASK_RUN_MAIN") != "false":
        from app.notifications.scheduler import start_scheduler

        start_scheduler(app)

    return app


import structlog  # noqa: E402 — needed after configure_logging
