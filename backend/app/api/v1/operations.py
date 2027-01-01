from typing import Annotated

from fastapi import APIRouter, Depends

from app.agents.logistics import find_routes
from app.api.deps import Actor, Config, Db
from app.db.models import Incident, Resource
from app.db.scope import get_scoped
from app.domain.permissions import Permission
from app.providers.routing import Osrm, Router, StraightLine
from app.schemas.logistics import RouteQuery, RouteRequest, RouteResult
from app.schemas.overview import Overview
from app.services import overview
from app.services.errors import Conflict
from app.services.resources import location_of

router = APIRouter()


def get_router(settings: Config) -> Router:
    return Osrm(settings.osrm_url) if settings.osrm_url else StraightLine()


@router.get("/overview", tags=["overview"])
def get_overview(actor: Actor, db: Db) -> Overview:
    return overview.overview(db, actor)


@router.post("/logistics/routes", tags=["logistics"])
def routes(
    body: RouteQuery, actor: Actor, db: Db, provider: Annotated[Router, Depends(get_router)]
) -> RouteResult:
    actor.require(Permission.VIEW_INCIDENTS)
    origin = location_of(get_scoped(db, Resource, actor.organization_id, body.resource_id))
    destination = location_of(get_scoped(db, Incident, actor.organization_id, body.incident_id))
    if origin is None or destination is None:
        raise Conflict("The depot or the incident has no location.")
    db.commit()  # no transaction is held open while a provider answers
    return find_routes(RouteRequest(origin=origin, destination=destination), provider)
