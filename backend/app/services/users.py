"""Organization and user administration."""

import json
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import any_, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, AuthSession, Membership, Organization, User
from app.db.scope import scoped
from app.domain.enums import Role
from app.domain.permissions import Permission
from app.schemas.identity import NewUser, UserUpdate, UserView
from app.services import audit
from app.services.auth import hasher
from app.services.errors import Conflict, NotFound
from app.services.principal import Principal


def _view(user: User, membership: Membership) -> UserView:
    return UserView(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        roles=[Role(r) for r in membership.roles],
        active=membership.active,
    )


def _state(membership: Membership) -> str:
    return json.dumps({"roles": sorted(membership.roles), "active": membership.active})


def _add_member(db: Session, organization_id: UUID, data: NewUser) -> tuple[User, Membership]:
    # Joining an existing account to a second organization needs that person's consent,
    # which this version cannot collect, so the email must be new.
    taken = Conflict("That email address is already in use.")
    if db.scalar(select(User.id).where(User.email == data.email)):
        raise taken
    user = User(
        email=data.email,
        display_name=data.display_name,
        password_hash=hasher.hash(data.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise taken from error
    membership = Membership(
        organization_id=organization_id,
        user_id=user.id,
        roles=[r.value for r in data.roles],
        active=True,
    )
    db.add(membership)
    db.flush()
    return user, membership


def create_organization(db: Session, name: str, admin: NewUser) -> tuple[Organization, UserView]:
    """First-time setup, run from the command line. There is no public sign-up."""
    organization = Organization(name=name)
    db.add(organization)
    db.flush()
    user, membership = _add_member(db, organization.id, admin)
    audit.record(
        db,
        organization_id=organization.id,
        actor_id=user.id,
        action="organization.created",
        target_type="organization",
        target_id=organization.id,
        previous_state=None,
        new_state=name,
        reason=admin.reason,
    )
    db.commit()
    return organization, _view(user, membership)


def create_user(db: Session, actor: Principal, data: NewUser) -> UserView:
    actor.require(Permission.MANAGE_USERS)
    user, membership = _add_member(db, actor.organization_id, data)
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action="user.created",
        target_type="user",
        target_id=user.id,
        previous_state=None,
        new_state=_state(membership),
        reason=data.reason,
    )
    db.commit()
    return _view(user, membership)


def _members(organization_id: UUID):  # type: ignore[no-untyped-def]
    return (
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == organization_id)
    )


def get_user(db: Session, organization_id: UUID, user_id: UUID) -> UserView:
    row = db.execute(_members(organization_id).where(User.id == user_id)).first()
    if row is None:
        raise NotFound("Not found.")
    return _view(*row)


def list_users(db: Session, actor: Principal, limit: int, offset: int) -> list[UserView]:
    actor.require(Permission.MANAGE_USERS)
    rows = db.execute(
        _members(actor.organization_id).order_by(User.email).limit(limit).offset(offset)
    )
    return [_view(user, membership) for user, membership in rows]


def update_user(db: Session, actor: Principal, user_id: UUID, data: UserUpdate) -> UserView:
    actor.require(Permission.MANAGE_USERS)
    # Serializes admin changes, so two admins cannot remove each other at the same moment.
    db.execute(
        select(Organization.id).where(Organization.id == actor.organization_id).with_for_update()
    )
    row = db.execute(_members(actor.organization_id).where(User.id == user_id)).first()
    if row is None:
        raise NotFound("Not found.")
    user, membership = row
    before = _state(membership)
    if data.password is not None:
        elsewhere = db.scalar(
            select(Membership.id).where(
                Membership.user_id == user_id,
                Membership.organization_id != actor.organization_id,
            )
        )
        if elsewhere:
            # Resetting it would hand this admin the person's other organization.
            raise Conflict("This account belongs to another organization too.")
        user.password_hash = hasher.hash(data.password)
        user.failed_logins, user.locked_until = 0, None
    if data.roles is not None:
        membership.roles = [r.value for r in data.roles]
    if data.active is not None:
        membership.active = data.active
    db.flush()

    admins = db.scalar(
        select(func.count())
        .select_from(Membership)
        .where(
            Membership.organization_id == actor.organization_id,
            Membership.active,
            any_(Membership.roles) == Role.ADMIN.value,
        )
    )
    if not admins:
        db.rollback()
        raise Conflict("An organization needs at least one active admin.")
    if not membership.active or data.password is not None:
        db.execute(
            delete(AuthSession).where(
                AuthSession.organization_id == actor.organization_id,
                AuthSession.user_id == user_id,
            )
        )
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action="user.updated",
        target_type="user",
        target_id=user_id,
        previous_state=before,
        new_state=_state(membership) + (" password reset" if data.password else ""),
        reason=data.reason,
    )
    db.commit()
    return _view(user, membership)


def list_audit_events(
    db: Session, actor: Principal, limit: int, offset: int
) -> Sequence[AuditEvent]:
    actor.require(Permission.MANAGE_USERS)
    return db.scalars(
        scoped(AuditEvent, actor.organization_id)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id)
        .limit(limit)
        .offset(offset)
    ).all()
