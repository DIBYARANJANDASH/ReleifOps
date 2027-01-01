"""Role-based permissions. Organization scope is enforced separately, by the repositories."""

from collections.abc import Iterable
from enum import StrEnum
from uuid import UUID

from app.domain.enums import Role


class Permission(StrEnum):
    SUBMIT_REPORT = "submit_report"
    VIEW_OWN_REPORTS = "view_own_reports"
    VIEW_ALL_REPORTS = "view_all_reports"
    VIEW_INCIDENTS = "view_incidents"
    REVIEW_REPORT = "review_report"
    VERIFY_INCIDENT = "verify_incident"
    EDIT_INVENTORY = "edit_inventory"
    CREATE_ALLOCATION = "create_allocation"
    DECIDE_ALLOCATION = "decide_allocation"
    DECIDE_SITUATION_REPORT = "decide_situation_report"
    MANAGE_USERS = "manage_users"


P = Permission
_EVERYONE = {P.SUBMIT_REPORT, P.VIEW_OWN_REPORTS}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.VOLUNTEER: frozenset(_EVERYONE),
    Role.FIELD_RESPONDER: frozenset(_EVERYONE),
    Role.COORDINATOR: frozenset(
        _EVERYONE
        | {
            P.VIEW_ALL_REPORTS,
            P.VIEW_INCIDENTS,
            P.REVIEW_REPORT,
            P.VERIFY_INCIDENT,
            P.CREATE_ALLOCATION,
            P.DECIDE_SITUATION_REPORT,
        }
    ),
    Role.RESOURCE_MANAGER: frozenset(
        _EVERYONE
        | {P.VIEW_INCIDENTS, P.EDIT_INVENTORY, P.CREATE_ALLOCATION, P.DECIDE_ALLOCATION}
    ),
    # Admin manages accounts and can read; it grants no approval rights.
    Role.ADMIN: frozenset(_EVERYONE | {P.VIEW_ALL_REPORTS, P.VIEW_INCIDENTS, P.MANAGE_USERS}),
}


def has_permission(roles: Iterable[Role], permission: Permission) -> bool:
    return any(permission in ROLE_PERMISSIONS[role] for role in roles)


def can_view_report(roles: Iterable[Role], user_id: UUID, reporter_id: UUID) -> bool:
    held = tuple(roles)
    if has_permission(held, P.VIEW_ALL_REPORTS):
        return True
    return user_id == reporter_id and has_permission(held, P.VIEW_OWN_REPORTS)
