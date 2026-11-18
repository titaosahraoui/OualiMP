from fastapi import APIRouter, FastAPI


def create_app() -> FastAPI:
    app = FastAPI(title="OualiMP API", version="0.1.0")

    api = APIRouter(prefix="/api")

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(api)
    return app
