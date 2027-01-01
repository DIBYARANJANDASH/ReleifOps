"""Logistics Assistant: route options on request. It moves nothing.

Tools: one routing provider, which receives the two coordinates and nothing else.
"""

import logging

from app.providers.routing import Router, RoutingError, StraightLine
from app.schemas.logistics import RouteRequest, RouteResult

log = logging.getLogger(__name__)


def find_routes(request: RouteRequest, router: Router) -> RouteResult:
    try:
        return router.route(request)
    except RoutingError as error:
        log.warning("routing failed, using an estimate error=%s", error)
        fallback = StraightLine().route(request)
        return fallback.model_copy(
            update={"provider": "straight-line estimate (routing provider unavailable)"}
        )
