import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.domain.enums import Role

from .conftest import PASSWORD, client, signed_in

USERS = "/api/v1/admin/users"
AUDIT = "/api/v1/admin/audit-events"


def add(api, email, *roles):
    return api.post(
        USERS,
        json={
            "email": email,
            "display_name": "Person",
            "password": PASSWORD,
            "roles": list(roles),
            "reason": "joined the team",
        },
    )


def test_admin_creates_and_lists_only_their_organization(alpha, beta):
    api = signed_in("admin@alpha.org")
    assert add(api, "coord@alpha.org", Role.COORDINATOR).status_code == 201
    emails = [u["email"] for u in api.get(USERS).json()]
    assert emails == ["admin@alpha.org", "coord@alpha.org"]


@pytest.mark.parametrize("role", [r for r in Role if r is not Role.ADMIN])
def test_other_roles_cannot_administer(alpha, role):
    add(signed_in("admin@alpha.org"), "person@alpha.org", role)
    api = signed_in("person@alpha.org")
    assert api.get(USERS).status_code == 403
    assert api.get(AUDIT).status_code == 403
    assert add(api, "sneaky@alpha.org", "admin").status_code == 403


def test_anonymous_cannot_administer(alpha):
    assert client().get(USERS).status_code == 401


def test_another_organizations_user_looks_missing(alpha, beta):
    api = signed_in("admin@alpha.org")
    outsider = beta[1]
    response = api.patch(f"{USERS}/{outsider.id}", json={"active": False, "reason": "attack"})
    assert response.status_code == 404
    assert signed_in("admin@beta.org").get("/api/v1/auth/me").status_code == 200


def test_duplicate_email_is_refused(alpha, beta):
    api = signed_in("admin@alpha.org")
    assert add(api, "admin@beta.org", "volunteer").status_code == 409


def test_role_change_applies_to_an_open_session(alpha):
    api = signed_in("admin@alpha.org")
    person = add(api, "p@alpha.org", "admin").json()
    other = signed_in("p@alpha.org")
    assert other.get(USERS).status_code == 200
    api.patch(f"{USERS}/{person['id']}", json={"roles": ["volunteer"], "reason": "moved teams"})
    assert other.get(USERS).status_code == 403


def test_deactivation_ends_access(alpha):
    api = signed_in("admin@alpha.org")
    person = add(api, "p@alpha.org", "volunteer").json()
    other = signed_in("p@alpha.org")
    api.patch(f"{USERS}/{person['id']}", json={"active": False, "reason": "left"})
    assert other.get("/api/v1/auth/me").status_code == 401
    login = client().post(
        "/api/v1/auth/login", json={"email": "p@alpha.org", "password": PASSWORD}
    )
    assert login.status_code == 403


def test_last_admin_cannot_be_removed(alpha):
    api = signed_in("admin@alpha.org")
    response = api.patch(f"{USERS}/{alpha[1].id}", json={"active": False, "reason": "oops"})
    assert response.status_code == 409
    assert api.get(USERS).status_code == 200


def test_changes_are_audited_per_organization(alpha, beta):
    api = signed_in("admin@alpha.org")
    person = add(api, "p@alpha.org", "volunteer").json()
    api.patch(f"{USERS}/{person['id']}", json={"roles": ["coordinator"], "reason": "promoted"})
    events = api.get(AUDIT).json()
    assert [e["action"] for e in events] == [
        "user.updated",
        "user.created",
        "organization.created",
    ]
    latest = events[0]
    assert latest["actor_id"] == str(alpha[1].id)
    assert "volunteer" in latest["previous_state"] and "coordinator" in latest["new_state"]
    assert latest["reason"] == "promoted" and latest["occurred_at"]
    assert len(signed_in("admin@beta.org").get(AUDIT).json()) == 1


def test_a_reason_is_required(alpha):
    api = signed_in("admin@alpha.org")
    response = api.patch(f"{USERS}/{alpha[1].id}", json={"roles": ["admin"]})
    assert response.status_code == 422


@pytest.mark.parametrize(
    "statement", ["UPDATE audit_events SET reason = 'x'", "DELETE FROM audit_events"]
)
def test_audit_entries_cannot_be_changed(alpha, db, statement):
    with pytest.raises(DBAPIError, match="append only"):
        db.execute(text(statement))
