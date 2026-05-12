from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

from app.domain.models import BrandbookProfile, PresentationCommand, SlideModel


@dataclass(frozen=True)
class BrandbookExtractionInput:
    source_id: str
    source_name: str
    slides: list[SlideModel]


@dataclass(frozen=True)
class BrandbookExtractionResult:
    brandbook: BrandbookProfile
    trace: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SlideResolutionCandidate:
    slide_id: str
    slide_index: int
    title: str | None = None
    preview_text: str | None = None
    score: float | None = None
    matched_signals: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SlideResolutionInput:
    prompt: str
    slides: list[SlideModel]
    semantic_candidates: list[SlideResolutionCandidate] = field(default_factory=list)


@dataclass(frozen=True)
class SlideResolutionOutput:
    status: Literal["resolved", "ambiguous", "not_found"]
    request_mode: Literal["singular", "plural"]
    selected_slide_indexes: list[int] = field(default_factory=list)
    strategy: str = "unknown"
    confidence: float = 0.0
    reason: str | None = None
    clarification_request: str | None = None
    trace: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PromptEditInput:
    prompt: str
    target_slide: SlideModel
    context_slides: list[SlideModel]
    brandbook: BrandbookProfile | None = None


@dataclass(frozen=True)
class PromptEditResult:
    commands: list[PresentationCommand]
    trace: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PresentationEditPlan:
    commands: list[PresentationCommand]
    resolved_target_slide_ids: list[str] = field(default_factory=list)
    context_by_target_slide: dict[str, list[str]] = field(default_factory=dict)
    brandbook: BrandbookProfile | None = None
    resolution_trace: list[str] = field(default_factory=list)
    agent_trace: list[str] = field(default_factory=list)


class AgentRuntime(Protocol):
    name: str

    def is_available(self) -> bool:
        raise NotImplementedError

    def resolve_slide_targets(self, payload: SlideResolutionInput) -> SlideResolutionOutput:
        raise NotImplementedError

    def extract_brandbook(self, payload: BrandbookExtractionInput) -> BrandbookExtractionResult:
        raise NotImplementedError

    def compose_edit(self, payload: PromptEditInput) -> PromptEditResult:
        raise NotImplementedError
