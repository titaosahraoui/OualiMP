from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from oualimp.config import Settings, get_settings
from oualimp.modules.identity import admin_router, auth_router


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="OualiMP API", version="0.1.0")
    app.state.settings = settings or get_settings()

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
    app.include_router(api)
    return app
