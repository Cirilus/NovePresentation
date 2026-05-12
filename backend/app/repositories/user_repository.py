from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.clients.db import session_scope
from app.repositories.entities import UserEntity


class UserRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get_by_username(self, username: str) -> UserEntity | None:
        with session_scope(self._session_factory) as session:
            return session.scalar(select(UserEntity).where(UserEntity.username == username))

    def get_by_id(self, user_id: str) -> UserEntity | None:
        with session_scope(self._session_factory) as session:
            return session.get(UserEntity, user_id)

    def ensure_user(
        self,
        *,
        username: str,
        password_hash: str,
        display_name: str,
        role: str = "operator",
    ) -> UserEntity:
        with session_scope(self._session_factory) as session:
            entity = session.scalar(select(UserEntity).where(UserEntity.username == username))
            if entity is None:
                entity = UserEntity(
                    username=username,
                    password_hash=password_hash,
                    display_name=display_name,
                    role=role,
                    is_active=True,
                )
                session.add(entity)
                session.flush()
                session.refresh(entity)
                return entity

            entity.password_hash = password_hash
            entity.display_name = display_name
            entity.role = role
            entity.is_active = True
            session.add(entity)
            session.flush()
            session.refresh(entity)
            return entity
