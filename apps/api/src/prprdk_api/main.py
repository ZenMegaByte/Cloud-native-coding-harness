import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker

from prprdk_api.config import Settings
from prprdk_api.control import router as control_router
from prprdk_api.control import users_from_env
from prprdk_api.database import create_database_engine
from prprdk_api.tasks import router as task_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    database_url = settings.database_url

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        engine = create_database_engine(database_url) if database_url else None
        application.state.session_factory = sessionmaker(engine) if engine else None
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    application = FastAPI(title=settings.title, lifespan=lifespan)
    application.state.control_users = users_from_env()
    application.include_router(control_router)
    if not application.state.control_users:
        application.include_router(task_router)

    @application.middleware("http")
    async def protect_private_data(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    if directory := os.getenv("PRPRDK_FRONTEND_DIST"):
        application.mount("/", StaticFiles(directory=directory, html=True))
    return application


app = create_app()
