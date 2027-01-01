from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints, field_validator

from app.domain.enums import Role
from app.schemas.common import Contract
from app.schemas.decisions import Reason

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
# Passwords are taken exactly as typed.
NewPassword = Annotated[str, StringConstraints(strip_whitespace=False, min_length=12,
                                               max_length=128)]
Password = Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=128)]
Name = Annotated[str, Field(min_length=1, max_length=200)]


def _unique_roles(roles: list[Role]) -> list[Role]:
    return sorted(set(roles))


class LoginRequest(Contract):
    email: Email
    password: Password
    organization_id: UUID | None = None


class NewUser(Contract):
    email: Email
    display_name: Name
    password: NewPassword
    roles: list[Role] = Field(min_length=1)
    reason: str = Reason

    _roles = field_validator("roles")(_unique_roles)


class UserUpdate(Contract):
    roles: list[Role] | None = Field(default=None, min_length=1)
    active: bool | None = None
    password: NewPassword | None = None  # an admin reset
    reason: str = Reason

    @field_validator("roles")
    @classmethod
    def unique(cls, roles: list[Role] | None) -> list[Role] | None:
        return None if roles is None else _unique_roles(roles)


class UserView(Contract):
    id: UUID
    email: str
    display_name: str
    roles: list[Role]
    active: bool


class Me(Contract):
    user: UserView
    organization_id: UUID
    organization_name: str


class AuditView(Contract):
    id: UUID
    actor_id: UUID
    action: str
    target_type: str
    target_id: UUID
    occurred_at: AwareDatetime
    previous_state: str | None
    new_state: str
    reason: str


class PasswordChange(Contract):
    current_password: Password
    new_password: NewPassword
