from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class OnlyOfficeConfigResponse(BaseModel):
    document_server_url: str
    config: dict[str, Any]


class OnlyOfficeCallbackPayload(BaseModel):
    status: int
    url: str | None = None


class OnlyOfficeCallbackResponse(BaseModel):
    error: int = 0
