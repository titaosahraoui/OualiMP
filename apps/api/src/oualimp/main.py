from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from oualimp.config import Settings, get_settings
from oualimp.logs import RequestContextMiddleware, configure_logging

from oualimp.modules.accounts import router as accounts_router
from oualimp.modules.audit import audit_router
from oualimp.modules.cashdesk import router as cashdesk_router
from oualimp.modules.concrete import router as concrete_router
from oualimp.modules.customers import router as customers_router
from oualimp.modules.dashboard import router as dashboard_router
from oualimp.modules.gate import router as gate_router
from oualimp.modules.identity import Role, admin_router, auth_router, require_roles
from oualimp.modules.pricing import router as pricing_router


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="OualiMP API", version="0.1.0")
    app.state.settings = settings or get_settings()
    configure_logging(app.state.settings.log_level)
    app.add_middleware(RequestContextMiddleware)

    # Errors are always {"detail": "<snake_case_code>"}; French text lives in the web app.
    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "invalid_request"}, status_code=422)

    api = APIRouter(prefix="/api")

    @api.get("/health")
    def health() -> dict[str, str]:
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
    # audit has no dependency on identity, so its admin-only guard is applied here.
    api.include_router(audit_router, prefix="/admin", dependencies=[Depends(require_roles(Role.ADMIN))])
    app.include_router(api)
    return app
