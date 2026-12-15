from fastapi import FastAPI

from prprdk_api.config import Settings


def create_app() -> FastAPI:
    settings = Settings.from_env()
    application = FastAPI(title=settings.title)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
