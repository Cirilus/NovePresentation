from __future__ import annotations

import asyncio
from io import BytesIO
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from jose import jwt
from loguru import logger

from app.api.deps import (
    ensure_presentation_source_access,
    get_agentic_orchestrator,
    get_auth_service,
    get_command_service,
    get_current_user,
    get_export_service,
    get_http_client,
    get_presentation_service,
    get_slide_matcher_service,
    get_template_service,
)
from app.core.config import get_settings
from app.domain.models import (
    ApplyCommandsRequest,
    ApplyCommandsResponse,
    AuthUser,
    CreateEmptyPresentationRequest,
    CreatePresentationFromTemplateRequest,
    ListPresentationsResponse,
    MatchSlidesRequest,
    MatchSlidesResponse,
    OnlyOfficeCallbackPayload,
    OnlyOfficeCallbackResponse,
    OnlyOfficeConfigResponse,
    PresentationHistoryResponse,
    PresentationPromptEditRequest,
    PresentationPromptEditResponse,
    UploadPresentationResponse,
)
from app.services.agentic.orchestrator import (
    AgenticOrchestrator,
    AgenticRuntimeError,
    AgenticValidationError,
)
from app.services.auth_service import AuthService
from app.services.command_service import (
    CommandElementNotFoundError,
    CommandSlideNotFoundError,
    CommandValidationError,
    PresentationCommandService,
)
from app.services.export_service import ExportFormat, ExportService
from app.services.presentation_service import PresentationNotFoundError, PresentationService
from app.services.slide_matcher import SlideMatcherService, SlideMatcherValidationError
from app.services.template_service import TemplateNotFoundError, TemplateService

router = APIRouter()
settings = get_settings()

def _download_binary(client: httpx.Client, url: str) -> bytes:
    response = client.get(
        url,
        timeout=httpx.Timeout(30.0, connect=5.0, read=30.0, write=30.0, pool=5.0),
    )
    response.raise_for_status()
    return response.content


def _require_user_id(current_user: AuthUser) -> str:
    if current_user.id:
        return current_user.id
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Некорректная сессия")


@router.get("", response_model=ListPresentationsResponse)
def list_presentations(
    service: PresentationService = Depends(get_presentation_service),
    current_user: AuthUser = Depends(get_current_user),
) -> ListPresentationsResponse:
    owner_user_id = _require_user_id(current_user)
    return ListPresentationsResponse(presentations=service.list_presentations(owner_user_id))


@router.post(
    "/upload",
    response_model=UploadPresentationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_presentation(
    file: UploadFile = File(...),
    service: PresentationService = Depends(get_presentation_service),
    current_user: AuthUser = Depends(get_current_user),
) -> UploadPresentationResponse:
    owner_user_id = _require_user_id(current_user)
    try:
        presentation = await service.create_from_upload(file, owner_user_id=owner_user_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return UploadPresentationResponse(presentation=presentation)


@router.post(
    "/create-empty",
    response_model=UploadPresentationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_empty_presentation(
    payload: CreateEmptyPresentationRequest,
    service: PresentationService = Depends(get_presentation_service),
    current_user: AuthUser = Depends(get_current_user),
) -> UploadPresentationResponse:
    owner_user_id = _require_user_id(current_user)
    try:
        presentation = service.create_empty(
            owner_user_id=owner_user_id,
            title=payload.title,
            filename=payload.filename,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return UploadPresentationResponse(presentation=presentation)


@router.post(
    "/create-from-template",
    response_model=UploadPresentationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_presentation_from_template(
    payload: CreatePresentationFromTemplateRequest,
    presentation_service: PresentationService = Depends(get_presentation_service),
    template_service: TemplateService = Depends(get_template_service),
    current_user: AuthUser = Depends(get_current_user),
) -> UploadPresentationResponse:
    owner_user_id = _require_user_id(current_user)

    try:
        template = template_service.get(payload.template_id)
        source = template_service.get_source_file(template.id)

        filename = (payload.filename or "").strip()
        if not filename:
            filename = template.source_filename
        if not filename.lower().endswith(".pptx"):
            filename = f"{filename}.pptx"

        presentation = presentation_service.create_from_binary(
            filename=filename,
            binary_content=source,
            owner_user_id=owner_user_id,
        )
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Шаблон не найден") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return UploadPresentationResponse(presentation=presentation)


@router.get("/{presentation_id}", response_model=UploadPresentationResponse)
def get_presentation(
    presentation_id: str,
    service: PresentationService = Depends(get_presentation_service),
    _current_user: AuthUser = Depends(get_current_user),
) -> UploadPresentationResponse:
    try:
        presentation = service.get(presentation_id)
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc

    return UploadPresentationResponse(presentation=presentation)


@router.get("/{presentation_id}/history", response_model=PresentationHistoryResponse)
def presentation_history(
    presentation_id: str,
    service: PresentationService = Depends(get_presentation_service),
    _current_user: AuthUser = Depends(get_current_user),
) -> PresentationHistoryResponse:
    try:
        events = service.list_history(presentation_id)
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc

    return PresentationHistoryResponse(presentation_id=presentation_id, events=events)


@router.post("/{presentation_id}/match-slides", response_model=MatchSlidesResponse)
def match_presentation_slides(
    presentation_id: str,
    payload: MatchSlidesRequest,
    presentation_service: PresentationService = Depends(get_presentation_service),
    matcher_service: SlideMatcherService = Depends(get_slide_matcher_service),
    _current_user: AuthUser = Depends(get_current_user),
) -> MatchSlidesResponse:
    try:
        presentation = presentation_service.get(presentation_id)
        return matcher_service.match_presentation(
            presentation=presentation,
            payload=payload,
        )
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc
    except SlideMatcherValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{presentation_id}/agent/edit", response_model=PresentationPromptEditResponse)
def edit_presentation_with_prompt(
    presentation_id: str,
    payload: PresentationPromptEditRequest,
    presentation_service: PresentationService = Depends(get_presentation_service),
    command_service: PresentationCommandService = Depends(get_command_service),
    orchestrator: AgenticOrchestrator = Depends(get_agentic_orchestrator),
    current_user: AuthUser = Depends(get_current_user),
) -> PresentationPromptEditResponse:
    try:
        presentation = presentation_service.get(presentation_id)
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc

    try:
        composed = orchestrator.compose_presentation_edit(
            presentation=presentation,
            prompt=payload.prompt,
        )
    except AgenticValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except AgenticRuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    updated_presentation = presentation
    if payload.apply_commands and composed.commands:
        try:
            updated_presentation, _ = command_service.apply_commands(
                presentation_id=presentation_id,
                commands=composed.commands,
                user_id=_require_user_id(current_user),
                reason="presentation.agent_edit.applied",
            )
        except CommandSlideNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Слайд не найден") from exc
        except CommandElementNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Элемент не найден") from exc
        except CommandValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return PresentationPromptEditResponse(
        presentation=updated_presentation,
        commands=composed.commands,
        brandbook=composed.brandbook,
        resolved_target_slide_ids=composed.resolved_target_slide_ids,
        context_by_target_slide=composed.context_by_target_slide,
        resolution_trace=composed.resolution_trace,
        agent_trace=composed.agent_trace,
    )


@router.get("/{presentation_id}/source")
def get_presentation_source(
    presentation_id: str,
    service: PresentationService = Depends(get_presentation_service),
    _source_access: None = Depends(ensure_presentation_source_access),
) -> StreamingResponse:
    try:
        presentation = service.get(presentation_id)
        payload = service.get_source_file(presentation_id)
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc

    filename = presentation.source_filename
    return StreamingResponse(
        BytesIO(payload),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get("/{presentation_id}/onlyoffice/config", response_model=OnlyOfficeConfigResponse)
def get_onlyoffice_config(
    presentation_id: str,
    service: PresentationService = Depends(get_presentation_service),
    _current_user: AuthUser = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> OnlyOfficeConfigResponse:
    try:
        presentation = service.get(presentation_id)
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc

    backend_url = settings.onlyoffice.backend_url.rstrip("/")
    callback_url = f"{backend_url}/api/v1/presentations/{presentation_id}/onlyoffice/callback"
    doc_token = auth_service.create_document_token(presentation_id)
    query = urlencode({"doc_token": doc_token})
    document_url = f"{backend_url}/api/v1/presentations/{presentation_id}/source?{query}"

    config = {
        "document": {
            "fileType": "pptx",
            "key": f"{presentation.id}-v{presentation.version}",
            "title": presentation.source_filename,
            "url": document_url,
            "permissions": {
                "edit": True,
                "download": True,
                "print": True,
            },
        },
        "documentType": "slide",
        "type": "desktop",
        "width": "100%",
        "height": "100%",
        "editorConfig": {
            "mode": "edit",
            "callbackUrl": callback_url,
            "user": {
                "id": "novabanner-user",
                "name": "NovaBanner User",
            },
            "lang": "ru",
            "customization": {
                "autosave": True,
            },
        },
    }
    config["token"] = jwt.encode(
        config,
        settings.auth.jwt_secret,
        algorithm=settings.auth.jwt_algorithm,
    )

    return OnlyOfficeConfigResponse(
        document_server_url=settings.onlyoffice.server_url,
        config=config,
    )


@router.post(
    "/{presentation_id}/onlyoffice/callback",
    response_model=OnlyOfficeCallbackResponse,
)
async def onlyoffice_callback(
    presentation_id: str,
    payload: OnlyOfficeCallbackPayload,
    service: PresentationService = Depends(get_presentation_service),
    http_client: httpx.Client = Depends(get_http_client),
) -> OnlyOfficeCallbackResponse:
    try:
        service.get(presentation_id)
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc

    if payload.status in {2, 6} and payload.url:
        try:
            binary = await asyncio.to_thread(_download_binary, http_client, payload.url)
            service.replace_from_binary(
                presentation_id,
                binary,
                reason="presentation.onlyoffice.saved",
            )
        except Exception as exc:
            logger.exception(
                "ONLYOFFICE callback failed for presentation_id='{}': {}",
                presentation_id,
                exc,
            )
            return OnlyOfficeCallbackResponse(error=1)

    return OnlyOfficeCallbackResponse()


@router.post(
    "/{presentation_id}/commands",
    response_model=ApplyCommandsResponse,
)
def apply_commands(
    presentation_id: str,
    payload: ApplyCommandsRequest,
    command_service: PresentationCommandService = Depends(get_command_service),
    current_user: AuthUser = Depends(get_current_user),
) -> ApplyCommandsResponse:
    try:
        presentation, results = command_service.apply_commands(
            presentation_id=presentation_id,
            commands=payload.commands,
            user_id=_require_user_id(current_user),
            reason="presentation.commands.applied",
        )
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc
    except CommandSlideNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Слайд не найден") from exc
    except CommandElementNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Элемент не найден") from exc
    except CommandValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return ApplyCommandsResponse(
        presentation=presentation,
        applied_commands=len(payload.commands),
        results=results,
    )


@router.get("/{presentation_id}/export/pptx")
def export_presentation_pptx(
    presentation_id: str,
    service: PresentationService = Depends(get_presentation_service),
    current_user: AuthUser = Depends(get_current_user),
) -> StreamingResponse:
    try:
        presentation = service.get(presentation_id)
        payload = service.get_source_file(presentation_id)
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc

    filename = presentation.source_filename
    service.log_event(
        presentation_id=presentation_id,
        event_type="presentation.export.pptx",
        payload={"filename": filename, "version": presentation.version},
        user_id=_require_user_id(current_user),
    )
    return StreamingResponse(
        BytesIO(payload),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{presentation_id}/export/pdf")
def export_presentation_pdf(
    presentation_id: str,
    export_service: ExportService = Depends(get_export_service),
    presentation_service: PresentationService = Depends(get_presentation_service),
    current_user: AuthUser = Depends(get_current_user),
) -> StreamingResponse:
    try:
        exported = export_service.export(presentation_id, ExportFormat.PDF)
    except PresentationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Презентация не найдена") from exc

    presentation_service.log_event(
        presentation_id=presentation_id,
        event_type="presentation.export.pdf",
        payload={"filename": exported.filename, "bytes": len(exported.payload)},
        user_id=_require_user_id(current_user),
    )

    return StreamingResponse(
        BytesIO(exported.payload),
        media_type=exported.content_type,
        headers={"Content-Disposition": f'attachment; filename="{exported.filename}"'},
    )
