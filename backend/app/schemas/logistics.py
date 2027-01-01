from uuid import UUID

from pydantic import AwareDatetime, Field

from app.schemas.common import Contract, GeoPoint


class RouteRequest(Contract):
    origin: GeoPoint
    destination: GeoPoint


class Route(Contract):
    distance_m: float = Field(ge=0)
    duration_s: float | None = Field(default=None, ge=0)
    geometry: list[GeoPoint] = []


class RouteResult(Contract):
    routes: list[Route]
    provider: str
    retrieved_at: AwareDatetime
    estimated: bool
    disclaimer: str = "Route data does not guarantee that a road is passable or safe."


class RouteQuery(Contract):
    """Records, not coordinates: a caller cannot use this to probe arbitrary places."""

    resource_id: UUID
    incident_id: UUID
