# Backend (NovaBanner API)

FastAPI-сервис для работы с презентациями, шаблонами и агентным редактированием.

## Основные возможности

- JWT авторизация
- загрузка и парсинг `.pptx` во внутреннюю модель слайдов
- хранение исходных файлов и версий презентаций
- интеграция с ONLYOFFICE (config + callback)
- командное редактирование объектов презентации (`set_text`, `set_geometry`, `move`, `resize`, `set_table_cell_text`, `set_chart_title`, `set_shape_style`, `set_text_style`, `delete_element`, `add_text_element`, `add_slide`)
- мультиагентное редактирование по промпту
- библиотека шаблонов + извлечение brandbook
- слайд-матчинг по общему векторному пространству
- экспорт в `pptx` и `pdf`
- аудит и история изменений

## Storage layer

- `Postgres` (SQLAlchemy):
  - пользователи
  - метаданные презентаций
  - метаданные шаблонов
  - audit events
- `Garage (S3)`:
  - исходные `.pptx` презентаций и шаблонов
  - в docker compose `garage-init` автоматически подготавливает layout/key/bucket
  - при недоступности S3 используется локальный fallback (`LOCAL_STORAGE_DIR`)
- `Qdrant`:
  - векторные представления слайдов для поиска/матчинга

## Локальный запуск (uv)

```bash
cd backend
cp config.example.yaml config.yaml
uv sync
uv run uvicorn app.main:app --reload --reload-include '*.yaml' --reload-include '*.yml' --port 8000
```

## Запуск через Docker Compose

Из корня монорепозитория:

```bash
cp backend/config.example.yaml backend/config.yaml
docker compose up --build
```

## Конфигурация

Основной источник настроек: `backend/config.yaml`.

- создайте его из `backend/config.example.yaml`
- конфиг теперь вложенный и разбит на секции: `app`, `onlyoffice`, `auth`, `slide_matcher`, `agent`, `llm`, `storage`
- `.env` больше не используется
- переменные окружения могут переопределять YAML через `__`, например `LLM__PROVIDER=groq` или `STORAGE__POSTGRES__DSN=...`
- при запуске backend внутри `docker compose` YAML остаётся основным источником, а compose переопределяет только контейнерные адреса (`postgres`, `qdrant`, `garage`, `backend`)

Ключевые параметры:

- `app.log_level`, `app.cors_origins`
- `onlyoffice.server_url`, `onlyoffice.backend_url`
- `auth.username`, `auth.password`, `auth.jwt_secret`
- `slide_matcher.model_name`, `slide_matcher.max_slides_per_request`
- `agent.auto_extract_brandbook`, `agent.extract_brandbook_on_presentation_edit`, `agent.use_context_agent_on_edit`
- `llm.provider`, `llm.model_id`, `llm.max_retries`, `llm.retry_initial_delay_seconds`, `llm.retry_backoff_factor`
- `llm.openai.api_key`
- `llm.openrouter.use_responses_api`, `llm.openrouter.use_free_model`, `llm.openrouter.api_key`
- `llm.groq.api_key`
- `llm.google.api_key`
- `storage.postgres.dsn`
- `storage.garage.s3_endpoint`, `storage.garage.s3_region`, `storage.garage.access_key_id`, `storage.garage.secret_access_key`, `storage.garage.bucket_name`, `storage.garage.local_storage_dir`
- `storage.qdrant.url`, `storage.qdrant.collection_name`

Для корректной работы ONLYOFFICE с включенным JWT:
- backend подписывает `config.token` через `auth.jwt_secret`
- `JWT_SECRET` в контейнере ONLYOFFICE должен совпадать с `auth.jwt_secret`
- если backend запущен на хосте, используйте `onlyoffice.backend_url: http://host.docker.internal:8000` (не `localhost`)

## Провайдеры LLM для Agno

- `llm.provider: openai`: используется `agno.models.openai.OpenAIResponses`
- `llm.provider: openrouter`: используется `agno.models.openrouter.OpenRouter`
- `llm.openrouter.use_responses_api: true`: вместо `OpenRouter` используется `OpenRouterResponses`
- `llm.openrouter.use_free_model: true`: выбирается бесплатная модель с наибольшим контекстом, выбор логируется
- `llm.provider: groq`: используется `agno.models.groq.Groq`
- `llm.provider: google`: используется `agno.models.google.Gemini` для Google AI Studio
- для `groq` и `google` модель задается явно через `llm.model_id`, выбранный `id` логируется при инициализации
- ключи читаются из `config.yaml`: `llm.openai.api_key`, `llm.openrouter.api_key`, `llm.groq.api_key`, `llm.google.api_key`
- при `429 Too Many Requests` runtime повторяет LLM-вызов с backoff; для Google AI Studio команда `task backend-google-ai-studio` дополнительно отключает извлечение brandbook и context-agent при prompt-edit, чтобы уменьшить число запросов к Gemini

## Валидация пайплайна

```bash
cd backend
uv run python scripts/validate_presentation_pipeline.py
```

## API

Auth:

- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`

Presentations:

- `GET /api/v1/presentations`
- `POST /api/v1/presentations/upload`
- `POST /api/v1/presentations/create-empty`
- `POST /api/v1/presentations/create-from-template`
- `GET /api/v1/presentations/{presentation_id}`
- `GET /api/v1/presentations/{presentation_id}/history`
- `GET /api/v1/presentations/{presentation_id}/source`
- `GET /api/v1/presentations/{presentation_id}/onlyoffice/config`
- `POST /api/v1/presentations/{presentation_id}/onlyoffice/callback`
- `POST /api/v1/presentations/{presentation_id}/commands`
- `POST /api/v1/presentations/{presentation_id}/match-slides`
- `POST /api/v1/presentations/{presentation_id}/agent/edit`
- `GET /api/v1/presentations/{presentation_id}/export/pptx`
- `GET /api/v1/presentations/{presentation_id}/export/pdf`

Templates:

- `POST /api/v1/templates/upload`
- `GET /api/v1/templates`
- `GET /api/v1/templates/{template_id}`
- `GET /api/v1/templates/{template_id}/brandbook`
- `POST /api/v1/templates/{template_id}/brandbook/extract`
- `POST /api/v1/templates/{template_id}/match-slides`
