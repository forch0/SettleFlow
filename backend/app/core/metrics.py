"""Prometheus instrumentation — request counts and latency histograms.

Labels use the matched route *template* (``/api/v1/periods/{period_id}``),
never the raw path, so per-resource IDs can't explode cardinality.
"""

import time

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

REQUEST_COUNT = Counter(
    "settleflow_http_requests_total",
    "HTTP requests by method, route template and status code",
    ("method", "route", "status"),
)
REQUEST_LATENCY = Histogram(
    "settleflow_http_request_duration_seconds",
    "HTTP request latency by method and route template",
    ("method", "route"),
    buckets=(0.005, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

_SKIP_PATHS = frozenset({"/metrics", "/healthz", "/readyz"})


def _route_template(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else "unmatched"


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.url.path in _SKIP_PATHS:
            return await call_next(request)
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - start
        route = _route_template(request)
        REQUEST_COUNT.labels(
            method=request.method,
            route=route,
            status=str(response.status_code),
        ).inc()
        REQUEST_LATENCY.labels(method=request.method, route=route).observe(
            elapsed
        )
        return response


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
