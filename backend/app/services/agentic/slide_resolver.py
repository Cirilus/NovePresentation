from __future__ import annotations

from dataclasses import dataclass, field

from loguru import logger

from app.domain.models import MatchSlidesRequest, PresentationDocument, SlideModel
from app.services.agentic.contracts import (
    AgentRuntime,
    SlideResolutionCandidate,
    SlideResolutionInput,
)
from app.services.slide_matcher import SlideMatcherService


@dataclass(frozen=True)
class SlideResolutionResult:
    target_slides: list[SlideModel]
    trace: list[str] = field(default_factory=list)


class SlideResolutionError(ValueError):
    pass


class SlideResolver:
    def __init__(self, runtime: AgentRuntime, matcher: SlideMatcherService) -> None:
        self._runtime = runtime
        self._matcher = matcher

    def resolve(self, presentation: PresentationDocument, prompt: str) -> SlideResolutionResult:
        slides = presentation.slides
        if not slides:
            raise SlideResolutionError("В презентации нет слайдов для редактирования")

        trace = [f"slides_total={len(slides)}"]
        semantic_candidates, semantic_trace = self._collect_semantic_candidates(
            presentation=presentation,
            prompt=prompt,
        )
        trace.extend(semantic_trace)

        resolution = self._runtime.resolve_slide_targets(
            SlideResolutionInput(
                prompt=prompt,
                slides=slides,
                semantic_candidates=semantic_candidates,
            )
        )
        trace.extend(resolution.trace)

        if resolution.status == "ambiguous":
            message = (
                resolution.clarification_request
                or resolution.reason
                or "Запрос неоднозначен: уточните номер или заголовок слайда"
            )
            raise SlideResolutionError(message)

        if resolution.status == "not_found":
            raise SlideResolutionError(
                resolution.reason
                or "Не удалось определить, какие слайды нужно изменить. Уточните номер или заголовок"
            )

        selected_indexes = resolution.selected_slide_indexes
        if not selected_indexes:
            raise SlideResolutionError(
                "LLM не вернул целевые слайды. Уточните номер или заголовок"
            )

        if resolution.request_mode == "singular" and len(selected_indexes) != 1:
            raise SlideResolutionError(
                "Запрос интерпретирован как один слайд, но выбранo несколько. Уточните номер или заголовок"
            )

        slide_by_index = {slide.index: slide for slide in slides}
        missing_indexes = [index for index in selected_indexes if index not in slide_by_index]
        if missing_indexes:
            raise SlideResolutionError(
                f"LLM вернул несуществующие номера слайдов: {missing_indexes}"
            )

        target_slides = [slide_by_index[index] for index in selected_indexes]
        trace.append(f"resolution=llm:{[slide.id for slide in target_slides]}")

        logger.debug(
            "Resolved target slides for prompt '{}': {}",
            prompt,
            {
                "selected_indexes": selected_indexes,
                "selected_slide_ids": [slide.id for slide in target_slides],
                "semantic_candidates": [
                    {
                        "slide_index": candidate.slide_index,
                        "slide_id": candidate.slide_id,
                        "score": candidate.score,
                    }
                    for candidate in semantic_candidates
                ],
            },
        )

        return SlideResolutionResult(target_slides=target_slides, trace=trace)

    def _collect_semantic_candidates(
        self,
        *,
        presentation: PresentationDocument,
        prompt: str,
    ) -> tuple[list[SlideResolutionCandidate], list[str]]:
        trace: list[str] = []
        top_k = min(len(presentation.slides), 8)
        result = self._matcher.match_presentation(
            presentation=presentation,
            payload=MatchSlidesRequest(
                query_text=prompt,
                top_k=top_k,
                include_semantic_text=False,
            ),
        )

        if not result.results:
            trace.append("semantic_candidates=none")
            return [], trace

        slide_map = {slide.id: slide for slide in presentation.slides}
        candidates: list[SlideResolutionCandidate] = []

        for item in result.results:
            slide = slide_map.get(item.slide_id)
            if slide is None:
                continue
            trace.append(f"semantic_candidate={slide.id}:score={item.score:.3f}")
            candidates.append(
                SlideResolutionCandidate(
                    slide_id=slide.id,
                    slide_index=slide.index,
                    title=slide.title,
                    preview_text=self._slide_preview_text(slide),
                    score=float(item.score),
                    matched_signals=item.matched_signals,
                )
            )

        return candidates, trace

    def _slide_preview_text(self, slide: SlideModel) -> str:
        chunks: list[str] = []
        if slide.title:
            chunks.append(" ".join(slide.title.split()))
        for element in slide.elements:
            text = " ".join(element.text.split())
            if text:
                chunks.append(text)
            if len(" | ".join(chunks)) >= 220:
                break
        preview = " | ".join(chunks) or "-"
        return preview[:220]
