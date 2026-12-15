import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    title: str = "PRPRDK API"
    database_url: str | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            title=os.getenv("PRPRDK_API_TITLE", cls.title),
            database_url=os.getenv("PRPRDK_DATABASE_URL") or None,
        )
