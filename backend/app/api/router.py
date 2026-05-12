from __future__ import annotations

from fastapi import APIRouter

from app.api.routes.auth import router as auth_router
from app.api.routes.presentations import router as presentations_router
from app.api.routes.templates import router as templates_router

api_router = APIRouter()
api_router.include_router(
    auth_router,
    prefix="/auth",
    tags=["auth"],
)
api_router.include_router(
    presentations_router,
    prefix="/presentations",
    tags=["presentations"],
)
api_router.include_router(
    templates_router,
    prefix="/templates",
    tags=["templates"],
)
