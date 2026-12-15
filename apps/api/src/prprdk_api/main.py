from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from prprdk_api.config import Settings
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
    application.include_router(task_router)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
