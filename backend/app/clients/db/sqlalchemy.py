from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.clients.db.base import DatabaseClient


class Base(DeclarativeBase):
    pass


def build_engine(dsn: str) -> Engine:
    return create_engine(
        dsn,
        pool_pre_ping=True,
        future=True,
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def init_database(engine: Engine) -> None:
    Base.metadata.create_all(bind=engine)


@contextmanager
def session_scope(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


class SQLAlchemyDatabaseClient(DatabaseClient):
    def __init__(self, dsn: str) -> None:
        self._engine = build_engine(dsn)
        self._session_factory = build_session_factory(self._engine)

    @property
    def engine(self) -> Engine:
        return self._engine

    @property
    def session_factory(self) -> sessionmaker[Session]:
        return self._session_factory

    @property
    def base(self) -> type[DeclarativeBase]:
        return Base

    def init_database(self) -> None:
        init_database(self._engine)

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        with session_scope(self._session_factory) as session:
            yield session
