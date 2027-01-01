from fastapi import APIRouter, Response

from app.api.deps import CSRF_COOKIE, SESSION_COOKIE, Actor, Config, Db
from app.db.models import Organization
from app.schemas.identity import LoginRequest, Me
from app.services import auth, users
from app.services.principal import Principal

router = APIRouter(prefix="/auth", tags=["auth"])


def _me(db: Db, principal: Principal) -> Me:
    organization = db.get_one(Organization, principal.organization_id)
    return Me(
        user=users.get_user(db, principal.organization_id, principal.user_id),
        organization_id=organization.id,
        organization_name=organization.name,
    )


@router.post("/login")
def login(body: LoginRequest, response: Response, db: Db, settings: Config) -> Me:
    issued = auth.login(db, body, settings)
    max_age = settings.session_hours * 3600
    # The CSRF cookie is readable by our pages so they can echo it in a header.
    for name, value, http_only in (
        (SESSION_COOKIE, issued.token, True),
        (CSRF_COOKIE, issued.csrf_token, False),
    ):
        response.set_cookie(
            name,
            value,
            max_age=max_age,
            httponly=http_only,
            secure=settings.cookie_secure,
            samesite="strict",
        )
    return _me(db, issued.principal)


@router.post("/logout", status_code=204)
def logout(actor: Actor, db: Db, response: Response) -> None:
    auth.logout(db, actor)
    response.delete_cookie(SESSION_COOKIE)
    response.delete_cookie(CSRF_COOKIE)


@router.get("/me")
def me(actor: Actor, db: Db) -> Me:
    return _me(db, actor)
