from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.db.models import AuthSession, Membership, User

from .conftest import PASSWORD, client, signed_in

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"


def attempt(api, email="admin@alpha.org", password=PASSWORD, **extra):
    return api.post(LOGIN, json={"email": email, "password": password, **extra})


def test_login_sets_protected_cookies(alpha):
    api = client()
    response = attempt(api, email="  ADMIN@alpha.org ")
    assert response.status_code == 200
    assert response.json()["organization_name"] == "alpha"
    session_cookie, csrf_cookie = response.headers.get_list("set-cookie")
    assert "HttpOnly" in session_cookie and "Secure" in session_cookie
    assert "samesite=strict" in session_cookie.lower()
    assert "HttpOnly" not in csrf_cookie
    assert api.get(ME).json()["user"]["roles"] == ["admin"]


def test_only_token_hashes_are_stored(alpha, db):
    api = signed_in("admin@alpha.org")
    stored = db.scalar(select(AuthSession))
    assert stored.token_hash != api.cookies["reliefops_session"]
    assert db.scalar(select(User.password_hash)).startswith("$argon2id$")


def test_wrong_password_and_unknown_email_look_the_same(alpha):
    wrong = attempt(client(), password="nope-nope-nope")
    unknown = attempt(client(), email="nobody@alpha.org")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_repeated_failures_lock_the_account(alpha):
    api = client()
    for _ in range(5):
        assert attempt(api, password="wrong-password").status_code == 401
    assert attempt(api).status_code == 401


def test_requests_without_a_valid_session_are_refused(alpha):
    api = client()
    assert api.get(ME).status_code == 401
    api.cookies.set("reliefops_session", "made-up")
    assert api.get(ME).status_code == 401


def test_expired_session_is_refused(alpha, db):
    api = signed_in("admin@alpha.org")
    db.execute(update(AuthSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert api.get(ME).status_code == 401


def test_changes_need_the_csrf_token(alpha):
    api = signed_in("admin@alpha.org")
    del api.headers["X-CSRF-Token"]
    assert api.post("/api/v1/auth/logout").status_code == 403
    api.headers["X-CSRF-Token"] = "wrong"
    assert api.post("/api/v1/auth/logout").status_code == 403
    assert api.get(ME).status_code == 200


def test_logout_ends_the_session_on_the_server(alpha):
    api = signed_in("admin@alpha.org")
    token = api.cookies["reliefops_session"]
    assert api.post("/api/v1/auth/logout").status_code == 204
    replay = client()
    replay.cookies.set("reliefops_session", token)
    assert replay.get(ME).status_code == 401


def test_member_of_two_organizations_must_choose(alpha, beta, db):
    (_, admin), (second, _) = alpha, beta
    db.add(Membership(organization_id=second.id, user_id=admin.id, roles=["coordinator"]))
    db.commit()
    api = client()
    response = attempt(api)
    assert response.status_code == 409
    assert len(response.json()["error"]["organizations"]) == 2
    chosen = attempt(api, organization_id=str(second.id))
    assert chosen.json()["user"]["roles"] == ["coordinator"]


def test_cannot_sign_in_to_someone_elses_organization(alpha, beta):
    response = attempt(client(), organization_id=str(beta[0].id))
    assert response.status_code == 403


def test_validation_errors_do_not_echo_the_password(alpha):
    secret = "s3cret-value-" * 20
    response = attempt(client(), password=secret)
    assert response.status_code == 422
    assert "s3cret" not in response.text


def test_health(alpha):
    assert client().get("/health").json() == {"status": "ok"}
    assert client().get("/health/ready").json() == {"status": "ready"}
