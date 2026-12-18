import re
from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_FILES = 8
MAX_FILE_BYTES = 32 * 1024
MAX_SOURCE_BYTES = 96 * 1024
MAX_MODEL_BYTES = 128 * 1024

_PATH_SEGMENT = re.compile(r"[A-Za-z0-9_.-]+")
_PRIVATE_SEGMENTS = {
    ".git",
    ".ssh",
    ".aws",
    ".azure",
    ".gnupg",
    "secrets",
    "credentials",
}
_PRIVATE_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Check(Contract):
    path: str
    kind: Literal["contains", "python_syntax", "json"]
    text: Annotated[str, Field(min_length=1, max_length=4096)] | None = None

    @model_validator(mode="after")
    def validate_check(self) -> "Check":
        if (self.kind == "contains") != (self.text is not None):
            raise ValueError("Only contains checks take a text value")
        return self


class Task(Contract):
    instruction: Annotated[str, Field(min_length=1, max_length=4096)]
    files: Annotated[list[str], Field(min_length=1, max_length=MAX_FILES)]
    checks: Annotated[list[Check], Field(min_length=1, max_length=32)]

    @field_validator("files")
    @classmethod
    def validate_files(cls, paths: list[str]) -> list[str]:
        if len(set(paths)) != len(paths):
            raise ValueError("Files must be unique")
        for path in paths:
            segments = path.split("/")
            if len(path) > 240 or any(
                not _PATH_SEGMENT.fullmatch(segment)
                or segment in {".", ".."}
                or segment.casefold() in _PRIVATE_SEGMENTS
                or segment.casefold().startswith(".env")
                for segment in segments
            ):
                raise ValueError("Files must use approved relative path segments")
            if PurePosixPath(path).suffix.casefold() in _PRIVATE_SUFFIXES:
                raise ValueError("Private key files are excluded")
        return paths

    @model_validator(mode="after")
    def validate_check_paths(self) -> "Task":
        if any(check.path not in self.files for check in self.checks):
            raise ValueError("Check paths must be in the file allowlist")
        return self


class Replacement(Contract):
    path: str
    content: Annotated[str, Field(max_length=MAX_FILE_BYTES)]


class Proposal(Contract):
    edits: Annotated[list[Replacement], Field(min_length=1, max_length=MAX_FILES)]


class Review(Contract):
    approved: bool
    feedback: Annotated[str, Field(max_length=4096)]


class Budget(Contract):
    attempts: Annotated[int, Field(ge=1, le=5)] = 3
    calls: Annotated[int, Field(ge=1, le=10)] = 6
    seconds: Annotated[int, Field(ge=1, le=300)] = 60
    output_tokens: Annotated[int, Field(ge=16, le=4096)] = 1024
