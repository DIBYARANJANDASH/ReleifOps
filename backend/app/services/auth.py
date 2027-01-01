"""Password login with server-side sessions. Only hashes of tokens are stored."""

import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import AuthSession, Membership, Organization, User
from app.domain.enums import Role
from app.schemas.identity import LoginRequest, PasswordChange
from app.services import audit
from app.services.errors import Conflict, Forbidden, NotAuthenticated
from app.services.principal import Principal

log = logging.getLogger(__name__)
hasher = PasswordHasher()
# Verified when the account does not exist, so timing does not reveal which emails do.
_DUMMY_HASH = hasher.hash(secrets.token_hex(16))
_REFUSED = "Email or password is incorrect, or the account is temporarily locked."


@dataclass(frozen=True)
class IssuedSession:
    token: str
    csrf_token: str
    principal: Principal


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _password_matches(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (Argon2Error, InvalidHashError):
        return False


def login(db: Session, request: LoginRequest, settings: Settings) -> IssuedSession:
    now = datetime.now(UTC)
    # The row lock stops parallel guesses from slipping past the failure counter.
    user = db.scalar(select(User).where(User.email == request.email).with_for_update())
    locked = user is not None and user.locked_until is not None and user.locked_until > now
    matches = _password_matches(user.password_hash if user else _DUMMY_HASH, request.password)

    if user is None or locked or not matches:
        if user is not None and not locked:
            user.failed_logins += 1
            if user.failed_logins >= settings.max_failed_logins:
                user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
                user.failed_logins = 0
                log.warning("account locked user_id=%s", user.id)
        db.commit()  # keep the counter even though the request fails
        raise NotAuthenticated(_REFUSED)

    user.failed_logins, user.locked_until = 0, None
    memberships = db.execute(
        select(Membership, Organization.name)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(Membership.user_id == user.id, Membership.active)
        .order_by(Organization.name)
    ).all()
    if request.organization_id is not None:
        memberships = [m for m in memberships if m[0].organization_id == request.organization_id]
    if not memberships:
        raise Forbidden("This account has no active membership.")
    if len(memberships) > 1:
        raise Conflict(
            "Choose an organization.",
            organizations=[{"id": str(m.organization_id), "name": n} for m, n in memberships],
        )
    membership = memberships[0][0]

    db.execute(
        delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at <= now)
    )
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    session = AuthSession(
        organization_id=membership.organization_id,
        user_id=user.id,
        token_hash=_digest(token),
        csrf_hash=_digest(csrf),
        expires_at=now + timedelta(hours=settings.session_hours),
    )
    db.add(session)
    db.commit()
    return IssuedSession(token, csrf, _principal(session, membership))


def _principal(session: AuthSession, membership: Membership) -> Principal:
    return Principal(
        user_id=session.user_id,
        organization_id=session.organization_id,
        roles=frozenset(Role(r) for r in membership.roles),
        session_id=session.id,
    )


def authenticate(db: Session, token: str | None, csrf_token: str | None,
                 *, changes_data: bool) -> Principal:
    """Roles are read on every request, so revoking them takes effect at once."""
    row = None
    if token:
        row = db.execute(
            select(AuthSession, Membership)
            .join(
                Membership,
                (Membership.organization_id == AuthSession.organization_id)
                & (Membership.user_id == AuthSession.user_id),
            )
            .where(
                AuthSession.token_hash == _digest(token),
                AuthSession.expires_at > datetime.now(UTC),
                Membership.active,
            )
        ).first()
    if row is None:
        raise NotAuthenticated("Sign in to continue.")
    session, membership = row
    if changes_data and not (
        csrf_token and hmac.compare_digest(_digest(csrf_token), session.csrf_hash)
    ):
        raise Forbidden("Missing or invalid CSRF token.")
    return _principal(session, membership)


def logout(db: Session, principal: Principal) -> None:
    db.execute(delete(AuthSession).where(AuthSession.id == principal.session_id))
    db.commit()


def change_password(db: Session, principal: Principal, data: PasswordChange) -> None:
    user = db.get_one(User, principal.user_id, with_for_update=True)
    if not _password_matches(user.password_hash, data.current_password):
        raise Forbidden("The current password is incorrect.")
    user.password_hash = hasher.hash(data.new_password)
    # Anyone else holding a session for this account is signed out.
    db.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.id != principal.session_id
        )
    )
    audit.record(
        db,
        organization_id=principal.organization_id,
        actor_id=user.id,
        action="user.password_changed",
        target_type="user",
        target_id=user.id,
        previous_state=None,
        new_state="password changed",
        reason="Changed by the user",
    )
    db.commit()
