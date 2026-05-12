from __future__ import annotations

from pydantic import BaseModel, Field

from app.domain.model_commands import PresentationCommand
from app.domain.model_documents import BrandbookProfile, PresentationDocument


class PresentationPromptEditRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=5000)
    apply_commands: bool = True


class PresentationPromptEditResponse(BaseModel):
    presentation: PresentationDocument | None = None
    commands: list[PresentationCommand] = Field(default_factory=list)
    brandbook: BrandbookProfile | None = None
    resolved_target_slide_ids: list[str] = Field(default_factory=list)
    context_by_target_slide: dict[str, list[str]] = Field(default_factory=dict)
    resolution_trace: list[str] = Field(default_factory=list)
    agent_trace: list[str] = Field(default_factory=list)
