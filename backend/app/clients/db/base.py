from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager

from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class DatabaseClient(ABC):
    @property
    @abstractmethod
    def engine(self) -> Engine:
        raise NotImplementedError

    @property
    @abstractmethod
    def session_factory(self) -> sessionmaker[Session]:
        raise NotImplementedError

    @property
    @abstractmethod
    def base(self) -> type[DeclarativeBase]:
        raise NotImplementedError

    @abstractmethod
    def init_database(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def session_scope(self) -> AbstractContextManager[Session]:
        raise NotImplementedError
