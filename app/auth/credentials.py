from sqlalchemy.exc import IntegrityError

from app.extensions import bcrypt, db
from app.models import User

_unknown_user_hash: str | None = None


def user_for_login(username: str, password: str) -> User | None:
    """The user these credentials belong to, or None.

    An unknown username is checked against a stand-in hash, so it takes as long to refuse
    as a wrong password and response times cannot reveal which usernames exist.
    """
    global _unknown_user_hash
    user = User.query.filter_by(username=username.strip()).first()
    if user is None and _unknown_user_hash is None:
        _unknown_user_hash = bcrypt.generate_password_hash("no account").decode()
    password_hash = user.password_hash if user else _unknown_user_hash
    password_matches = bcrypt.check_password_hash(password_hash, password)
    return user if user and password_matches else None


def create_user(username: str, password: str) -> User | None:
    """The new account, or None when the username is taken, even by a sign-up a moment earlier."""
    user = User(
        username=username.strip(),
        password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return None
    return user
