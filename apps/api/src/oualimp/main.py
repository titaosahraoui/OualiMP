import logging

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from oualimp.bodylimit import BodyLimitMiddleware
from oualimp.config import Settings, get_settings
from oualimp.db import get_db, get_sessionmaker
from oualimp.errors import DomainError
from oualimp.logs import RequestContextMiddleware, configure_logging
from oualimp.origincheck import OriginCheckMiddleware
from oualimp.ratelimit import RateLimitMiddleware, RateLimits

from oualimp.modules.accounts import router as accounts_router
from oualimp.modules.audit import audit_router
from oualimp.modules.cashdesk import router as cashdesk_router
from oualimp.modules.concrete import router as concrete_router
from oualimp.modules.customers import router as customers_router
from oualimp.modules.fleet import router as fleet_router
from oualimp.modules.geo import router as geo_router
from oualimp.modules.dashboard import router as dashboard_router
from oualimp.modules.gate import router as gate_router
from oualimp.modules.identity import Role, admin_router, auth_router, require_roles
from oualimp.modules.notifications import install as install_notifications
from oualimp.modules.notifications import router as notifications_router
from oualimp.modules.pricing import router as pricing_router

logger = logging.getLogger("oualimp.health")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    serve_docs = settings.api_docs
    app = FastAPI(
        title="OualiMP API",
        version="0.1.0",
        docs_url="/docs" if serve_docs else None,
        redoc_url="/redoc" if serve_docs else None,
        openapi_url="/openapi.json" if serve_docs else None,
    )
    app.state.settings = settings
    configure_logging(settings.log_level)
    install_notifications(get_sessionmaker())  # Web Push after commit on the request sessions (ADR 0005)
    # Added before the request-context middleware, so it runs inside it and refusals are logged with an ID.
    limits = RateLimits(
        login=settings.rate_limit_login_per_minute,
        reads=settings.rate_limit_reads_per_minute,
        writes=settings.rate_limit_writes_per_minute,
    )
    # Issue #91; runs after the rate limit.
    app.add_middleware(OriginCheckMiddleware, allowed_origins=settings.allowed_origins)
    app.add_middleware(RateLimitMiddleware, limits=limits)
    # Outside the rate limit, so an oversize body is refused without spending anyone's budget.
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(RequestContextMiddleware)

    # Errors are always {"detail": "<snake_case_code>"}; French text lives in the web app.
    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "invalid_request"}, status_code=422)

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, e: DomainError) -> JSONResponse:
        return JSONResponse({"detail": e.code}, status_code=e.status)

    api = APIRouter(prefix="/api")

    @api.get("/health/live")
    def health_live() -> dict[str, str]:
        """The process answers (no database access)."""
        return {"status": "ok"}

    @api.get("/health", responses={503: {"description": "database_unavailable"}})
    def health(db: Session = Depends(get_db)) -> dict[str, str]:
        """Ready to serve: the database answers, as the role the application connects with."""
        try:
            db.execute(text("select 1"))
        except SQLAlchemyError:
            logger.exception("database_unavailable")
            raise HTTPException(503, "database_unavailable") from None
        return {"status": "ok"}

    api.include_router(auth_router)
    api.include_router(admin_router)
    api.include_router(customers_router)
    api.include_router(accounts_router)
    api.include_router(cashdesk_router)
    api.include_router(pricing_router)
    api.include_router(concrete_router)
    api.include_router(gate_router)
    api.include_router(dashboard_router)
    api.include_router(fleet_router)
    api.include_router(geo_router)
    api.include_router(notifications_router)
    # audit has no dependency on identity, so its admin-only guard is applied here.
    api.include_router(audit_router, prefix="/admin", dependencies=[Depends(require_roles(Role.ADMIN))])
    app.include_router(api)
    return app
