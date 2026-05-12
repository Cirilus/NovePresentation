from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SlideSemanticContext(BaseModel):
    slide_id: str
    image_caption: str | None = None
    tags: list[str] = Field(default_factory=list)
    extra_text: str | None = None


class MatchSlidesRequest(BaseModel):
    query_text: str = Field(min_length=2, max_length=5000)
    top_k: int = Field(default=5, ge=1, le=50)
    include_semantic_text: bool = False
    slide_ids: list[str] | None = None
    contexts: list[SlideSemanticContext] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_contexts_unique(self) -> "MatchSlidesRequest":
        seen: set[str] = set()
        duplicates: set[str] = set()
        for item in self.contexts:
            if item.slide_id in seen:
                duplicates.add(item.slide_id)
            seen.add(item.slide_id)

        if duplicates:
            dup_text = ", ".join(sorted(duplicates))
            raise ValueError(f"Контексты слайдов должны быть уникальными. Повторяются: {dup_text}")

        return self


class SlideMatchResult(BaseModel):
    rank: int
    slide_id: str
    score: float
    matched_signals: list[str] = Field(default_factory=list)
    semantic_text: str | None = None


class MatchSlidesResponse(BaseModel):
    model_name: str
    vector_space: Literal["shared_text_embedding_space"] = "shared_text_embedding_space"
    source_kind: Literal["presentation", "template"]
    source_id: str
    total_slides: int
    query_text: str
    results: list[SlideMatchResult] = Field(default_factory=list)
