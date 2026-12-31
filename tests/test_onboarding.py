from app.models import User


def test_onboarding_cannot_be_finished_without_consent(auth_client, db, user):
    live = db.session.get(User, user.id)
    live.onboarding_done = False
    db.session.commit()

    auth_client.post("/onboarding/skip")
    auth_client.post("/onboarding", data={"location": "SG", "consent": "false"})

    db.session.expire_all()
    assert db.session.get(User, user.id).onboarding_done is False


def test_onboarding_shows_no_menus_to_leave_by(auth_client, db, user):
    live = db.session.get(User, user.id)
    live.onboarding_done = False
    db.session.commit()

    page = auth_client.get("/onboarding").get_data(as_text=True)
    assert 'class="tabbar"' not in page
    assert "Log out" not in page


def test_a_user_who_has_not_finished_onboarding_is_sent_back_to_it(
    auth_client, db, user
):
    live = db.session.get(User, user.id)
    live.onboarding_done = False
    db.session.commit()

    for page in ("/dashboard", "/items/add", "/recipes"):
        response = auth_client.get(page)
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/onboarding")
    assert auth_client.get("/settings").status_code == 200
