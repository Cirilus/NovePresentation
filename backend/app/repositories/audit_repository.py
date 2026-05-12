from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, sessionmaker

from app.clients.db import session_scope
from app.repositories.entities import AuditEventEntity


class AuditEventRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def log(
        self,
        *,
        user_id: str | None,
        entity_type: str,
        entity_id: str,
        event_type: str,
        payload: dict,
    ) -> AuditEventEntity:
        with session_scope(self._session_factory) as session:
            event = AuditEventEntity(
                user_id=user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                event_type=event_type,
                payload_json=payload,
            )
            session.add(event)
            session.flush()
            session.refresh(event)
            return event

    def list_for_entity(self, entity_type: str, entity_id: str, limit: int = 200) -> list[AuditEventEntity]:
        with session_scope(self._session_factory) as session:
            stmt = (
                select(AuditEventEntity)
                .where(AuditEventEntity.entity_type == entity_type)
                .where(AuditEventEntity.entity_id == entity_id)
                .order_by(desc(AuditEventEntity.created_at))
                .limit(limit)
            )
            return list(session.scalars(stmt).all())
