from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from app.services.exporters.base import PresentationExporter
from app.services.presentation_service import PresentationService


class ExportFormat(StrEnum):
    PDF = "pdf"


@dataclass(frozen=True)
class ExportResult:
    filename: str
    content_type: str
    payload: bytes


class UnsupportedExportFormatError(Exception):
    pass


class ExportService:
    def __init__(
        self,
        presentation_service: PresentationService,
        exporters: dict[ExportFormat, PresentationExporter],
    ) -> None:
        self._presentation_service = presentation_service
        self._exporters = exporters

    def export(self, presentation_id: str, export_format: ExportFormat) -> ExportResult:
        exporter = self._exporters.get(export_format)
        if exporter is None:
            raise UnsupportedExportFormatError(str(export_format))

        presentation = self._presentation_service.get(presentation_id)
        payload = exporter.export(presentation)
        filename = self._build_filename(presentation.source_filename, exporter.extension)

        return ExportResult(
            filename=filename,
            content_type=exporter.content_type,
            payload=payload,
        )

    def _build_filename(self, source_name: str, extension: str) -> str:
        safe_base = re.sub(r"[^a-zA-Z0-9_-]+", "_", source_name.rsplit(".", 1)[0]).strip("_")
        base = safe_base or "presentation"
        return f"{base}.{extension}"
