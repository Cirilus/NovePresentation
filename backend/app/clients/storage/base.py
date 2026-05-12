from __future__ import annotations

from abc import ABC, abstractmethod


class ObjectStorageError(RuntimeError):
    pass


class ObjectNotFoundError(ObjectStorageError):
    pass


class ObjectStorageClient(ABC):
    @property
    @abstractmethod
    def remote_enabled(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def ensure_bucket(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def put_bytes(self, key: str, payload: bytes, *, content_type: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def get_bytes(self, key: str) -> bytes:
        raise NotImplementedError
