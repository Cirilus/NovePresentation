from __future__ import annotations

import httpx
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.requests import HTTPConnection

from app.domain.models import AuthUser
from app.services.agentic.orchestrator import AgenticOrchestrator
from app.services.auth_service import AuthService, TokenValidationError
from app.services.command_service import PresentationCommandService
from app.services.export_service import ExportService
from app.services.presentation_service import PresentationService
from app.services.slide_matcher import SlideMatcherService
from app.services.template_service import TemplateService

bearer_scheme = HTTPBearer(auto_error=False)


def get_presentation_service(connection: HTTPConnection) -> PresentationService:
    return connection.app.state.presentation_service


def get_auth_service(connection: HTTPConnection) -> AuthService:
    return connection.app.state.auth_service


def get_command_service(connection: HTTPConnection) -> PresentationCommandService:
    return connection.app.state.command_service


def get_export_service(connection: HTTPConnection) -> ExportService:
    return connection.app.state.export_service


def get_slide_matcher_service(connection: HTTPConnection) -> SlideMatcherService:
    return connection.app.state.slide_matcher_service


def get_template_service(connection: HTTPConnection) -> TemplateService:
    return connection.app.state.template_service


def get_http_client(connection: HTTPConnection) -> httpx.Client:
    return connection.app.state.http_client


def get_agentic_orchestrator(connection: HTTPConnection) -> AgenticOrchestrator:
    return connection.app.state.agentic_orchestrator


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется авторизация",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = auth_service.validate_access_token(credentials.credentials)
    except TokenValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return AuthUser(
        id=payload.get("id") or None,
        username=payload["username"],
        display_name=payload["display_name"],
    )


def ensure_presentation_source_access(
    presentation_id: str,
    doc_token: str | None = Query(default=None),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    auth_service: AuthService = Depends(get_auth_service),
) -> None:
    if credentials is not None and credentials.scheme.lower() == "bearer":
        try:
            auth_service.validate_access_token(credentials.credentials)
            return
        except TokenValidationError:
            pass

    if doc_token:
        try:
            auth_service.validate_document_token(doc_token, presentation_id)
            return
        except TokenValidationError:
            pass

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Требуется авторизация",
        headers={"WWW-Authenticate": "Bearer"},
    )
