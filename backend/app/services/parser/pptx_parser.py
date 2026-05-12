from __future__ import annotations

from io import BytesIO

from pptx import Presentation

from app.domain.models import ParsedPresentation, SlideElement, SlideModel
from app.services.parser.base import PresentationParser


class PythonPptxParser(PresentationParser):
    def parse(self, raw_content: bytes) -> ParsedPresentation:
        try:
            presentation = Presentation(BytesIO(raw_content))
        except Exception as exc:  # pragma: no cover - defensive branch
            raise ValueError("Failed to parse .pptx file") from exc

        slide_width = max(int(presentation.slide_width), 1)
        slide_height = max(int(presentation.slide_height), 1)

        slides: list[SlideModel] = []

        for index, slide in enumerate(presentation.slides, start=1):
            elements: list[SlideElement] = []
            title: str | None = None

            for shape in slide.shapes:
                text = shape.text if shape.has_text_frame else ""
                if title is None and text.strip():
                    title = text.strip()

                shape_id = int(shape.shape_id)
                width = self._clamp(max(int(shape.width) / slide_width, 0.04), min_value=0.02)
                height = self._clamp(max(int(shape.height) / slide_height, 0.04), min_value=0.02)
                x = min(self._clamp(int(shape.left) / slide_width), 1.0 - width)
                y = min(self._clamp(int(shape.top) / slide_height), 1.0 - height)
                kind = self._resolve_kind(shape)
                editable_fields = ["x", "y", "width", "height"]
                if shape.has_text_frame:
                    editable_fields.append("text")

                text_fonts, text_colors, text_sizes_pt = self._extract_text_styles(shape)
                element = SlideElement(
                    id=f"shape-{shape_id}",
                    shape_id=shape_id,
                    name=str(shape.name),
                    kind=kind,
                    text=text,
                    x=x,
                    y=y,
                    width=width,
                    height=height,
                    editable_fields=editable_fields,
                    metadata={
                        "shape_type": self._shape_type_name(shape),
                        "is_placeholder": bool(getattr(shape, "is_placeholder", False)),
                        "has_text_frame": bool(shape.has_text_frame),
                        "has_table": bool(shape.has_table),
                        "has_chart": bool(shape.has_chart),
                        "table_rows": self._extract_table_rows(shape),
                        "table_cols": self._extract_table_cols(shape),
                        "chart_has_title": self._extract_chart_has_title(shape),
                        "chart_series_count": self._extract_chart_series_count(shape),
                        "fill_color_rgb": self._extract_fill_color(shape),
                        "line_color_rgb": self._extract_line_color(shape),
                        "text_fonts": text_fonts,
                        "text_colors": text_colors,
                        "text_sizes_pt": text_sizes_pt,
                    },
                )
                elements.append(element)

            slides.append(
                SlideModel(
                    id=f"slide-{index}",
                    index=index,
                    title=title,
                    elements=sorted(elements, key=lambda item: item.shape_id),
                )
            )

        return ParsedPresentation(slides=slides)

    def _resolve_kind(self, shape) -> str:
        if shape.has_chart:
            return "chart"
        if shape.has_table:
            return "table"
        if shape.has_text_frame:
            return "text"

        shape_type_name = self._shape_type_name(shape)
        if "PICTURE" in shape_type_name:
            return "image"
        if "GROUP" in shape_type_name:
            return "group"
        if "MEDIA" in shape_type_name:
            return "media"
        if "PLACEHOLDER" in shape_type_name:
            return "placeholder"
        if shape_type_name:
            return "shape"
        return "unknown"

    def _shape_type_name(self, shape) -> str:
        shape_type = getattr(shape, "shape_type", None)
        if shape_type is None:
            return "UNKNOWN"
        return str(getattr(shape_type, "name", shape_type))

    def _clamp(self, value: float, min_value: float = 0.0) -> float:
        return max(min_value, min(1.0, value))

    def _extract_fill_color(self, shape) -> str | None:
        fill = getattr(shape, "fill", None)
        if fill is None:
            return None

        try:
            color = getattr(fill, "fore_color", None)
        except TypeError:
            return None

        return self._extract_color(color)

    def _extract_line_color(self, shape) -> str | None:
        line = getattr(shape, "line", None)
        if line is None:
            return None

        try:
            color = getattr(line, "color", None)
        except TypeError:
            return None

        return self._extract_color(color)

    def _extract_text_styles(self, shape) -> tuple[list[str], list[str], list[float]]:
        if not shape.has_text_frame:
            return [], [], []

        fonts: set[str] = set()
        colors: set[str] = set()
        sizes: set[float] = set()

        text_frame = shape.text_frame
        for paragraph in text_frame.paragraphs:
            self._collect_font_attributes(paragraph.font, fonts, colors, sizes)
            for run in paragraph.runs:
                self._collect_font_attributes(run.font, fonts, colors, sizes)

        return sorted(fonts), sorted(colors), sorted(sizes)

    def _collect_font_attributes(
        self,
        font,
        fonts: set[str],
        colors: set[str],
        sizes: set[float],
    ) -> None:
        if font is None:
            return

        name = str(getattr(font, "name", "") or "").strip()
        if name:
            fonts.add(name)

        size = getattr(font, "size", None)
        if size is not None:
            pt = getattr(size, "pt", None)
            if pt is not None:
                try:
                    sizes.add(round(float(pt), 2))
                except (TypeError, ValueError):
                    pass

        color = self._extract_color(getattr(font, "color", None))
        if color:
            colors.add(color)

    def _extract_table_rows(self, shape) -> int | None:
        if not shape.has_table:
            return None
        try:
            return len(shape.table.rows)
        except Exception:
            return None

    def _extract_table_cols(self, shape) -> int | None:
        if not shape.has_table:
            return None
        try:
            return len(shape.table.columns)
        except Exception:
            return None

    def _extract_chart_has_title(self, shape) -> bool | None:
        if not shape.has_chart:
            return None
        try:
            return bool(shape.chart.has_title)
        except Exception:
            return None

    def _extract_chart_series_count(self, shape) -> int | None:
        if not shape.has_chart:
            return None
        try:
            return len(shape.chart.series)
        except Exception:
            return None

    def _extract_color(self, color) -> str | None:
        if color is None:
            return None

        try:
            rgb = getattr(color, "rgb", None)
        except (TypeError, ValueError):
            return None

        if rgb is None:
            return None

        value = str(rgb).strip().upper()
        if len(value) == 6 and all(char in "0123456789ABCDEF" for char in value):
            return f"#{value}"

        return None
