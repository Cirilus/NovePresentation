from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.domain.model_documents import PresentationDocument


class SetTextCommand(BaseModel):
    type: Literal["set_text"]
    slide_id: str
    element_id: str
    text: str


class MoveElementCommand(BaseModel):
    type: Literal["move_element"]
    slide_id: str
    element_id: str
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)


class ResizeElementCommand(BaseModel):
    type: Literal["resize_element"]
    slide_id: str
    element_id: str
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)


class SetGeometryCommand(BaseModel):
    type: Literal["set_geometry"]
    slide_id: str
    element_id: str
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)


class AddTextElementCommand(BaseModel):
    type: Literal["add_text_element"]
    slide_id: str
    text: str
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)
    name: str | None = None


class AddSlideCommand(BaseModel):
    type: Literal["add_slide"]
    title: str | None = None


class DeleteElementCommand(BaseModel):
    type: Literal["delete_element"]
    slide_id: str
    element_id: str


class SetTableCellTextCommand(BaseModel):
    type: Literal["set_table_cell_text"]
    slide_id: str
    element_id: str
    row: int = Field(ge=0)
    col: int = Field(ge=0)
    text: str


class SetChartTitleCommand(BaseModel):
    type: Literal["set_chart_title"]
    slide_id: str
    element_id: str
    title: str


class SetShapeStyleCommand(BaseModel):
    type: Literal["set_shape_style"]
    slide_id: str
    element_id: str
    fill_color_hex: str | None = Field(default=None, pattern=r"^#?[0-9A-Fa-f]{6}$")
    line_color_hex: str | None = Field(default=None, pattern=r"^#?[0-9A-Fa-f]{6}$")
    line_width_pt: float | None = Field(default=None, gt=0.0, le=32.0)


class SetTextStyleCommand(BaseModel):
    type: Literal["set_text_style"]
    slide_id: str
    element_id: str
    font_name: str | None = None
    font_size_pt: float | None = Field(default=None, gt=1.0, le=200.0)
    bold: bool | None = None
    italic: bool | None = None
    color_hex: str | None = Field(default=None, pattern=r"^#?[0-9A-Fa-f]{6}$")


PresentationCommand = Annotated[
    SetTextCommand
    | MoveElementCommand
    | ResizeElementCommand
    | SetGeometryCommand
    | AddTextElementCommand
    | AddSlideCommand
    | DeleteElementCommand
    | SetTableCellTextCommand
    | SetChartTitleCommand
    | SetShapeStyleCommand
    | SetTextStyleCommand,
    Field(discriminator="type"),
]


class ApplyCommandsRequest(BaseModel):
    commands: list[PresentationCommand] = Field(min_length=1, max_length=100)


class CommandExecutionResult(BaseModel):
    type: str
    slide_id: str
    element_id: str | None = None
    created_element_id: str | None = None
    created_slide_id: str | None = None


class ApplyCommandsResponse(BaseModel):
    presentation: PresentationDocument
    applied_commands: int
    results: list[CommandExecutionResult] = Field(default_factory=list)
