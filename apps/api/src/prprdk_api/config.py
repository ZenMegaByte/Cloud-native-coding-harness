import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    title: str = "PRPRDK API"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(title=os.getenv("PRPRDK_API_TITLE", cls.title))
