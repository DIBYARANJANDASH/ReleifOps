from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.api.ratelimit import RateLimiter
from app.config import Settings, get_settings
from app.db.session import session_factory
from app.services import auth
from app.services.principal import Principal

SESSION_COOKIE = "reliefops_session"
CSRF_COOKIE = "reliefops_csrf"
CSRF_HEADER = "X-CSRF-Token"


def get_db() -> Iterator[Session]:
    with session_factory()() as db:
        yield db


Db = Annotated[Session, Depends(get_db)]
Config = Annotated[Settings, Depends(get_settings)]


def get_principal(request: Request, db: Db) -> Principal:
    return auth.authenticate(
        db,
        request.cookies.get(SESSION_COOKIE),
        request.headers.get(CSRF_HEADER),
        changes_data=request.method not in ("GET", "HEAD", "OPTIONS"),
    )


Actor = Annotated[Principal, Depends(get_principal)]


def limit_submissions(request: Request, actor: Actor, settings: Config) -> None:
    limiter: RateLimiter = request.app.state.limiter
    limiter.check(f"submit:{actor.user_id}", settings.submissions_per_hour, 3600)
