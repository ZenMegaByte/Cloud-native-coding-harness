from collections.abc import Iterator

from fastapi import HTTPException, Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session


def create_database_engine(url: str | URL) -> Engine:
    return create_engine(
        url,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
        pool_pre_ping=True,
    )


def get_session(request: Request) -> Iterator[Session]:
    session_factory = request.app.state.session_factory
    if session_factory is None:
        raise HTTPException(status_code=503, detail="Database unavailable")

    try:
        with session_factory() as session:
            yield session
    except OperationalError as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error
