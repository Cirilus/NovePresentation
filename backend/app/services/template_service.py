from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.clients.storage.base import ObjectNotFoundError, ObjectStorageClient
from app.clients.vector.base import SlideVectorStoreClient
from app.domain.models import BrandbookProfile, TemplateDocument, TemplateSummary
from app.repositories.audit_repository import AuditEventRepository
from app.repositories.entities import TemplateEntity
from app.repositories.mappers import dump_slides, template_from_entity, template_summary_from_entity
from app.repositories.template_repository import TemplateMetadataRepository
from app.services.parser.base import PresentationParser


class TemplateNotFoundError(Exception):
    pass


class TemplateService:
    def __init__(
        self,
        *,
        parser: PresentationParser,
        repository: TemplateMetadataRepository,
        storage: ObjectStorageClient,
        audit_repository: AuditEventRepository,
        vector_store: SlideVectorStoreClient,
    ) -> None:
        self._parser = parser
        self._repository = repository
        self._storage = storage
        self._audit = audit_repository
        self._vector_store = vector_store

    async def create_from_upload(
        self,
        *,
        file: UploadFile,
        owner_user_id: str,
        name: str | None = None,
    ) -> TemplateDocument:
        filename = file.filename or "template.pptx"
        if not filename.lower().endswith(".pptx"):
            raise ValueError("Поддерживаются только .pptx файлы")

        content = await file.read()
        if not content:
            raise ValueError("Файл пустой")

        return self.create_from_binary(
            filename=filename,
            binary_content=content,
            owner_user_id=owner_user_id,
            name=name,
        )

    def create_from_binary(
        self,
        *,
        filename: str,
        binary_content: bytes,
        owner_user_id: str,
        name: str | None = None,
    ) -> TemplateDocument:
        if not binary_content:
            raise ValueError("Файл пустой")

        parsed = self._parser.parse(binary_content)
        now = datetime.now(timezone.utc)

        normalized_name = (name or "").strip()
        if not normalized_name:
            normalized_name = Path(filename).stem.strip() or "Новый шаблон"

        template_id = str(uuid4())
        safe_name = self._safe_filename(filename)
        object_key = f"templates/{template_id}/v1/{safe_name}"

        entity = TemplateEntity(
            id=template_id,
            owner_user_id=owner_user_id,
            name=normalized_name,
            source_filename=filename,
            source_object_key=object_key,
            slides_json=dump_slides(parsed.slides),
            brandbook_json=None,
            created_at=now,
            updated_at=now,
        )
        saved = self._repository.save(entity)

        self._storage.put_bytes(
            object_key,
            binary_content,
            content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )

        template = template_from_entity(saved)

        self._audit.log(
            user_id=owner_user_id,
            entity_type="template",
            entity_id=template.id,
            event_type="template.created",
            payload={"name": template.name, "slides": len(template.slides)},
        )

        try:
            self._vector_store.index_slides(
                source_kind="template",
                source_id=template.id,
                slides=template.slides,
            )
        except Exception:
            pass

        return template

    def list_templates(self, owner_user_id: str) -> list[TemplateSummary]:
        return [
            template_summary_from_entity(item)
            for item in self._repository.list_by_owner(owner_user_id)
        ]

    def get(self, template_id: str) -> TemplateDocument:
        entity = self._repository.get(template_id)
        if entity is None:
            raise TemplateNotFoundError(template_id)
        return template_from_entity(entity)

    def get_source_file(self, template_id: str) -> bytes:
        entity = self._repository.get(template_id)
        if entity is None:
            raise TemplateNotFoundError(template_id)
        try:
            return self._storage.get_bytes(entity.source_object_key)
        except ObjectNotFoundError as exc:
            raise TemplateNotFoundError(template_id) from exc

    def set_brandbook(
        self,
        template_id: str,
        brandbook: BrandbookProfile,
        *,
        user_id: str | None = None,
    ) -> TemplateDocument:
        entity = self._repository.get(template_id)
        if entity is None:
            raise TemplateNotFoundError(template_id)

        entity.brandbook_json = brandbook.model_dump(mode="json")
        entity.updated_at = datetime.now(timezone.utc)
        saved = self._repository.save(entity)
        template = template_from_entity(saved)

        self._audit.log(
            user_id=user_id,
            entity_type="template",
            entity_id=template.id,
            event_type="template.brandbook.updated",
            payload={
                "source": brandbook.source,
                "confidence": brandbook.confidence,
                "primary_colors": brandbook.primary_colors[:6],
            },
        )

        return template

    def _safe_filename(self, filename: str) -> str:
        candidate = Path(filename).name.strip()
        if not candidate:
            candidate = "template.pptx"
        return candidate
