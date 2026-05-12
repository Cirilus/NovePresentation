from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.models import ParsedPresentation


class PresentationParser(ABC):
    @abstractmethod
    def parse(self, raw_content: bytes) -> ParsedPresentation:
        raise NotImplementedError
