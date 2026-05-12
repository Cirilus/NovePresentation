from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.model_slides import SlideModel


class PresentationDocument(BaseModel):
    id: str
    source_filename: str
    version: int
    created_at: datetime
    updated_at: datetime
    slides: list[SlideModel] = Field(default_factory=list)


class UploadPresentationResponse(BaseModel):
    presentation: PresentationDocument


class PresentationSummary(BaseModel):
    id: str
    source_filename: str
    version: int
    updated_at: datetime
    slides_count: int


class ListPresentationsResponse(BaseModel):
    presentations: list[PresentationSummary] = Field(default_factory=list)


class CreateEmptyPresentationRequest(BaseModel):
    title: str | None = None
    filename: str | None = None


class BrandbookProfile(BaseModel):
    primary_colors: list[str] = Field(default_factory=list)
    accent_colors: list[str] = Field(default_factory=list)
    background_colors: list[str] = Field(default_factory=list)
    font_families: list[str] = Field(default_factory=list)
    headline_font: str | None = None
    body_font: str | None = None
    tone_keywords: list[str] = Field(default_factory=list)
    layout_principles: list[str] = Field(default_factory=list)
    chart_style_hints: list[str] = Field(default_factory=list)
    icon_style_hints: list[str] = Field(default_factory=list)
    imagery_style_hints: list[str] = Field(default_factory=list)
    do_rules: list[str] = Field(default_factory=list)
    dont_rules: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source: Literal["heuristic", "llm", "vlm", "llm+vlm"] = "heuristic"


class TemplateDocument(BaseModel):
    id: str
    name: str
    source_filename: str
    created_at: datetime
    updated_at: datetime
    slides: list[SlideModel] = Field(default_factory=list)
    brandbook: BrandbookProfile | None = None


class TemplateSummary(BaseModel):
    id: str
    name: str
    source_filename: str
    updated_at: datetime
    slides_count: int
    has_brandbook: bool = False


class UploadTemplateResponse(BaseModel):
    template: TemplateDocument


class ListTemplatesResponse(BaseModel):
    templates: list[TemplateSummary] = Field(default_factory=list)


class AuditEventRecord(BaseModel):
    id: int
    event_type: str
    entity_type: str
    entity_id: str
    user_id: str | None = None
    created_at: datetime
    payload: dict[str, Any] = Field(default_factory=dict)


class PresentationHistoryResponse(BaseModel):
    presentation_id: str
    events: list[AuditEventRecord] = Field(default_factory=list)


class CreatePresentationFromTemplateRequest(BaseModel):
    template_id: str
    filename: str | None = None


class ExtractTemplateBrandbookRequest(BaseModel):
    force_refresh: bool = False


class ExtractTemplateBrandbookResponse(BaseModel):
    template_id: str
    template_name: str
    brandbook: BrandbookProfile
    observations: list[str] = Field(default_factory=list)
