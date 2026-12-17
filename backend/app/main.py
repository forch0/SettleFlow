"""FastAPI application factory, middleware, error handlers, and router wiring."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response as StarletteResponse

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError, error_body
from app.core.metrics import MetricsMiddleware, metrics_response
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.exceptions.router import router as exceptions_router
from app.modules.imports.router import router as imports_router
from app.modules.organizations.router import router as organizations_router
from app.modules.periods.router import router as periods_router
from app.modules.providers.router import router as providers_router
from app.modules.reconciliation.router import router as reconciliation_router
from app.modules.reporting.router import router as reporting_router
from app.modules.users.router import router as users_router

logger = logging.getLogger("settleflow")


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Propagate or generate an X-Request-ID for every request."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> StarletteResponse:
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SettleFlow API",
        version="0.1.0",
        description=(
            "Financial reconciliation & settlement operations engine. "
            "Deterministic matching, explainable decisions, auditable outcomes."
        ),
        debug=settings.debug,
    )
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(MetricsMiddleware)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(
                exc.code,
                exc.message,
                exc.details,
                getattr(request.state, "request_id", None),
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=error_body(
                "VALIDATION_ERROR",
                "Request validation failed",
                {"errors": jsonable_encoder(exc.errors())},
                getattr(request.state, "request_id", None),
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content=error_body(
                "INTERNAL_ERROR",
                "An unexpected error occurred",
                request_id=getattr(request.state, "request_id", None),
            ),
        )

    @app.get("/healthz", tags=["meta"])
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", tags=["meta"])
    def readyz(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
        db.execute(text("SELECT 1"))
        return {"status": "ready"}

    @app.get("/metrics", tags=["meta"], include_in_schema=False)
    def metrics() -> StarletteResponse:
        return metrics_response()

    v1 = APIRouter(prefix="/api/v1")
    v1.include_router(auth_router)
    v1.include_router(organizations_router)
    v1.include_router(users_router)
    v1.include_router(audit_router)
    v1.include_router(providers_router)
    v1.include_router(imports_router)
    v1.include_router(reconciliation_router)
    v1.include_router(exceptions_router)
    v1.include_router(periods_router)
    v1.include_router(reporting_router)
    app.include_router(v1)

    return app


app = create_app()
