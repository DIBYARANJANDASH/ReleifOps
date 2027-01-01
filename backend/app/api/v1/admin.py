from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import Actor, Db
from app.schemas.identity import AuditView, NewUser, UserUpdate, UserView
from app.services import users

router = APIRouter(prefix="/admin", tags=["administration"])

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/users")
def list_users(actor: Actor, db: Db, limit: Limit = 50, offset: Offset = 0) -> list[UserView]:
    return users.list_users(db, actor, limit, offset)


@router.post("/users", status_code=201)
def create_user(body: NewUser, actor: Actor, db: Db) -> UserView:
    return users.create_user(db, actor, body)


@router.patch("/users/{user_id}")
def update_user(user_id: UUID, body: UserUpdate, actor: Actor, db: Db) -> UserView:
    return users.update_user(db, actor, user_id, body)


@router.get("/audit-events")
def audit_events(actor: Actor, db: Db, limit: Limit = 50, offset: Offset = 0) -> list[AuditView]:
    rows = users.list_audit_events(db, actor, limit, offset)
    return [AuditView.model_validate(row, from_attributes=True) for row in rows]
