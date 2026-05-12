from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.api.deps import (
    get_agentic_orchestrator,
    get_current_user,
    get_slide_matcher_service,
    get_template_service,
)
from app.core.config import get_settings
from app.domain.models import (
    AuthUser,
    ExtractTemplateBrandbookRequest,
    ExtractTemplateBrandbookResponse,
    ListTemplatesResponse,
    MatchSlidesRequest,
    MatchSlidesResponse,
    UploadTemplateResponse,
)
from app.services.agentic.orchestrator import (
    AgenticOrchestrator,
    AgenticRuntimeError,
)
from app.services.slide_matcher import SlideMatcherService, SlideMatcherValidationError
from app.services.template_service import TemplateNotFoundError, TemplateService

router = APIRouter()
settings = get_settings()


def _require_user_id(current_user: AuthUser) -> str:
    if current_user.id:
        return current_user.id
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Некорректная сессия")


@router.post(
    "/upload",
    response_model=UploadTemplateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_template(
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    template_service: TemplateService = Depends(get_template_service),
    orchestrator: AgenticOrchestrator = Depends(get_agentic_orchestrator),
    current_user: AuthUser = Depends(get_current_user),
) -> UploadTemplateResponse:
    owner_user_id = _require_user_id(current_user)

    try:
        template = await template_service.create_from_upload(
            file=file,
            name=name,
            owner_user_id=owner_user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if settings.agent.auto_extract_brandbook:
        try:
            brandbook, _ = orchestrator.extract_brandbook(
                source_id=template.id,
                source_name=template.name,
                slides=template.slides,
            )
            template = template_service.set_brandbook(
                template.id,
                brandbook,
                user_id=owner_user_id,
            )
        except AgenticRuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

    return UploadTemplateResponse(template=template)


@router.get("", response_model=ListTemplatesResponse)
def list_templates(
    template_service: TemplateService = Depends(get_template_service),
    current_user: AuthUser = Depends(get_current_user),
) -> ListTemplatesResponse:
    owner_user_id = _require_user_id(current_user)
    return ListTemplatesResponse(templates=template_service.list_templates(owner_user_id))


@router.get("/{template_id}", response_model=UploadTemplateResponse)
def get_template(
    template_id: str,
    template_service: TemplateService = Depends(get_template_service),
    _current_user: AuthUser = Depends(get_current_user),
) -> UploadTemplateResponse:
    try:
        template = template_service.get(template_id)
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Шаблон не найден") from exc

    return UploadTemplateResponse(template=template)


@router.get("/{template_id}/brandbook", response_model=ExtractTemplateBrandbookResponse)
def get_template_brandbook(
    template_id: str,
    template_service: TemplateService = Depends(get_template_service),
    orchestrator: AgenticOrchestrator = Depends(get_agentic_orchestrator),
    current_user: AuthUser = Depends(get_current_user),
) -> ExtractTemplateBrandbookResponse:
    owner_user_id = _require_user_id(current_user)

    try:
        template = template_service.get(template_id)
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Шаблон не найден") from exc

    if template.brandbook is None:
        try:
            brandbook, observations = orchestrator.extract_brandbook(
                source_id=template.id,
                source_name=template.name,
                slides=template.slides,
            )
            template = template_service.set_brandbook(
                template.id,
                brandbook,
                user_id=owner_user_id,
            )
        except AgenticRuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        return ExtractTemplateBrandbookResponse(
            template_id=template.id,
            template_name=template.name,
            brandbook=template.brandbook,
            observations=observations,
        )

    return ExtractTemplateBrandbookResponse(
        template_id=template.id,
        template_name=template.name,
        brandbook=template.brandbook,
        observations=["brandbook cache hit"],
    )


@router.post("/{template_id}/brandbook/extract", response_model=ExtractTemplateBrandbookResponse)
def extract_template_brandbook(
    template_id: str,
    payload: ExtractTemplateBrandbookRequest,
    template_service: TemplateService = Depends(get_template_service),
    orchestrator: AgenticOrchestrator = Depends(get_agentic_orchestrator),
    current_user: AuthUser = Depends(get_current_user),
) -> ExtractTemplateBrandbookResponse:
    owner_user_id = _require_user_id(current_user)

    try:
        template = template_service.get(template_id)
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Шаблон не найден") from exc

    if template.brandbook is not None and not payload.force_refresh:
        return ExtractTemplateBrandbookResponse(
            template_id=template.id,
            template_name=template.name,
            brandbook=template.brandbook,
            observations=["brandbook cache hit"],
        )

    try:
        brandbook, observations = orchestrator.extract_brandbook(
            source_id=template.id,
            source_name=template.name,
            slides=template.slides,
        )
        template = template_service.set_brandbook(
            template.id,
            brandbook,
            user_id=owner_user_id,
        )
    except AgenticRuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return ExtractTemplateBrandbookResponse(
        template_id=template.id,
        template_name=template.name,
        brandbook=template.brandbook,
        observations=observations,
    )


@router.post("/{template_id}/match-slides", response_model=MatchSlidesResponse)
def match_template_slides(
    template_id: str,
    payload: MatchSlidesRequest,
    template_service: TemplateService = Depends(get_template_service),
    matcher_service: SlideMatcherService = Depends(get_slide_matcher_service),
    _current_user: AuthUser = Depends(get_current_user),
) -> MatchSlidesResponse:
    try:
        template = template_service.get(template_id)
        return matcher_service.match_slides(
            source_kind="template",
            source_id=template.id,
            slides=template.slides,
            payload=payload,
        )
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Шаблон не найден") from exc
    except SlideMatcherValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
