from __future__ import annotations

from functools import lru_cache

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)


class AppSettings(BaseModel):
    name: str = "NovaBanner API"
    log_level: str = "INFO"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip().upper()
        return normalized or "INFO"


class OnlyOfficeSettings(BaseModel):
    server_url: str = "http://localhost:8082"
    backend_url: str = "http://host.docker.internal:8000"


class AuthSettings(BaseModel):
    username: str = "admin"
    password: str = "novabanner"
    display_name: str = "Оператор NovaBanner"
    jwt_secret: str = "novabanner-dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60 * 8
    doc_token_ttl_minutes: int = 30


class SlideMatcherSettings(BaseModel):
    model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    model_device: str | None = None
    max_slides_per_request: int = 500
    max_elements_per_slide: int = 64
    max_element_text_chars: int = 600


class AgentSettings(BaseModel):
    auto_extract_brandbook: bool = True
    extract_brandbook_on_presentation_edit: bool = True
    use_context_agent_on_edit: bool = True


class OpenAISettings(BaseModel):
    api_key: str | None = None


class OpenRouterSettings(BaseModel):
    use_responses_api: bool = False
    use_free_model: bool = False
    api_key: str | None = None
    app_url: str = "http://localhost"
    app_title: str = "novapresentation-backend"


class GroqSettings(BaseModel):
    api_key: str | None = None


class GoogleSettings(BaseModel):
    api_key: str | None = None


class LLMSettings(BaseModel):
    provider: str = "openai"
    model_id: str = "gpt-5-mini"
    max_retries: int = Field(default=2, ge=0, le=5)
    retry_initial_delay_seconds: float = Field(default=4.0, ge=0.1, le=60.0)
    retry_backoff_factor: float = Field(default=2.0, ge=1.0, le=5.0)
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    openrouter: OpenRouterSettings = Field(default_factory=OpenRouterSettings)
    groq: GroqSettings = Field(default_factory=GroqSettings)
    google: GoogleSettings = Field(default_factory=GoogleSettings)

    @field_validator("provider", mode="before")
    @classmethod
    def _validate_provider(cls, value: object) -> object:
        if not isinstance(value, str):
            return value

        normalized = value.strip().lower()
        if normalized not in {"openai", "openrouter", "groq", "google"}:
            raise ValueError("llm.provider должен быть 'openai', 'openrouter', 'groq' или 'google'")
        return normalized


class PostgresSettings(BaseModel):
    dsn: str = "postgresql+psycopg://novabanner:novabanner@localhost:5432/novabanner"


class GarageSettings(BaseModel):
    s3_endpoint: str | None = "http://localhost:3900"
    s3_region: str = "garage"
    access_key_id: str | None = None
    secret_access_key: str | None = None
    bucket_name: str = "novabanner"
    local_storage_dir: str = ".data/storage"


class QdrantSettings(BaseModel):
    url: str | None = "http://localhost:6333"
    collection_name: str = "novabanner_slide_vectors"


class StorageSettings(BaseModel):
    postgres: PostgresSettings = Field(default_factory=PostgresSettings)
    garage: GarageSettings = Field(default_factory=GarageSettings)
    qdrant: QdrantSettings = Field(default_factory=QdrantSettings)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        yaml_file="config.yaml",
        yaml_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    app: AppSettings = Field(default_factory=AppSettings)
    onlyoffice: OnlyOfficeSettings = Field(default_factory=OnlyOfficeSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    slide_matcher: SlideMatcherSettings = Field(default_factory=SlideMatcherSettings)
    agent: AgentSettings = Field(default_factory=AgentSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            YamlConfigSettingsSource(settings_cls),
            file_secret_settings,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
