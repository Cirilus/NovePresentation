from __future__ import annotations

from io import BytesIO

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
from loguru import logger

from app.domain.models import (
    AddSlideCommand,
    AddTextElementCommand,
    CommandExecutionResult,
    DeleteElementCommand,
    MoveElementCommand,
    PresentationCommand,
    PresentationDocument,
    ResizeElementCommand,
    SetChartTitleCommand,
    SetGeometryCommand,
    SetShapeStyleCommand,
    SetTableCellTextCommand,
    SetTextCommand,
    SetTextStyleCommand,
)
from app.services.presentation_service import PresentationService


def _truncate_text(value: str | None, limit: int = 160) -> str | None:
    if value is None:
        return None
    compact = " ".join(value.split())
    if len(compact) <= limit:
        return compact
    return f"{compact[: limit - 3]}..."


def _command_debug_payload(command: PresentationCommand) -> dict[str, object]:
    payload: dict[str, object] = {"type": command.type}

    if isinstance(command, AddSlideCommand):
        title = _truncate_text(command.title)
        if title is not None:
            payload["title_preview"] = title
        return payload

    payload["slide_id"] = command.slide_id

    if isinstance(command, AddTextElementCommand):
        payload.update(
            {
                "name": command.name,
                "text_preview": _truncate_text(command.text),
                "x": command.x,
                "y": command.y,
                "width": command.width,
                "height": command.height,
            }
        )
        return payload

    payload["element_id"] = command.element_id

    if isinstance(command, SetTextCommand):
        payload["text_preview"] = _truncate_text(command.text)
    elif isinstance(command, MoveElementCommand):
        payload.update({"x": command.x, "y": command.y})
    elif isinstance(command, ResizeElementCommand):
        payload.update({"width": command.width, "height": command.height})
    elif isinstance(command, SetGeometryCommand):
        payload.update(
            {
                "x": command.x,
                "y": command.y,
                "width": command.width,
                "height": command.height,
            }
        )
    elif isinstance(command, SetTableCellTextCommand):
        payload.update(
            {
                "row": command.row,
                "col": command.col,
                "text_preview": _truncate_text(command.text),
            }
        )
    elif isinstance(command, SetChartTitleCommand):
        payload["title_preview"] = _truncate_text(command.title)
    elif isinstance(command, SetShapeStyleCommand):
        payload.update(
            {
                "fill_color_hex": command.fill_color_hex,
                "line_color_hex": command.line_color_hex,
                "line_width_pt": command.line_width_pt,
            }
        )
    elif isinstance(command, SetTextStyleCommand):
        payload.update(
            {
                "font_name": command.font_name,
                "font_size_pt": command.font_size_pt,
                "bold": command.bold,
                "italic": command.italic,
                "color_hex": command.color_hex,
            }
        )

    return payload


def _result_debug_payload(result: CommandExecutionResult) -> dict[str, object]:
    return result.model_dump(exclude_none=True)


class CommandValidationError(Exception):
    pass


class CommandSlideNotFoundError(Exception):
    pass


class CommandElementNotFoundError(Exception):
    pass


class PresentationCommandService:
    def __init__(self, presentation_service: PresentationService) -> None:
        self._presentation_service = presentation_service

    def apply_commands(
        self,
        presentation_id: str,
        commands: list[PresentationCommand],
        *,
        user_id: str | None = None,
        reason: str = "presentation.commands.applied",
    ) -> tuple[PresentationDocument, list[CommandExecutionResult]]:
        source_binary = self._presentation_service.get_source_file(presentation_id)

        presentation = Presentation(BytesIO(source_binary))
        slide_width = max(int(presentation.slide_width), 1)
        slide_height = max(int(presentation.slide_height), 1)

        log = logger.bind(
            presentation_id=presentation_id,
            reason=reason,
            user_id=user_id,
        )
        log.debug(
            "Applying presentation command batch: {}",
            {
                "command_count": len(commands),
                "commands": [_command_debug_payload(command) for command in commands],
            },
        )

        results: list[CommandExecutionResult] = []

        for command in commands:
            log.debug("Applying presentation command: {}", _command_debug_payload(command))
            if isinstance(command, SetTextCommand):
                slide = self._get_slide(presentation, command.slide_id)
                shape = self._get_shape(slide, command.element_id)

                if not shape.has_text_frame:
                    raise CommandValidationError(
                        f"Element {command.element_id} has no text frame"
                    )

                shape.text = command.text
                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        element_id=command.element_id,
                    )
                )
                continue

            if isinstance(command, MoveElementCommand):
                slide = self._get_slide(presentation, command.slide_id)
                shape = self._get_shape(slide, command.element_id)

                width_norm = self._normalize(int(shape.width), slide_width)
                height_norm = self._normalize(int(shape.height), slide_height)

                x = self._clamp(command.x, max_value=max(0.0, 1.0 - width_norm))
                y = self._clamp(command.y, max_value=max(0.0, 1.0 - height_norm))

                shape.left = self._to_emu(x, slide_width)
                shape.top = self._to_emu(y, slide_height)

                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        element_id=command.element_id,
                    )
                )
                continue

            if isinstance(command, ResizeElementCommand):
                slide = self._get_slide(presentation, command.slide_id)
                shape = self._get_shape(slide, command.element_id)

                x = self._normalize(int(shape.left), slide_width)
                y = self._normalize(int(shape.top), slide_height)

                width = self._clamp(command.width, min_value=0.01)
                height = self._clamp(command.height, min_value=0.01)

                width = min(width, max(0.01, 1.0 - x))
                height = min(height, max(0.01, 1.0 - y))

                shape.width = self._to_emu(width, slide_width)
                shape.height = self._to_emu(height, slide_height)

                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        element_id=command.element_id,
                    )
                )
                continue

            if isinstance(command, SetGeometryCommand):
                slide = self._get_slide(presentation, command.slide_id)
                shape = self._get_shape(slide, command.element_id)

                width = self._clamp(command.width, min_value=0.01)
                height = self._clamp(command.height, min_value=0.01)

                x = self._clamp(command.x, max_value=max(0.0, 1.0 - width))
                y = self._clamp(command.y, max_value=max(0.0, 1.0 - height))

                shape.left = self._to_emu(x, slide_width)
                shape.top = self._to_emu(y, slide_height)
                shape.width = self._to_emu(width, slide_width)
                shape.height = self._to_emu(height, slide_height)

                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        element_id=command.element_id,
                    )
                )
                continue

            if isinstance(command, AddTextElementCommand):
                slide = self._get_slide(presentation, command.slide_id)

                width = self._clamp(command.width, min_value=0.01)
                height = self._clamp(command.height, min_value=0.01)
                x = self._clamp(command.x, max_value=max(0.0, 1.0 - width))
                y = self._clamp(command.y, max_value=max(0.0, 1.0 - height))

                shape = slide.shapes.add_textbox(
                    self._to_emu(x, slide_width),
                    self._to_emu(y, slide_height),
                    self._to_emu(width, slide_width),
                    self._to_emu(height, slide_height),
                )
                if command.name:
                    shape.name = command.name
                shape.text = command.text

                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        created_element_id=f"shape-{shape.shape_id}",
                    )
                )
                continue

            if isinstance(command, AddSlideCommand):
                new_slide = presentation.slides.add_slide(presentation.slide_layouts[6])
                created_slide_id = f"slide-{len(presentation.slides)}"

                title_text = (command.title or "").strip()
                if title_text:
                    title_box = new_slide.shapes.add_textbox(
                        Inches(0.8),
                        Inches(0.8),
                        Inches(11.2),
                        Inches(0.9),
                    )
                    title_frame = title_box.text_frame
                    title_frame.text = title_text
                    title_frame.paragraphs[0].font.size = Pt(32)
                    title_frame.paragraphs[0].font.bold = True

                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=created_slide_id,
                        created_slide_id=created_slide_id,
                    )
                )
                continue

            if isinstance(command, SetTableCellTextCommand):
                slide = self._get_slide(presentation, command.slide_id)
                shape = self._get_shape(slide, command.element_id)
                if not shape.has_table:
                    raise CommandValidationError(f"Element {command.element_id} has no table")

                table = shape.table
                if command.row >= len(table.rows) or command.col >= len(table.columns):
                    raise CommandValidationError(
                        f"Table cell out of range: row={command.row}, col={command.col}"
                    )

                table.cell(command.row, command.col).text = command.text
                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        element_id=command.element_id,
                    )
                )
                continue

            if isinstance(command, SetChartTitleCommand):
                slide = self._get_slide(presentation, command.slide_id)
                shape = self._get_shape(slide, command.element_id)
                if not shape.has_chart:
                    raise CommandValidationError(f"Element {command.element_id} has no chart")

                chart = shape.chart
                chart.has_title = True
                chart.chart_title.text_frame.text = command.title
                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        element_id=command.element_id,
                    )
                )
                continue

            if isinstance(command, SetShapeStyleCommand):
                slide = self._get_slide(presentation, command.slide_id)
                shape = self._get_shape(slide, command.element_id)

                if command.fill_color_hex:
                    fill_hex = self._normalize_hex_color(command.fill_color_hex)
                    shape.fill.solid()
                    shape.fill.fore_color.rgb = RGBColor.from_string(fill_hex)

                if command.line_color_hex or command.line_width_pt is not None:
                    if command.line_color_hex:
                        line_hex = self._normalize_hex_color(command.line_color_hex)
                        shape.line.fill.solid()
                        shape.line.fill.fore_color.rgb = RGBColor.from_string(line_hex)
                    if command.line_width_pt is not None:
                        shape.line.width = Pt(command.line_width_pt)

                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        element_id=command.element_id,
                    )
                )
                continue

            if isinstance(command, SetTextStyleCommand):
                slide = self._get_slide(presentation, command.slide_id)
                shape = self._get_shape(slide, command.element_id)
                if not shape.has_text_frame:
                    raise CommandValidationError(f"Element {command.element_id} has no text frame")

                color_hex = (
                    self._normalize_hex_color(command.color_hex)
                    if command.color_hex is not None
                    else None
                )

                for paragraph in shape.text_frame.paragraphs:
                    self._apply_font_style(
                        paragraph.font,
                        font_name=command.font_name,
                        font_size_pt=command.font_size_pt,
                        bold=command.bold,
                        italic=command.italic,
                        color_hex=color_hex,
                    )
                    for run in paragraph.runs:
                        self._apply_font_style(
                            run.font,
                            font_name=command.font_name,
                            font_size_pt=command.font_size_pt,
                            bold=command.bold,
                            italic=command.italic,
                            color_hex=color_hex,
                        )

                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        element_id=command.element_id,
                    )
                )
                continue

            if isinstance(command, DeleteElementCommand):
                slide = self._get_slide(presentation, command.slide_id)
                shape = self._get_shape(slide, command.element_id)
                self._remove_shape(shape)
                results.append(
                    CommandExecutionResult(
                        type=command.type,
                        slide_id=command.slide_id,
                        element_id=command.element_id,
                    )
                )
                continue

            raise CommandValidationError("Unsupported command type")

        output = BytesIO()
        presentation.save(output)
        updated = self._presentation_service.replace_from_binary(
            presentation_id,
            output.getvalue(),
            user_id=user_id,
            reason=reason,
        )
        log.debug(
            "Applied presentation command batch: {}",
            {
                "result_count": len(results),
                "results": [_result_debug_payload(item) for item in results],
                "updated_presentation_version": updated.version,
            },
        )
        return updated, results

    def _get_slide(self, presentation: Presentation, slide_id: str):
        index = self._parse_slide_index(slide_id)
        try:
            return presentation.slides[index]
        except IndexError as exc:
            raise CommandSlideNotFoundError(slide_id) from exc

    def _get_shape(self, slide, element_id: str):
        shape_id = self._parse_shape_id(element_id)
        for shape in slide.shapes:
            if int(shape.shape_id) == shape_id:
                return shape
        raise CommandElementNotFoundError(element_id)

    def _parse_slide_index(self, slide_id: str) -> int:
        prefix = "slide-"
        if not slide_id.startswith(prefix):
            raise CommandValidationError(f"Invalid slide id: {slide_id}")

        try:
            one_based = int(slide_id[len(prefix) :])
        except ValueError as exc:
            raise CommandValidationError(f"Invalid slide id: {slide_id}") from exc

        if one_based < 1:
            raise CommandValidationError(f"Invalid slide id: {slide_id}")
        return one_based - 1

    def _parse_shape_id(self, element_id: str) -> int:
        prefix = "shape-"
        if not element_id.startswith(prefix):
            raise CommandValidationError(f"Invalid element id: {element_id}")

        try:
            return int(element_id[len(prefix) :])
        except ValueError as exc:
            raise CommandValidationError(f"Invalid element id: {element_id}") from exc

    def _remove_shape(self, shape) -> None:
        element = shape.element
        parent = element.getparent()
        if parent is None:
            raise CommandValidationError("Cannot remove element without parent")
        parent.remove(element)

    def _apply_font_style(
        self,
        font,
        *,
        font_name: str | None,
        font_size_pt: float | None,
        bold: bool | None,
        italic: bool | None,
        color_hex: str | None,
    ) -> None:
        if font_name is not None:
            font.name = font_name
        if font_size_pt is not None:
            font.size = Pt(font_size_pt)
        if bold is not None:
            font.bold = bold
        if italic is not None:
            font.italic = italic
        if color_hex is not None:
            font.color.rgb = RGBColor.from_string(color_hex)

    def _normalize_hex_color(self, value: str) -> str:
        normalized = value.strip().lstrip("#").upper()
        if len(normalized) != 6 or any(item not in "0123456789ABCDEF" for item in normalized):
            raise CommandValidationError(f"Invalid color value: {value}")
        return normalized

    def _to_emu(self, value: float, total: int) -> int:
        return max(0, int(round(value * total)))

    def _normalize(self, value: int, total: int) -> float:
        return self._clamp(value / max(total, 1))

    def _clamp(self, value: float, min_value: float = 0.0, max_value: float = 1.0) -> float:
        return max(min_value, min(max_value, value))
