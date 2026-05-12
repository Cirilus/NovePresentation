from __future__ import annotations

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.clients.vector.base import SlideVectorStoreClient, VectorStoreStatus
from app.domain.models import SlideModel
from app.services.slide_matcher.embedder import SentenceTransformerEmbedder
from app.services.slide_matcher.projection import SlideSemanticProjector


class QdrantSlideVectorStoreClient(SlideVectorStoreClient):
    def __init__(
        self,
        *,
        url: str | None,
        collection_name: str,
        embedder: SentenceTransformerEmbedder,
        projector: SlideSemanticProjector,
    ) -> None:
        self._collection_name = collection_name
        self._embedder = embedder
        self._projector = projector
        self._client = QdrantClient(url=url) if url else None
        self._vector_size: int | None = None

    @property
    def status(self) -> VectorStoreStatus:
        return VectorStoreStatus(
            enabled=self._client is not None,
            collection_name=self._collection_name,
        )

    def ensure_collection(self) -> None:
        if self._client is None:
            return

        if self._vector_size is None:
            sample = self._embedder.encode(["novabanner vector probe"])
            self._vector_size = int(sample.shape[1])

        if not self._client.collection_exists(self._collection_name):
            self._client.create_collection(
                collection_name=self._collection_name,
                vectors_config=VectorParams(
                    size=self._vector_size,
                    distance=Distance.COSINE,
                ),
            )

    def index_slides(
        self,
        *,
        source_kind: str,
        source_id: str,
        slides: list[SlideModel],
    ) -> None:
        if self._client is None or not slides:
            return

        self.ensure_collection()

        projected = [self._projector.project(slide=item) for item in slides]
        vectors = self._embedder.encode([item.semantic_text for item in projected])
        points = [
            PointStruct(
                id=f"{source_kind}:{source_id}:{projected_slide.slide_id}",
                vector=vectors[idx].tolist(),
                payload={
                    "source_kind": source_kind,
                    "source_id": source_id,
                    "slide_id": projected_slide.slide_id,
                    "signals": projected_slide.matched_signals,
                    "text": projected_slide.semantic_text,
                },
            )
            for idx, projected_slide in enumerate(projected)
        ]

        self._client.upsert(
            collection_name=self._collection_name,
            points=points,
            wait=False,
        )
