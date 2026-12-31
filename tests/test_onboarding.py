from app.models import User


def test_onboarding_cannot_be_finished_without_consent(auth_client, db, user):
    live = db.session.get(User, user.id)
    live.onboarding_done = False
    db.session.commit()

    auth_client.post("/onboarding/skip")
    auth_client.post("/onboarding", data={"location": "SG", "consent": "false"})

    db.session.expire_all()
    assert db.session.get(User, user.id).onboarding_done is False
