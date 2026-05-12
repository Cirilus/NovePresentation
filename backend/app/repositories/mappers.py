from __future__ import annotations

from app.domain.models import (
    BrandbookProfile,
    PresentationDocument,
    PresentationSummary,
    SlideModel,
    TemplateDocument,
    TemplateSummary,
)
from app.repositories.entities import PresentationEntity, TemplateEntity


def dump_slides(slides: list[SlideModel]) -> list[dict]:
    return [item.model_dump(mode="json") for item in slides]


def load_slides(payload: list[dict]) -> list[SlideModel]:
    return [SlideModel.model_validate(item) for item in payload]


def presentation_from_entity(entity: PresentationEntity) -> PresentationDocument:
    return PresentationDocument(
        id=entity.id,
        source_filename=entity.source_filename,
        version=entity.version,
        created_at=entity.created_at,
        updated_at=entity.updated_at,
        slides=load_slides(entity.slides_json),
    )


def presentation_summary_from_entity(entity: PresentationEntity) -> PresentationSummary:
    return PresentationSummary(
        id=entity.id,
        source_filename=entity.source_filename,
        version=entity.version,
        updated_at=entity.updated_at,
        slides_count=len(entity.slides_json),
    )


def template_from_entity(entity: TemplateEntity) -> TemplateDocument:
    brandbook = BrandbookProfile.model_validate(entity.brandbook_json) if entity.brandbook_json else None
    return TemplateDocument(
        id=entity.id,
        name=entity.name,
        source_filename=entity.source_filename,
        created_at=entity.created_at,
        updated_at=entity.updated_at,
        slides=load_slides(entity.slides_json),
        brandbook=brandbook,
    )


def template_summary_from_entity(entity: TemplateEntity) -> TemplateSummary:
    return TemplateSummary(
        id=entity.id,
        name=entity.name,
        source_filename=entity.source_filename,
        updated_at=entity.updated_at,
        slides_count=len(entity.slides_json),
        has_brandbook=entity.brandbook_json is not None,
    )
