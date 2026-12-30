import json
from urllib.parse import urlparse

from flask import (
    current_app,
    jsonify,
    request,
)
from flask_login import current_user, login_required
from pywebpush import WebPushException, webpush

from app.extensions import db
from app.logging_config import get_logger
from app.notifications import notifications_bp

logger = get_logger(__name__)

# the push service answers these when the browser's subscription no longer exists
_SUBSCRIPTION_GONE = {404, 410}

# the push services browsers use: chrome and its relatives, firefox, safari, windows
PUSH_SERVICE_DOMAINS = (
    "googleapis.com",
    "push.services.mozilla.com",
    "push.apple.com",
    "notify.windows.com",
)


def push_subscription(data) -> dict | None:
    """The endpoint and keys of a browser push subscription, or None when it is not one."""
    if not isinstance(data, dict) or not isinstance(data.get("keys"), dict):
        return None
    endpoint, keys = data.get("endpoint"), data["keys"]
    if not isinstance(endpoint, str):
        return None
    address = urlparse(endpoint)
    host = address.hostname or ""
    if address.scheme != "https" or not any(
        host == domain or host.endswith("." + domain) for domain in PUSH_SERVICE_DOMAINS
    ):
        return None
    if not all(isinstance(keys.get(name), str) for name in ("p256dh", "auth")):
        return None
    return {
        "endpoint": endpoint,
        "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]},
    }


@notifications_bp.route("/notifications/subscribe", methods=["POST"])
@login_required
def subscribe():
    data = request.get_json(silent=True) or {}
    subscription = push_subscription(data.get("subscription"))
    if subscription is None:
        logger.warning("push_subscription_refused", user_id=current_user.id)
        return jsonify({"error": "a browser push subscription is required"}), 400
    current_user.push_subscription = json.dumps(subscription)
    current_user.notifications_enabled = True
    db.session.commit()
    return jsonify({"ok": True})


@notifications_bp.route("/notifications/subscribe", methods=["DELETE"])
@login_required
def unsubscribe():
    current_user.push_subscription = None
    current_user.notifications_enabled = False
    db.session.commit()
    return jsonify({"ok": True})


def send_push_notification(user, title, body, url="/"):
    """Send a Web Push notification to a user. Returns True on success."""
    if not user.push_subscription or not user.notifications_enabled:
        return False
    subscription = push_subscription(json.loads(user.push_subscription))
    if subscription is None:
        logger.warning("push_subscription_refused", user_id=user.id)
        return False
    try:
        webpush(
            subscription_info=subscription,
            data=json.dumps({"title": title, "body": body, "url": url}),
            vapid_private_key=current_app.config["VAPID_PRIVATE_KEY"],
            vapid_claims={
                "sub": f"mailto:{current_app.config['VAPID_CLAIMS_EMAIL']}",
            },
        )
        return True
    except WebPushException as error:
        status = getattr(error.response, "status_code", None)
        logger.warning("push_failed", user_id=user.id, status=status)
        if status in _SUBSCRIPTION_GONE:
            # the next page visit saves a fresh subscription; see push-state in base.html
            user.push_subscription = None
            db.session.commit()
        return False
