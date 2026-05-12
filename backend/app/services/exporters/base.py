from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.models import PresentationDocument


class PresentationExporter(ABC):
    extension: str
    content_type: str

    @abstractmethod
    def export(self, presentation: PresentationDocument) -> bytes:
        raise NotImplementedError
