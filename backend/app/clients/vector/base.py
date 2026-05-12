from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.domain.models import SlideModel


@dataclass(frozen=True)
class VectorStoreStatus:
    enabled: bool
    collection_name: str


class SlideVectorStoreClient(ABC):
    @property
    @abstractmethod
    def status(self) -> VectorStoreStatus:
        raise NotImplementedError

    @abstractmethod
    def ensure_collection(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def index_slides(
        self,
        *,
        source_kind: str,
        source_id: str,
        slides: list[SlideModel],
    ) -> None:
        raise NotImplementedError
