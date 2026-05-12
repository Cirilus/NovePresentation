from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from pptx import Presentation
from pptx.util import Inches, Pt

from app.clients.storage.base import ObjectNotFoundError, ObjectStorageClient
from app.clients.vector.base import SlideVectorStoreClient
from app.domain.models import AuditEventRecord, PresentationDocument, PresentationSummary
from app.repositories.entities import PresentationEntity
from app.repositories.mappers import (
    dump_slides,
    presentation_from_entity,
    presentation_summary_from_entity,
)
from app.repositories.audit_repository import AuditEventRepository
from app.repositories.presentation_repository import PresentationMetadataRepository
from app.services.parser.base import PresentationParser


class PresentationNotFoundError(Exception):
    pass


class PresentationService:
    def __init__(
        self,
        *,
        repository: PresentationMetadataRepository,
        parser: PresentationParser,
        storage: ObjectStorageClient,
        audit_repository: AuditEventRepository,
        vector_store: SlideVectorStoreClient,
    ) -> None:
        self._repository = repository
        self._parser = parser
        self._storage = storage
        self._audit = audit_repository
        self._vector_store = vector_store

    async def create_from_upload(self, file: UploadFile, owner_user_id: str) -> PresentationDocument:
        filename = file.filename or "uploaded.pptx"
        if not filename.lower().endswith(".pptx"):
            raise ValueError("Поддерживаются только .pptx файлы")

        content = await file.read()
        if not content:
            raise ValueError("Файл пустой")

        return self.create_from_binary(
            filename=filename,
            binary_content=content,
            owner_user_id=owner_user_id,
        )

    def create_empty(
        self,
        *,
        owner_user_id: str,
        title: str | None = None,
        filename: str | None = None,
    ) -> PresentationDocument:
        normalized_filename = (filename or "generated_presentation.pptx").strip() or "generated_presentation.pptx"
        if not normalized_filename.lower().endswith(".pptx"):
            normalized_filename = f"{normalized_filename}.pptx"

        deck = Presentation()
        blank_layout = deck.slide_layouts[6]
        slide = deck.slides.add_slide(blank_layout)

        title_text = (title or "Новая презентация").strip() or "Новая презентация"
        title_box = slide.shapes.add_textbox(
            Inches(0.8),
            Inches(0.8),
            Inches(11.6),
            Inches(0.9),
        )
        title_frame = title_box.text_frame
        title_frame.text = title_text
        title_frame.paragraphs[0].font.size = Pt(36)
        title_frame.paragraphs[0].font.bold = True

        subtitle_box = slide.shapes.add_textbox(
            Inches(0.8),
            Inches(1.9),
            Inches(9.8),
            Inches(0.8),
        )
        subtitle_frame = subtitle_box.text_frame
        subtitle_frame.text = "Черновик создан NovaBanner AI"
        subtitle_frame.paragraphs[0].font.size = Pt(20)

        output = BytesIO()
        deck.save(output)
        return self.create_from_binary(
            filename=normalized_filename,
            binary_content=output.getvalue(),
            owner_user_id=owner_user_id,
        )

    def create_from_binary(
        self,
        *,
        filename: str,
        binary_content: bytes,
        owner_user_id: str,
    ) -> PresentationDocument:
        parsed = self._parser.parse(binary_content)
        now = datetime.now(timezone.utc)
        presentation_id = str(uuid4())
        safe_name = self._safe_filename(filename)
        object_key = f"presentations/{presentation_id}/v1/{safe_name}"

        entity = PresentationEntity(
            id=presentation_id,
            owner_user_id=owner_user_id,
            source_filename=filename,
            source_object_key=object_key,
            version=1,
            slides_json=dump_slides(parsed.slides),
            created_at=now,
            updated_at=now,
        )
        saved = self._repository.save(entity)
        self._storage.put_bytes(
            object_key,
            binary_content,
            content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )

        presentation = presentation_from_entity(saved)
        self._audit.log(
            user_id=owner_user_id,
            entity_type="presentation",
            entity_id=presentation.id,
            event_type="presentation.created",
            payload={"filename": filename, "slides": len(presentation.slides)},
        )

        try:
            self._vector_store.index_slides(
                source_kind="presentation",
                source_id=presentation.id,
                slides=presentation.slides,
            )
        except Exception:
            # Векторная индексация не должна ломать основной pipeline.
            pass

        return presentation

    def list_presentations(self, owner_user_id: str) -> list[PresentationSummary]:
        return [
            presentation_summary_from_entity(item)
            for item in self._repository.list_by_owner(owner_user_id)
        ]

    def get(self, presentation_id: str) -> PresentationDocument:
        entity = self._repository.get(presentation_id)
        if entity is None:
            raise PresentationNotFoundError(presentation_id)
        return presentation_from_entity(entity)

    def get_source_file(self, presentation_id: str) -> bytes:
        entity = self._repository.get(presentation_id)
        if entity is None:
            raise PresentationNotFoundError(presentation_id)

        try:
            return self._storage.get_bytes(entity.source_object_key)
        except ObjectNotFoundError as exc:
            raise PresentationNotFoundError(presentation_id) from exc

    def replace_from_binary(
        self,
        presentation_id: str,
        binary_content: bytes,
        *,
        user_id: str | None = None,
        reason: str = "presentation.updated",
    ) -> PresentationDocument:
        if not binary_content:
            raise ValueError("Updated file is empty")

        entity = self._repository.get(presentation_id)
        if entity is None:
            raise PresentationNotFoundError(presentation_id)

        parsed = self._parser.parse(binary_content)
        next_version = int(entity.version) + 1
        safe_name = self._safe_filename(entity.source_filename)
        object_key = f"presentations/{entity.id}/v{next_version}/{safe_name}"

        entity.slides_json = dump_slides(parsed.slides)
        entity.version = next_version
        entity.updated_at = datetime.now(timezone.utc)
        entity.source_object_key = object_key
        saved = self._repository.save(entity)

        self._storage.put_bytes(
            object_key,
            binary_content,
            content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )

        presentation = presentation_from_entity(saved)

        self._audit.log(
            user_id=user_id,
            entity_type="presentation",
            entity_id=presentation.id,
            event_type=reason,
            payload={
                "version": presentation.version,
                "slides": len(presentation.slides),
                "filename": presentation.source_filename,
            },
        )

        try:
            self._vector_store.index_slides(
                source_kind="presentation",
                source_id=presentation.id,
                slides=presentation.slides,
            )
        except Exception:
            pass

        return presentation

    def list_history(self, presentation_id: str) -> list[AuditEventRecord]:
        _ = self.get(presentation_id)
        events = self._audit.list_for_entity("presentation", presentation_id)
        return [
            AuditEventRecord(
                id=item.id,
                event_type=item.event_type,
                entity_type=item.entity_type,
                entity_id=item.entity_id,
                user_id=item.user_id,
                created_at=item.created_at,
                payload=item.payload_json or {},
            )
            for item in events
        ]

    def log_event(
        self,
        *,
        presentation_id: str,
        event_type: str,
        payload: dict,
        user_id: str | None = None,
    ) -> None:
        _ = self.get(presentation_id)
        self._audit.log(
            user_id=user_id,
            entity_type="presentation",
            entity_id=presentation_id,
            event_type=event_type,
            payload=payload,
        )

    def _safe_filename(self, filename: str) -> str:
        candidate = Path(filename).name.strip()
        if not candidate:
            candidate = "presentation.pptx"
        return candidate
