"""Routing providers. Neither knows whether a road is actually passable."""

from datetime import UTC, datetime
from typing import Protocol

import httpx

from app.domain.duplicates import distance_m
from app.schemas.logistics import Route, RouteRequest, RouteResult


class RoutingError(Exception):
    pass


class Router(Protocol):
    def route(self, request: RouteRequest) -> RouteResult: ...


class StraightLine:
    def route(self, request: RouteRequest) -> RouteResult:
        return RouteResult(
            routes=[Route(distance_m=distance_m(request.origin, request.destination))],
            provider="straight-line estimate",
            retrieved_at=datetime.now(UTC),
            estimated=True,
        )


class Osrm:
    def __init__(
        self, base_url: str, timeout: float = 10, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._base = base_url.rstrip("/")
        self._timeout, self._transport = timeout, transport

    def route(self, request: RouteRequest) -> RouteResult:
        a, b = request.origin, request.destination
        url = (
            f"{self._base}/route/v1/driving/"
            f"{a.longitude},{a.latitude};{b.longitude},{b.latitude}"
        )
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.get(url, params={"alternatives": "true", "overview": "false"})
            response.raise_for_status()
            routes = [
                Route(distance_m=r["distance"], duration_s=r["duration"])
                for r in response.json()["routes"]
            ]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise RoutingError(type(error).__name__) from error
        if not routes:
            raise RoutingError("no route found")
        return RouteResult(
            routes=routes, provider="OSRM", retrieved_at=datetime.now(UTC), estimated=False
        )
