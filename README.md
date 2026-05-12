# NovaBanner Monorepo

NovaBanner — сервис для генерации и редактирования корпоративных презентаций с контролем стиля.

## Что уже реализовано

- авторизация пользователя (JWT)
- загрузка `.pptx` и парсинг в внутреннюю структуру слайдов
- редактирование в ONLYOFFICE с обратной синхронизацией в backend
- команда-ориентированное редактирование объектов (`set_text`, `move_element`, `resize_element`, `set_geometry`, `add_text_element`)
- агентный endpoint для правок по промпту
- библиотека шаблонов и извлечение brandbook
- подбор релевантных слайдов (slide matching)
- экспорт в `pptx` и `pdf`
- история изменений презентации (audit trail)

## Монорепозиторий

- `backend/` — FastAPI + `uv`
- `frontend/` — Next.js + Mantine + `bun`
- `infra/garage/garage.toml` — конфигурация Garage
- `infra/garage/bootstrap.sh` — автоподготовка Garage (layout + key + bucket)
- `docker-compose.yml` — полный запуск приложения
- `docker-compose.local.yml` — локальная инфраструктура для ручного старта backend/frontend
- `Taskfile.yml` — команды разработки

## Хранилища и инфраструктура

- `Postgres` — пользователи, метаданные шаблонов/презентаций, аудит
- `Garage (S3)` — исходные файлы `.pptx` (в compose запускается `garage-init`, который автоматически создает key и bucket)
- `Qdrant` — векторный индекс слайдов
- `ONLYOFFICE` — полнофункциональный редактор

## Быстрый старт (Docker)

```bash
cp backend/config.example.yaml backend/config.yaml
docker compose up --build
```

Доступно после старта:

- Frontend: `http://localhost:3000`
- Backend: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`
- ONLYOFFICE: `http://localhost:8082`
- Qdrant: `http://localhost:6333`
- Garage UI: `http://localhost:3909`

`garage-init` выполняется автоматически как one-shot сервис и подготавливает S3-слой для backend.

Логин по умолчанию:

- `admin / novabanner`

## Локальная разработка (инфра в Docker, сервисы руками)

```bash
cp backend/config.example.yaml backend/config.yaml
task infra-up
```

Backend:

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --reload-include '*.yaml' --reload-include '*.yml' --port 8000
```

Для временных переопределений без правки YAML используйте env с `__`, например `LLM__PROVIDER=groq`.

Frontend:

```bash
cd frontend
cp .env.example .env.local
bun install
bun run dev
```

## Taskfile

- `task infra-up` / `task infra-down` / `task infra-logs`
- `task backend-install` / `task backend`
- `task backend-openai` / `task backend-openrouter-free` / `task backend-groq` / `task backend-google-ai-studio`
- `task frontend-install` / `task frontend`
- `task validate-parser`

## UX-маршруты frontend

- `/` — рабочая панель (генерация с нуля или улучшение существующей)
- `/templates` — библиотека шаблонов и brandbook
- `/editor` — редактор ONLYOFFICE + AI-правки + история
