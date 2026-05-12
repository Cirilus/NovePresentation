from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SlideElement(BaseModel):
    id: str
    shape_id: int
    name: str
    kind: Literal[
        "text",
        "image",
        "table",
        "chart",
        "shape",
        "group",
        "media",
        "placeholder",
        "unknown",
    ] = "unknown"
    text: str = ""
    x: float = Field(default=0.1, ge=0.0, le=1.0)
    y: float = Field(default=0.1, ge=0.0, le=1.0)
    width: float = Field(default=0.3, gt=0.0, le=1.0)
    height: float = Field(default=0.14, gt=0.0, le=1.0)
    editable_fields: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SlideModel(BaseModel):
    id: str
    index: int
    title: str | None = None
    elements: list[SlideElement] = Field(default_factory=list)


class ParsedPresentation(BaseModel):
    slides: list[SlideModel] = Field(default_factory=list)
