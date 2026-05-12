from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, sessionmaker

from app.clients.db import session_scope
from app.repositories.entities import PresentationEntity


class PresentationMetadataRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save(self, entity: PresentationEntity) -> PresentationEntity:
        with session_scope(self._session_factory) as session:
            merged = session.merge(entity)
            session.flush()
            session.refresh(merged)
            return merged

    def get(self, presentation_id: str) -> PresentationEntity | None:
        with session_scope(self._session_factory) as session:
            return session.get(PresentationEntity, presentation_id)

    def list_by_owner(self, owner_user_id: str) -> list[PresentationEntity]:
        with session_scope(self._session_factory) as session:
            stmt = (
                select(PresentationEntity)
                .where(PresentationEntity.owner_user_id == owner_user_id)
                .order_by(desc(PresentationEntity.updated_at))
            )
            return list(session.scalars(stmt).all())
