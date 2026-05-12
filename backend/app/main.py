from __future__ import annotations

from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.api.router import api_router
from app.clients import (
    HybridObjectStorageClient,
    QdrantSlideVectorStoreClient,
    SQLAlchemyDatabaseClient,
)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.repositories import (
    AuditEventRepository,
    PresentationMetadataRepository,
    TemplateMetadataRepository,
    UserRepository,
)
from app.repositories import entities as _entities  # noqa: F401 - register SQLAlchemy metadata
from app.services.agentic import (
    AgnoAgentRuntime,
    AgnoLLMProviderError,
    AgenticOrchestrator,
    build_agno_llm_provider,
)
from app.services.auth_service import AuthService
from app.services.command_service import PresentationCommandService
from app.services.export_service import ExportFormat, ExportService
from app.services.exporters.pdf_exporter import PdfPresentationExporter
from app.services.parser.pptx_parser import PythonPptxParser
from app.services.presentation_service import PresentationService
from app.services.slide_matcher import SlideMatcherService
from app.services.slide_matcher.embedder import SentenceTransformerEmbedder
from app.services.slide_matcher.projection import SlideSemanticProjector
from app.services.template_service import TemplateService

settings = get_settings()
configure_logging(level=settings.app.log_level)

app = FastAPI(title=settings.app.name, version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.app.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
http_client = httpx.Client(
    timeout=httpx.Timeout(30.0, connect=5.0, read=30.0, write=30.0, pool=5.0),
)
app.state.http_client = http_client

database_client = SQLAlchemyDatabaseClient(settings.storage.postgres.dsn)
database_client.init_database()
session_factory = database_client.session_factory

user_repository = UserRepository(session_factory)
audit_repository = AuditEventRepository(session_factory)
presentation_repository = PresentationMetadataRepository(session_factory)
template_repository = TemplateMetadataRepository(session_factory)

parser = PythonPptxParser()
embedder = SentenceTransformerEmbedder(
    model_name=settings.slide_matcher.model_name,
    device=settings.slide_matcher.model_device,
)
projector = SlideSemanticProjector(
    max_elements_per_slide=settings.slide_matcher.max_elements_per_slide,
    max_element_text_chars=settings.slide_matcher.max_element_text_chars,
)

slide_matcher_service = SlideMatcherService(
    embedder=embedder,
    projector=projector,
    max_slides_per_request=settings.slide_matcher.max_slides_per_request,
)

vector_store = QdrantSlideVectorStoreClient(
    url=settings.storage.qdrant.url,
    collection_name=settings.storage.qdrant.collection_name,
    embedder=embedder,
    projector=projector,
)
try:
    vector_store.ensure_collection()
except Exception as exc:
    # Keep app available when vector DB is temporarily unavailable.
    logger.warning("Qdrant collection init skipped due to error: {}", exc)

storage = HybridObjectStorageClient(
    endpoint_url=settings.storage.garage.s3_endpoint,
    region_name=settings.storage.garage.s3_region,
    access_key_id=settings.storage.garage.access_key_id,
    secret_access_key=settings.storage.garage.secret_access_key,
    bucket_name=settings.storage.garage.bucket_name,
    local_fallback_dir=str(Path(settings.storage.garage.local_storage_dir).resolve()),
)
try:
    storage.ensure_bucket()
except Exception as exc:
    # Keep app available when Garage is not fully configured.
    logger.warning("Garage bucket check skipped due to error: {}", exc)

presentation_service = PresentationService(
    repository=presentation_repository,
    parser=parser,
    storage=storage,
    audit_repository=audit_repository,
    vector_store=vector_store,
)
template_service = TemplateService(
    parser=parser,
    repository=template_repository,
    storage=storage,
    audit_repository=audit_repository,
    vector_store=vector_store,
)

auth_service = AuthService(settings=settings, user_repository=user_repository)
default_user = auth_service.bootstrap_default_user()

audit_repository.log(
    user_id=default_user.id,
    entity_type="system",
    entity_id="bootstrap",
    event_type="system.startup",
    payload={
        "garage_enabled": storage.remote_enabled,
        "qdrant_enabled": vector_store.status.enabled,
        "model": settings.slide_matcher.model_name,
    },
)

app.state.presentation_service = presentation_service
app.state.auth_service = auth_service
app.state.command_service = PresentationCommandService(
    presentation_service=presentation_service,
)
app.state.export_service = ExportService(
    presentation_service=presentation_service,
    exporters={
        ExportFormat.PDF: PdfPresentationExporter(),
    },
)
app.state.slide_matcher_service = slide_matcher_service
app.state.template_service = template_service

try:
    llm_provider = build_agno_llm_provider(
        settings.llm.provider,
        openai_api_key=settings.llm.openai.api_key,
        openrouter_use_responses_api=settings.llm.openrouter.use_responses_api,
        openrouter_use_free_model=settings.llm.openrouter.use_free_model,
        openrouter_api_key=settings.llm.openrouter.api_key,
        openrouter_app_url=settings.llm.openrouter.app_url,
        openrouter_app_title=settings.llm.openrouter.app_title,
        groq_api_key=settings.llm.groq.api_key,
        google_api_key=settings.llm.google.api_key,
        http_client=http_client,
    )
except AgnoLLMProviderError as exc:
    raise RuntimeError(str(exc)) from exc

runtime = AgnoAgentRuntime(
    model_id=settings.llm.model_id,
    llm_provider=llm_provider,
    max_retries=settings.llm.max_retries,
    retry_initial_delay_seconds=settings.llm.retry_initial_delay_seconds,
    retry_backoff_factor=settings.llm.retry_backoff_factor,
    use_context_agent_on_edit=settings.agent.use_context_agent_on_edit,
)

if not runtime.is_available():
    reason = runtime.availability_error or "установите зависимости и проверьте конфигурацию"
    raise RuntimeError(f"Agno runtime недоступен: {reason}")

app.state.agentic_orchestrator = AgenticOrchestrator(
    runtime=runtime,
    matcher=app.state.slide_matcher_service,
    extract_brandbook_on_presentation_edit=settings.agent.extract_brandbook_on_presentation_edit,
)

app.include_router(api_router, prefix="/api/v1")


@app.on_event("shutdown")
def shutdown_http_client() -> None:
    http_client.close()


@app.get("/health", tags=["health"])
def healthcheck() -> dict[str, object]:
    return {
        "status": "ok",
        "garage_enabled": storage.remote_enabled,
        "qdrant_enabled": vector_store.status.enabled,
    }
