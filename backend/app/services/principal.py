from dataclasses import dataclass
from uuid import UUID

from app.domain.enums import Role
from app.domain.permissions import Permission, has_permission
from app.services.errors import Forbidden


@dataclass(frozen=True)
class Principal:
    """The signed-in person, acting in one organization."""

    user_id: UUID
    organization_id: UUID
    roles: frozenset[Role]
    session_id: UUID

    def require(self, permission: Permission) -> None:
        if not has_permission(self.roles, permission):
            raise Forbidden("You do not have permission to do this.")
