from __future__ import annotations

from loguru import logger

from app.domain.models import BrandbookProfile, PresentationCommand, PresentationDocument, SlideModel
from app.services.agentic.contracts import (
    AgentRuntime,
    BrandbookExtractionInput,
    PresentationEditPlan,
    PromptEditInput,
)
from app.services.agentic.slide_resolver import (
    SlideResolutionError,
    SlideResolutionResult,
    SlideResolver,
)
from app.services.slide_matcher import SlideMatcherService


def _truncate_text(value: str | None, limit: int = 160) -> str | None:
    if value is None:
        return None
    compact = " ".join(value.split())
    if len(compact) <= limit:
        return compact
    return f"{compact[: limit - 3]}..."


def _command_debug_payload(command: PresentationCommand) -> dict[str, object]:
    payload = command.model_dump(exclude_none=True)
    text = payload.pop("text", None)
    if isinstance(text, str):
        payload["text_preview"] = _truncate_text(text)
    title = payload.pop("title", None)
    if isinstance(title, str):
        payload["title_preview"] = _truncate_text(title)
    return payload


class AgenticValidationError(ValueError):
    pass


class AgenticRuntimeError(RuntimeError):
    pass


class AgenticOrchestrator:
    def __init__(
        self,
        runtime: AgentRuntime,
        matcher: SlideMatcherService,
        extract_brandbook_on_presentation_edit: bool = True,
    ) -> None:
        self._runtime = runtime
        self._matcher = matcher
        self._extract_brandbook_on_presentation_edit = extract_brandbook_on_presentation_edit
        self._resolver = SlideResolver(runtime, matcher)

    def extract_brandbook(
        self,
        *,
        source_id: str,
        source_name: str,
        slides: list[SlideModel],
    ) -> tuple[BrandbookProfile, list[str]]:
        payload = BrandbookExtractionInput(
            source_id=source_id,
            source_name=source_name,
            slides=slides,
        )

        runtime = self._require_runtime()
        try:
            result = runtime.extract_brandbook(payload)
            return result.brandbook, [f"runtime={runtime.name}", *result.trace]
        except Exception as exc:
            logger.exception(
                "Agent runtime '{}' failed while extracting brandbook: {}",
                runtime.name,
                exc,
            )
            raise AgenticRuntimeError(
                f"Ошибка runtime '{runtime.name}' при извлечении brandbook: {exc}"
            ) from exc

    def compose_presentation_edit(
        self,
        presentation: PresentationDocument,
        prompt: str,
    ) -> PresentationEditPlan:
        runtime = self._require_runtime()
        resolution = self._resolve_target_slides(presentation, prompt)

        brandbook: BrandbookProfile | None = None
        brandbook_trace: list[str] = []
        if self._extract_brandbook_on_presentation_edit:
            try:
                brandbook, brandbook_trace = self.extract_brandbook(
                    source_id=presentation.id,
                    source_name=presentation.source_filename,
                    slides=presentation.slides,
                )
            except AgenticRuntimeError as exc:
                logger.warning(
                    "Presentation brandbook extraction skipped for presentation_id='{}': {}",
                    presentation.id,
                    exc,
                )
                brandbook_trace = [f"brandbook_skipped: {exc}"]
        else:
            brandbook_trace = ["brandbook_skipped: disabled_by_config"]

        commands: list[PresentationCommand] = []
        context_by_target_slide: dict[str, list[str]] = {}
        agent_trace = [*brandbook_trace]

        for target_slide in resolution.target_slides:
            context_bundle = self._build_context_bundle(
                slides=presentation.slides,
                target_slide_id=target_slide.id,
            )
            context_by_target_slide[target_slide.id] = [item.id for item in context_bundle]

            payload = PromptEditInput(
                prompt=prompt,
                target_slide=target_slide,
                context_slides=[item for item in context_bundle if item.id != target_slide.id],
                brandbook=brandbook,
            )

            try:
                result = runtime.compose_edit(payload)
            except Exception as exc:
                logger.exception(
                    "Agent runtime '{}' failed while generating edit commands for slide '{}': {}",
                    runtime.name,
                    target_slide.id,
                    exc,
                )
                raise AgenticRuntimeError(
                    f"Ошибка runtime '{runtime.name}' при генерации команд для {target_slide.id}: {exc}"
                ) from exc

            commands.extend(result.commands)
            agent_trace.extend([f"{target_slide.id}: {item}" for item in result.trace])

            logger.debug(
                "Agent runtime '{}' generated commands for target slide '{}': {}",
                runtime.name,
                target_slide.id,
                {
                    "context_bundle": context_by_target_slide[target_slide.id],
                    "command_count": len(result.commands),
                    "commands": [_command_debug_payload(command) for command in result.commands],
                },
            )

        logger.debug(
            "Agent runtime '{}' generated presentation edit plan: {}",
            runtime.name,
            {
                "presentation_id": presentation.id,
                "resolved_target_slide_ids": [item.id for item in resolution.target_slides],
                "context_by_target_slide": context_by_target_slide,
                "command_count": len(commands),
                "commands": [_command_debug_payload(command) for command in commands],
            },
        )

        return PresentationEditPlan(
            commands=commands,
            resolved_target_slide_ids=[item.id for item in resolution.target_slides],
            context_by_target_slide=context_by_target_slide,
            brandbook=brandbook,
            resolution_trace=resolution.trace,
            agent_trace=agent_trace,
        )

    def _resolve_target_slides(
        self,
        presentation: PresentationDocument,
        prompt: str,
    ) -> SlideResolutionResult:
        try:
            return self._resolver.resolve(presentation, prompt)
        except SlideResolutionError as exc:
            raise AgenticValidationError(str(exc)) from exc

    def _build_context_bundle(
        self,
        *,
        slides: list[SlideModel],
        target_slide_id: str,
    ) -> list[SlideModel]:
        index_by_id = {slide.id: idx for idx, slide in enumerate(slides)}
        target_index = index_by_id.get(target_slide_id)
        if target_index is None:
            raise AgenticValidationError(f"Слайд {target_slide_id} не найден")

        bundle_indexes = [idx for idx in (target_index - 1, target_index, target_index + 1) if 0 <= idx < len(slides)]
        return [slides[idx] for idx in bundle_indexes]

    def _require_runtime(self) -> AgentRuntime:
        if self._runtime.is_available():
            return self._runtime
        raise AgenticRuntimeError(f"Agent runtime '{self._runtime.name}' недоступен")
