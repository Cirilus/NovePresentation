from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from app.domain.models import SlideModel, SlideSemanticContext


KIND_LABELS: dict[str, str] = {
    "text": "текст",
    "image": "изображение",
    "table": "таблица",
    "chart": "диаграмма",
    "shape": "фигура",
    "group": "группа",
    "media": "медиа",
    "placeholder": "плейсхолдер",
    "unknown": "элемент",
}


@dataclass(frozen=True)
class ProjectedSlide:
    slide_id: str
    semantic_text: str
    matched_signals: list[str]


class SlideSemanticProjector:
    def __init__(self, max_elements_per_slide: int, max_element_text_chars: int) -> None:
        self._max_elements = max_elements_per_slide
        self._max_element_text_chars = max_element_text_chars

    def project(self, slide: SlideModel, context: SlideSemanticContext | None = None) -> ProjectedSlide:
        chunks: list[str] = []
        signals: list[str] = []

        chunks.append(f"Слайд {slide.index}")

        if slide.title:
            chunks.append(f"Заголовок: {slide.title.strip()}")
            signals.append("title")

        kind_counter: Counter[str] = Counter()

        for index, element in enumerate(slide.elements[: self._max_elements], start=1):
            kind = (element.kind or "unknown").strip() or "unknown"
            kind_counter[kind] += 1
            label = KIND_LABELS.get(kind, kind)
            name = (element.name or "").strip()

            header = f"Элемент {index}: {label}"
            if name:
                header = f"{header} ({name})"

            text = (element.text or "").strip()
            if text:
                normalized_text = text[: self._max_element_text_chars]
                chunks.append(f"{header}. Текст: {normalized_text}")
                signals.append(f"element_text:{kind}")
            else:
                details: list[str] = []
                metadata_summary = self._metadata_summary(element.metadata)
                if metadata_summary:
                    details.append(f"метаданные: {metadata_summary}")
                details.append(f"позиция: x={element.x:.2f}, y={element.y:.2f}")
                details.append(f"размер: w={element.width:.2f}, h={element.height:.2f}")
                chunks.append(f"{header}. {'; '.join(details)}")
                signals.append(f"element:{kind}")

        if kind_counter:
            summary = ", ".join(
                f"{KIND_LABELS.get(kind, kind)}={count}"
                for kind, count in sorted(kind_counter.items())
            )
            chunks.append(f"Состав: {summary}")
            signals.append("composition")

        if context is not None:
            if context.image_caption:
                chunks.append(f"Описание изображения: {context.image_caption.strip()}")
                signals.append("image_caption")

            if context.tags:
                normalized_tags = [tag.strip() for tag in context.tags if tag.strip()]
                if normalized_tags:
                    chunks.append(f"Теги: {', '.join(normalized_tags)}")
                    signals.append("tags")

            if context.extra_text:
                chunks.append(f"Дополнительный контекст: {context.extra_text.strip()}")
                signals.append("extra_text")

        if len(chunks) == 1:
            chunks.append("Пустой слайд")
            signals.append("empty")

        return ProjectedSlide(
            slide_id=slide.id,
            semantic_text="\n".join(chunks),
            matched_signals=sorted(set(signals)),
        )

    def _metadata_summary(self, metadata: dict[str, object], max_items: int = 6) -> str:
        parts: list[str] = []
        for key, value in metadata.items():
            if value is None:
                continue
            text = str(value).strip()
            if not text:
                continue
            parts.append(f"{key}={text}")
            if len(parts) >= max_items:
                break
        return "; ".join(parts)
