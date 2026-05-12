from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class AuthUser(BaseModel):
    id: str | None = None
    username: str
    display_name: str


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: AuthUser
