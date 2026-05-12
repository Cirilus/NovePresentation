from __future__ import annotations

import time
from typing import Literal

from loguru import logger
from pydantic import BaseModel, Field

from app.domain.models import (
    AddTextElementCommand,
    BrandbookProfile,
    DeleteElementCommand,
    SetChartTitleCommand,
    SetGeometryCommand,
    SetShapeStyleCommand,
    SetTableCellTextCommand,
    SetTextCommand,
    SetTextStyleCommand,
    SlideElement,
    SlideModel,
)
from app.services.agentic.contracts import (
    AgentRuntime,
    BrandbookExtractionInput,
    BrandbookExtractionResult,
    PromptEditInput,
    PromptEditResult,
    SlideResolutionCandidate,
    SlideResolutionInput,
    SlideResolutionOutput,
)
from app.services.agentic.llm import AgnoLLMProvider


class _AgnoBrandbookSchema(BaseModel):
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
    confidence: float = Field(default=0.0)


class _AgnoElementEditSchema(BaseModel):
    element_id: str | None = None
    mode: Literal["replace", "append", "new", "delete"] = "replace"
    text: str = ""
    name: str | None = None
    x: float | None = Field(default=None, ge=0.0, le=1.0)
    y: float | None = Field(default=None, ge=0.0, le=1.0)
    width: float | None = Field(default=None, gt=0.0, le=1.0)
    height: float | None = Field(default=None, gt=0.0, le=1.0)


class _AgnoTableCellEditSchema(BaseModel):
    element_id: str
    row: int = Field(ge=0)
    col: int = Field(ge=0)
    text: str


class _AgnoChartEditSchema(BaseModel):
    element_id: str
    title: str


class _AgnoStyleEditSchema(BaseModel):
    element_id: str
    fill_color_hex: str | None = None
    line_color_hex: str | None = None
    line_width_pt: float | None = Field(default=None, gt=0.0, le=32.0)
    font_name: str | None = None
    font_size_pt: float | None = Field(default=None, gt=1.0, le=200.0)
    bold: bool | None = None
    italic: bool | None = None
    color_hex: str | None = None


class _AgnoEditSchema(BaseModel):
    title: str | None = None
    content: str | None = None
    element_edits: list[_AgnoElementEditSchema] = Field(default_factory=list)
    table_cell_edits: list[_AgnoTableCellEditSchema] = Field(default_factory=list)
    chart_edits: list[_AgnoChartEditSchema] = Field(default_factory=list)
    style_edits: list[_AgnoStyleEditSchema] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class _AgnoSlideResolutionSchema(BaseModel):
    status: Literal["resolved", "ambiguous", "not_found"] = "resolved"
    request_mode: Literal["singular", "plural"] = "singular"
    selected_slide_indexes: list[int] = Field(default_factory=list)
    strategy: Literal["ordinal", "range", "pattern", "title", "semantic", "mixed", "none"] = "none"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reason: str | None = None
    clarification_request: str | None = None


class AgnoAgentRuntime(AgentRuntime):
    name = "agno"

    def __init__(
        self,
        model_id: str,
        llm_provider: AgnoLLMProvider,
        max_retries: int = 2,
        retry_initial_delay_seconds: float = 4.0,
        retry_backoff_factor: float = 2.0,
        use_context_agent_on_edit: bool = True,
    ) -> None:
        self._model_id = model_id
        self._llm_provider = llm_provider
        self._max_retries = max(0, max_retries)
        self._retry_initial_delay_seconds = max(0.1, retry_initial_delay_seconds)
        self._retry_backoff_factor = max(1.0, retry_backoff_factor)
        self._use_context_agent_on_edit = use_context_agent_on_edit
        self._availability_error: str | None = None

    def is_available(self) -> bool:
        try:
            import agno  # noqa: F401
            self._llm_provider.validate_configuration()
        except Exception as exc:
            self._availability_error = str(exc)
            logger.exception("Agno runtime unavailable: {}", exc)
            return False
        self._availability_error = None
        return True

    @property
    def availability_error(self) -> str | None:
        return self._availability_error

    def resolve_slide_targets(self, payload: SlideResolutionInput) -> SlideResolutionOutput:
        from agno.agent import Agent

        resolver_agent = Agent(
            name="Slide Target Resolver",
            model=self._build_model(),
            instructions=[
                "Ты определяешь, какие слайды пользователь хочет изменить в презентации.",
                "Используй только номера слайдов из каталога.",
                "Сначала учитывай явные указания пользователя: номера, диапазоны, первый/последний, четные/нечетные, все/несколько.",
                "Если явных указаний нет, используй заголовки, затем смысл запроса и semantic candidates.",
                "Если запрос про один слайд, верни ровно один номер или status='ambiguous'.",
                "Если запрос явно про несколько слайдов, верни все релевантные номера.",
                "Если подходящих слайдов нет, верни status='not_found'.",
                "Не изменяй каталог и не придумывай номера, которых нет.",
                "Отвечай строго по схеме.",
            ],
            response_model=_AgnoSlideResolutionSchema,
            markdown=False,
        )

        response = self._run_agent_with_retry(
            resolver_agent,
            self._build_slide_resolution_prompt(payload),
            operation="slide_resolution",
        )
        content = response.content
        if not isinstance(content, _AgnoSlideResolutionSchema):
            raise ValueError("Agno вернул неожиданный формат slide resolution")

        total_slides = len(payload.slides)
        selected_indexes = sorted(
            {
                index
                for index in content.selected_slide_indexes
                if 1 <= index <= total_slides
            }
        )

        trace = [
            f"slide_resolver(agno): status={content.status}",
            f"slide_resolver(agno): request_mode={content.request_mode}",
            f"slide_resolver(agno): strategy={content.strategy}",
            f"slide_resolver(agno): confidence={content.confidence:.3f}",
        ]
        if content.reason:
            trace.append(f"slide_resolver(agno): reason={content.reason}")
        if content.clarification_request:
            trace.append(f"slide_resolver(agno): clarification={content.clarification_request}")
        if selected_indexes != sorted(set(content.selected_slide_indexes)):
            trace.append(
                "slide_resolver(agno): invalid_or_duplicate_indexes_filtered="
                f"{content.selected_slide_indexes}"
            )

        return SlideResolutionOutput(
            status=content.status,
            request_mode=content.request_mode,
            selected_slide_indexes=selected_indexes,
            strategy=content.strategy,
            confidence=max(0.0, min(1.0, float(content.confidence))),
            reason=content.reason,
            clarification_request=content.clarification_request,
            trace=trace,
        )

    def extract_brandbook(self, payload: BrandbookExtractionInput) -> BrandbookExtractionResult:
        from agno.agent import Agent

        style_agent = Agent(
            name="Style Analyst",
            model=self._build_model(),
            instructions=[
                "Ты анализируешь презентации и извлекаешь корпоративный стиль.",
                "Определи палитру, шрифты, тональность, композиционные паттерны и правила.",
                "Отвечай строго структурой схемы ответа.",
            ],
            response_model=_AgnoBrandbookSchema,
            markdown=False,
        )

        compact_summary = self._compact_slide_summary(payload)
        response = self._run_agent_with_retry(
            style_agent,
            "Извлеки brandbook на основе структуры слайдов:\n" + compact_summary,
            operation="brandbook_extraction",
        )

        content = response.content
        if isinstance(content, _AgnoBrandbookSchema):
            brandbook = BrandbookProfile(
                primary_colors=content.primary_colors,
                accent_colors=content.accent_colors,
                background_colors=content.background_colors,
                font_families=content.font_families,
                headline_font=content.headline_font,
                body_font=content.body_font,
                tone_keywords=content.tone_keywords,
                layout_principles=content.layout_principles,
                chart_style_hints=content.chart_style_hints,
                icon_style_hints=content.icon_style_hints,
                imagery_style_hints=content.imagery_style_hints,
                do_rules=content.do_rules,
                dont_rules=content.dont_rules,
                confidence=max(0.0, min(1.0, float(content.confidence))),
                source="llm",
            )
            return BrandbookExtractionResult(
                brandbook=brandbook,
                trace=["style_agent(agno): brandbook извлечен моделью"],
            )

        raise ValueError("Agno вернул неожиданный формат brandbook")

    def compose_edit(self, payload: PromptEditInput) -> PromptEditResult:
        from agno.agent import Agent

        editor_agent = Agent(
            name="Slide Editor Agent",
            model=self._build_model(),
            instructions=[
                "Сгенерируй редактирование слайда по prompt с учетом контекста и brandbook.",
                "Приоритет: редактируй существующие текстовые блоки через element_edits с element_id.",
                "Для таблиц используй table_cell_edits.",
                "Для диаграмм используй chart_edits (обновление title).",
                "Для стилей используй style_edits (fill/line/text style).",
                "Дополнительно разрешено менять геометрию любых элементов (x/y/width/height).",
                "Удаление элемента допускается через mode='delete'.",
                "Новые текстовые блоки (mode='new') добавляй только при необходимости.",
                "title используй для обновления заголовка слайда.",
                "Отвечай строго по схеме ответа.",
            ],
            response_model=_AgnoEditSchema,
            markdown=False,
        )

        context_summary = ""
        if self._use_context_agent_on_edit:
            context_agent = Agent(
                name="Context Agent",
                model=self._build_model(),
                instructions=[
                    "Суммаризуй структуру презентации и текущий контекст для редактирования.",
                    "Соблюдай деловой корпоративный стиль.",
                    "Верни короткий рабочий анализ для другого агента-редактора.",
                ],
                markdown=False,
            )
            context_response = self._run_agent_with_retry(
                context_agent,
                self._build_context_prompt(payload),
                operation="edit_context",
            )
            context_summary = self._stringify_content(context_response.content)

        prompt = self._build_edit_prompt(payload)
        if context_summary:
            prompt = "\n\n".join(
                [
                    prompt,
                    "CONTEXT_ANALYSIS:",
                    context_summary,
                ]
            )

        response = self._run_agent_with_retry(
            editor_agent,
            prompt,
            operation="edit_commands",
        )

        content = response.content
        if not isinstance(content, _AgnoEditSchema):
            raise ValueError("Agno вернул неожиданный формат edit результата")

        commands, mapping_trace = self._build_commands_from_edit_result(payload, content)
        trace = [
            (
                "context_agent(agno): подготовлен контекст редактирования"
                if self._use_context_agent_on_edit
                else "context_agent(agno): skipped_by_config"
            ),
            "editor_agent(agno): сгенерированы структурированные правки",
            *mapping_trace,
        ]
        if isinstance(content.notes, list):
            trace.extend([f"note: {item}" for item in content.notes[:4]])

        return PromptEditResult(commands=commands, trace=trace)

    def _build_context_prompt(self, payload: PromptEditInput) -> str:
        lines = [
            f"PROMPT: {payload.prompt}",
            f"TARGET_SLIDE: {payload.target_slide.id}",
            "TARGET_SLIDE_SUMMARY:",
        ]
        lines.extend(self._describe_slide(payload.target_slide, include_elements=True))

        if payload.context_slides:
            lines.append("LOCAL_CONTEXT_SLIDES:")
            for slide in payload.context_slides[:4]:
                lines.extend(self._describe_slide(slide))

        if payload.brandbook is not None:
            lines.extend(
                [
                    "PRESENTATION_BRANDBOOK:",
                    f"- primary_colors={payload.brandbook.primary_colors[:5]}",
                    f"- accent_colors={payload.brandbook.accent_colors[:5]}",
                    f"- fonts={payload.brandbook.font_families[:5]}",
                    f"- tone_keywords={payload.brandbook.tone_keywords[:5]}",
                    f"- layout_principles={payload.brandbook.layout_principles[:5]}",
                    f"- do_rules={payload.brandbook.do_rules[:5]}",
                    f"- dont_rules={payload.brandbook.dont_rules[:5]}",
                ]
            )

        lines.extend(
            [
                "TASK:",
                "- Кратко опиши, что важно сохранить на целевом слайде.",
                "- Учитывай соседние слайды как локальный контекст секции.",
                "- Выдели ограничения по стилю и композиции.",
                "- Предложи стратегию точечных правок без генерации финальной JSON-схемы.",
            ]
        )
        return "\n".join(lines)

    def _build_commands_from_edit_result(
        self,
        payload: PromptEditInput,
        result: _AgnoEditSchema,
    ) -> tuple[
        list[
            SetTextCommand
            | AddTextElementCommand
            | SetGeometryCommand
            | DeleteElementCommand
            | SetTableCellTextCommand
            | SetChartTitleCommand
            | SetShapeStyleCommand
            | SetTextStyleCommand
        ],
        list[str],
    ]:
        elements = self._slide_elements(payload.target_slide.elements)
        element_map = {item.id: item for item in elements}
        editable_map = {item.id: item for item in elements if self._is_text_editable(item)}

        trace: list[str] = []
        commands: list[
            SetTextCommand
            | AddTextElementCommand
            | SetGeometryCommand
            | DeleteElementCommand
            | SetTableCellTextCommand
            | SetChartTitleCommand
            | SetShapeStyleCommand
            | SetTextStyleCommand
        ] = []
        used_element_ids: set[str] = set()

        title_candidate = self._select_title_element(elements)
        if result.title and title_candidate is not None and self._is_text_editable(title_candidate):
            commands.append(
                SetTextCommand(
                    type="set_text",
                    slide_id=payload.target_slide.id,
                    element_id=title_candidate.id,
                    text=result.title,
                )
            )
            used_element_ids.add(title_candidate.id)
            trace.append(f"mapped: title -> {title_candidate.id}")

        for idx, edit in enumerate(result.element_edits[:30]):
            target = element_map.get(edit.element_id or "") if edit.element_id else None

            if edit.mode == "delete":
                if target is None:
                    trace.append(f"skip: delete unknown element_id={edit.element_id}")
                    continue
                commands.append(
                    DeleteElementCommand(
                        type="delete_element",
                        slide_id=payload.target_slide.id,
                        element_id=target.id,
                    )
                )
                used_element_ids.add(target.id)
                trace.append(f"mapped: delete -> {target.id}")
                continue

            if edit.mode == "new" or target is None:
                text = edit.text.strip()
                if not text:
                    if edit.mode == "new":
                        trace.append("skip: new without text")
                    else:
                        trace.append(f"skip: unknown element_id={edit.element_id}")
                    continue

                x = self._clamp(edit.x if edit.x is not None else 0.08)
                y = self._clamp(edit.y if edit.y is not None else min(0.24 + idx * 0.12, 0.88))
                width = self._clamp(edit.width if edit.width is not None else 0.84, min_value=0.05)
                height = self._clamp(edit.height if edit.height is not None else 0.14, min_value=0.05)
                x = min(x, max(0.0, 1.0 - width))
                y = min(y, max(0.0, 1.0 - height))

                commands.append(
                    AddTextElementCommand(
                        type="add_text_element",
                        slide_id=payload.target_slide.id,
                        text=text,
                        x=x,
                        y=y,
                        width=width,
                        height=height,
                        name=edit.name or "AI Prompt Edit",
                    )
                )
                trace.append("mapped: new -> add_text_element")
                continue

            if self._has_geometry_update(edit):
                width = self._clamp(edit.width if edit.width is not None else target.width, min_value=0.01)
                height = self._clamp(edit.height if edit.height is not None else target.height, min_value=0.01)
                x = self._clamp(edit.x if edit.x is not None else target.x)
                y = self._clamp(edit.y if edit.y is not None else target.y)
                x = min(x, max(0.0, 1.0 - width))
                y = min(y, max(0.0, 1.0 - height))

                commands.append(
                    SetGeometryCommand(
                        type="set_geometry",
                        slide_id=payload.target_slide.id,
                        element_id=target.id,
                        x=x,
                        y=y,
                        width=width,
                        height=height,
                    )
                )
                trace.append(f"mapped: geometry -> {target.id}")

            text = edit.text.strip()
            if not text:
                continue

            editable_target = editable_map.get(target.id)
            if editable_target is None:
                trace.append(f"skip: text update for non-editable element {target.id}")
                continue

            updated_text = text
            if edit.mode == "append" and editable_target.text.strip():
                updated_text = f"{editable_target.text.rstrip()}\n{text}"

            commands.append(
                SetTextCommand(
                    type="set_text",
                    slide_id=payload.target_slide.id,
                    element_id=editable_target.id,
                    text=updated_text,
                )
            )
            used_element_ids.add(editable_target.id)
            trace.append(f"mapped: text[{edit.mode}] -> {editable_target.id}")

        for table_edit in result.table_cell_edits[:50]:
            target = element_map.get(table_edit.element_id)
            if target is None:
                trace.append(f"skip: table unknown element_id={table_edit.element_id}")
                continue
            commands.append(
                SetTableCellTextCommand(
                    type="set_table_cell_text",
                    slide_id=payload.target_slide.id,
                    element_id=target.id,
                    row=table_edit.row,
                    col=table_edit.col,
                    text=table_edit.text,
                )
            )
            trace.append(f"mapped: table_cell -> {target.id}[{table_edit.row},{table_edit.col}]")

        for chart_edit in result.chart_edits[:20]:
            target = element_map.get(chart_edit.element_id)
            if target is None:
                trace.append(f"skip: chart unknown element_id={chart_edit.element_id}")
                continue
            commands.append(
                SetChartTitleCommand(
                    type="set_chart_title",
                    slide_id=payload.target_slide.id,
                    element_id=target.id,
                    title=chart_edit.title,
                )
            )
            trace.append(f"mapped: chart_title -> {target.id}")

        for style_edit in result.style_edits[:50]:
            target = element_map.get(style_edit.element_id)
            if target is None:
                trace.append(f"skip: style unknown element_id={style_edit.element_id}")
                continue

            fill_hex = self._normalize_hex_color(style_edit.fill_color_hex)
            line_hex = self._normalize_hex_color(style_edit.line_color_hex)
            text_hex = self._normalize_hex_color(style_edit.color_hex)

            if fill_hex is not None or line_hex is not None or style_edit.line_width_pt is not None:
                commands.append(
                    SetShapeStyleCommand(
                        type="set_shape_style",
                        slide_id=payload.target_slide.id,
                        element_id=target.id,
                        fill_color_hex=fill_hex,
                        line_color_hex=line_hex,
                        line_width_pt=style_edit.line_width_pt,
                    )
                )
                trace.append(f"mapped: shape_style -> {target.id}")

            if any(
                value is not None
                for value in (
                    style_edit.font_name,
                    style_edit.font_size_pt,
                    style_edit.bold,
                    style_edit.italic,
                    text_hex,
                )
            ):
                if not self._has_text_frame(target):
                    trace.append(f"skip: text_style for non-text element {target.id}")
                else:
                    commands.append(
                        SetTextStyleCommand(
                            type="set_text_style",
                            slide_id=payload.target_slide.id,
                            element_id=target.id,
                            font_name=style_edit.font_name,
                            font_size_pt=style_edit.font_size_pt,
                            bold=style_edit.bold,
                            italic=style_edit.italic,
                            color_hex=text_hex,
                        )
                    )
                    trace.append(f"mapped: text_style -> {target.id}")

        if not commands and result.content:
            fallback_target = self._select_body_element(elements, used_element_ids)
            if fallback_target is not None and self._is_text_editable(fallback_target):
                commands.append(
                    SetTextCommand(
                        type="set_text",
                        slide_id=payload.target_slide.id,
                        element_id=fallback_target.id,
                        text=result.content,
                    )
                )
                trace.append(f"fallback: content -> {fallback_target.id}")
            else:
                commands.append(
                    AddTextElementCommand(
                        type="add_text_element",
                        slide_id=payload.target_slide.id,
                        text=result.content,
                        x=0.08,
                        y=0.24,
                        width=0.84,
                        height=0.62,
                        name="AI Prompt Edit",
                    )
                )
                trace.append("fallback: content -> add_text_element")

        return commands, trace

    def _run_agent_with_retry(self, agent, prompt: str, *, operation: str):
        delay = self._retry_initial_delay_seconds
        for attempt in range(self._max_retries + 1):
            try:
                return agent.run(prompt)
            except Exception as exc:
                if not self._is_rate_limit_error(exc) or attempt >= self._max_retries:
                    raise

                logger.warning(
                    "Agno provider rate limited during '{}'; retrying in {:.1f}s ({}/{})",
                    operation,
                    delay,
                    attempt + 1,
                    self._max_retries,
                )
                time.sleep(delay)
                delay *= self._retry_backoff_factor

        raise RuntimeError("unreachable retry state")

    def _is_rate_limit_error(self, exc: Exception) -> bool:
        status_code = getattr(exc, "status_code", None)
        if status_code == 429:
            return True

        response = getattr(exc, "response", None)
        response_status_code = getattr(response, "status_code", None)
        if response_status_code == 429:
            return True

        text = f"{type(exc).__name__}: {exc}".lower()
        return any(
            marker in text
            for marker in (
                "429",
                "too many requests",
                "resource_exhausted",
                "rate limit",
            )
        )

    def _build_model(self):
        return self._llm_provider.create_model(self._model_id)

    def _build_slide_resolution_prompt(self, payload: SlideResolutionInput) -> str:
        catalog_lines = ["SLIDE_CATALOG:"]
        for slide in payload.slides:
            preview = self._slide_preview_text(slide)
            catalog_lines.append(
                "- "
                f"index={slide.index}; id={slide.id}; title={slide.title or '-'}; "
                f"preview={preview!r}; elements={len(slide.elements)}"
            )

        semantic_lines = ["SEMANTIC_CANDIDATES:"]
        if payload.semantic_candidates:
            for candidate in payload.semantic_candidates:
                semantic_lines.append(self._format_resolution_candidate(candidate))
        else:
            semantic_lines.append("- none")

        return "\n".join(
            [
                f"USER_REQUEST: {payload.prompt}",
                *catalog_lines,
                *semantic_lines,
                "RULES:",
                "- Верни selected_slide_indexes в 1-based нумерации.",
                "- Если запрос про один слайд и есть несколько почти равных вариантов, верни status='ambiguous'.",
                "- Если запрос явно указывает несколько слайдов, request_mode='plural'.",
                "- Если пользователь ссылается на заголовок или смысл, выбери наиболее подходящие номера по каталогу и semantic candidates.",
                "- Не используй id в качестве ответа, только номера слайдов.",
            ]
        )

    def _stringify_content(self, content: object) -> str:
        if content is None:
            return ""
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, BaseModel):
            return content.model_dump_json(indent=2)
        return str(content).strip()

    def _compact_slide_summary(self, payload: BrandbookExtractionInput) -> str:
        lines = [
            f"source_id={payload.source_id}",
            f"source_name={payload.source_name}",
            f"slides={len(payload.slides)}",
        ]
        for slide in payload.slides[:12]:
            lines.append(f"- {slide.id}: title={slide.title or '-'}; elements={len(slide.elements)}")
            for element in slide.elements[:8]:
                lines.append(
                    f"  * {element.id} kind={element.kind} text={element.text[:80]!r} metadata={element.metadata}"
                )
        return "\n".join(lines)

    def _build_edit_prompt(self, payload: PromptEditInput) -> str:
        context_titles = [item.title for item in payload.context_slides if item.title]

        brandbook_hint = "none"
        if payload.brandbook:
            brandbook_hint = (
                f"colors={payload.brandbook.primary_colors[:2]}; "
                f"fonts={payload.brandbook.font_families[:3]}; "
                f"tone={payload.brandbook.tone_keywords[:3]}"
            )

        elements = self._slide_elements(payload.target_slide.elements)
        element_lines = ["TARGET_ELEMENTS:"]
        if elements:
            for item in elements[:40]:
                snippet = item.text.replace("\n", " ").strip()[:120]
                editable = self._is_text_editable(item)
                table_rows = item.metadata.get("table_rows")
                table_cols = item.metadata.get("table_cols")
                chart_series = item.metadata.get("chart_series_count")
                element_lines.append(
                    "- "
                    f"id={item.id}; kind={item.kind}; editable_text={editable}; "
                    f"name={item.name}; box=({item.x:.3f},{item.y:.3f},{item.width:.3f},{item.height:.3f}); "
                    f"table={table_rows}x{table_cols}; chart_series={chart_series}; text={snippet!r}"
                )
        else:
            element_lines.append("- none")

        return "\n".join(
            [
                f"PROMPT: {payload.prompt}",
                f"TARGET_SLIDE: {payload.target_slide.id}",
                f"LOCAL_CONTEXT_TITLES: {context_titles}",
                f"PRESENTATION_BRANDBOOK: {brandbook_hint}",
                *element_lines,
                "OUTPUT_RULES:",
                "- Для правки текста существующего блока используй element_edits с существующим element_id.",
                "- Для геометрии существующего блока укажи x/y/width/height (любой kind).",
                "- Для таблиц используй table_cell_edits (row/col/text).",
                "- Для диаграмм используй chart_edits (title).",
                "- Для стилей используй style_edits.",
                "- Для удаления блока используй mode='delete' и element_id.",
                "- Для добавления нового текстового блока используй mode='new' и text.",
                "- Не выдумывай element_id, используй только из TARGET_ELEMENTS.",
            ]
        )

    def _describe_slide(self, slide: SlideModel, *, include_elements: bool = False) -> list[str]:
        lines = [f"- slide_id={slide.id}; title={slide.title or '-'}; elements={len(slide.elements)}"]
        if include_elements:
            for item in self._slide_elements(slide.elements)[:20]:
                snippet = item.text.replace("\n", " ").strip()[:120]
                lines.append(
                    "  * "
                    f"id={item.id}; kind={item.kind}; name={item.name}; "
                    f"box=({item.x:.3f},{item.y:.3f},{item.width:.3f},{item.height:.3f}); "
                    f"text={snippet!r}"
                )
        return lines

    def _slide_elements(self, elements: list[SlideElement]) -> list[SlideElement]:
        return sorted(elements, key=lambda item: (item.y, item.x, item.id))

    def _slide_preview_text(self, slide: SlideModel) -> str:
        text_chunks: list[str] = []
        if slide.title:
            text_chunks.append(slide.title.strip())
        for item in self._slide_elements(slide.elements):
            if item.text.strip():
                text_chunks.append(" ".join(item.text.split()))
            if len(" ".join(text_chunks)) >= 220:
                break
        preview = " | ".join(chunk for chunk in text_chunks if chunk) or "-"
        return preview[:220]

    def _format_resolution_candidate(self, candidate: SlideResolutionCandidate) -> str:
        score_text = f"{candidate.score:.3f}" if candidate.score is not None else "-"
        return (
            "- "
            f"index={candidate.slide_index}; id={candidate.slide_id}; "
            f"score={score_text}; title={candidate.title or '-'}; "
            f"preview={(candidate.preview_text or '-')!r}; "
            f"signals={candidate.matched_signals[:5]}"
        )

    def _is_text_editable(self, element: SlideElement) -> bool:
        return element.kind == "text" and "text" in element.editable_fields

    def _has_text_frame(self, element: SlideElement) -> bool:
        return bool(element.metadata.get("has_text_frame")) or self._is_text_editable(element)

    def _has_geometry_update(self, edit: _AgnoElementEditSchema) -> bool:
        return any(value is not None for value in (edit.x, edit.y, edit.width, edit.height))

    def _select_title_element(self, elements: list[SlideElement]) -> SlideElement | None:
        for item in elements:
            if self._is_text_editable(item):
                return item
        return None

    def _select_body_element(
        self,
        elements: list[SlideElement],
        used_element_ids: set[str],
    ) -> SlideElement | None:
        for item in elements:
            if item.id in used_element_ids:
                continue
            if self._is_text_editable(item):
                return item
        for item in elements:
            if self._is_text_editable(item):
                return item
        return None

    def _normalize_hex_color(self, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lstrip("#").upper()
        if len(normalized) != 6 or any(item not in "0123456789ABCDEF" for item in normalized):
            return None
        return f"#{normalized}"

    def _clamp(self, value: float, min_value: float = 0.0, max_value: float = 1.0) -> float:
        return max(min_value, min(max_value, value))
