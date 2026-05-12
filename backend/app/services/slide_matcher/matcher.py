from __future__ import annotations

from typing import Literal

import numpy as np

from app.domain.models import (
    MatchSlidesRequest,
    MatchSlidesResponse,
    PresentationDocument,
    SlideMatchResult,
    SlideModel,
    SlideSemanticContext,
)
from app.services.slide_matcher.embedder import SentenceTransformerEmbedder
from app.services.slide_matcher.projection import SlideSemanticProjector


class SlideMatcherValidationError(ValueError):
    pass


class SlideMatcherService:
    def __init__(
        self,
        embedder: SentenceTransformerEmbedder,
        projector: SlideSemanticProjector,
        max_slides_per_request: int,
    ) -> None:
        self._embedder = embedder
        self._projector = projector
        self._max_slides_per_request = max_slides_per_request

    @property
    def model_name(self) -> str:
        return self._embedder.model_name

    def match_presentation(
        self,
        presentation: PresentationDocument,
        payload: MatchSlidesRequest,
    ) -> MatchSlidesResponse:
        return self.match_slides(
            source_kind="presentation",
            source_id=presentation.id,
            slides=presentation.slides,
            payload=payload,
        )

    def match_slides(
        self,
        source_kind: Literal["presentation", "template"],
        source_id: str,
        slides: list[SlideModel],
        payload: MatchSlidesRequest,
    ) -> MatchSlidesResponse:
        slide_map = {slide.id: slide for slide in slides}
        if not slide_map:
            raise SlideMatcherValidationError("В источнике нет слайдов")

        candidates = self._select_candidate_slides(
            slide_map=slide_map,
            payload=payload,
        )

        if len(candidates) > self._max_slides_per_request:
            raise SlideMatcherValidationError(
                f"Слишком много слайдов в запросе: максимум {self._max_slides_per_request}",
            )

        context_map = self._context_map(
            slide_map=slide_map,
            contexts=payload.contexts,
        )

        projected = [
            self._projector.project(slide=item, context=context_map.get(item.id))
            for item in candidates
        ]

        slide_texts = [item.semantic_text for item in projected]
        slide_vectors = self._embedder.encode(slide_texts)
        query_vector = self._embedder.encode([payload.query_text])[0]

        scores = slide_vectors @ query_vector
        ranking = np.argsort(-scores)

        limit = min(payload.top_k, len(projected))
        results: list[SlideMatchResult] = []

        for rank, index in enumerate(ranking[:limit], start=1):
            projected_slide = projected[int(index)]
            result = SlideMatchResult(
                rank=rank,
                slide_id=projected_slide.slide_id,
                score=float(scores[int(index)]),
                matched_signals=projected_slide.matched_signals,
                semantic_text=projected_slide.semantic_text if payload.include_semantic_text else None,
            )
            results.append(result)

        return MatchSlidesResponse(
            model_name=self._embedder.model_name,
            source_kind=source_kind,
            source_id=source_id,
            total_slides=len(projected),
            query_text=payload.query_text,
            results=results,
        )

    def _select_candidate_slides(
        self,
        slide_map: dict[str, SlideModel],
        payload: MatchSlidesRequest,
    ) -> list[SlideModel]:
        if payload.slide_ids is None:
            return list(slide_map.values())

        selected: list[SlideModel] = []
        missing: list[str] = []

        for slide_id in payload.slide_ids:
            slide = slide_map.get(slide_id)
            if slide is None:
                missing.append(slide_id)
            else:
                selected.append(slide)

        if missing:
            missing_text = ", ".join(missing)
            raise SlideMatcherValidationError(f"Не найдены слайды: {missing_text}")

        if not selected:
            raise SlideMatcherValidationError("Список slide_ids пуст")

        return selected

    def _context_map(
        self,
        slide_map: dict[str, SlideModel],
        contexts: list[SlideSemanticContext],
    ) -> dict[str, SlideSemanticContext]:
        unknown = sorted({item.slide_id for item in contexts if item.slide_id not in slide_map})
        if unknown:
            unknown_text = ", ".join(unknown)
            raise SlideMatcherValidationError(
                f"Контекст передан для неизвестных слайдов: {unknown_text}",
            )

        return {item.slide_id: item for item in contexts}
