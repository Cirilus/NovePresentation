# Frontend (NovaBanner Web)

Next.js интерфейс NovaBanner на базе Mantine.

## UX-структура

- `/` — рабочая панель:
  - генерация презентации с нуля (по тексту/Word)
  - улучшение существующей презентации
  - быстрый доступ к последним презентациям
- `/templates` — библиотека шаблонов:
  - загрузка шаблонов
  - извлечение/обновление brandbook
  - подбор релевантных слайдов
  - создание презентации из выбранного шаблона
- `/editor` — рабочее место редактора:
  - ONLYOFFICE-редактирование
  - агентные правки по промпту
  - экспорт `pptx` / `pdf`
  - история изменений

## Технологии

- Next.js + React
- Bun
- Mantine (UI kit)

## Локальный запуск

```bash
cd frontend
cp .env.example .env.local
bun install
bun run dev
```

Открыть: `http://localhost:3000`.

## Через Docker Compose

Из корня репозитория:

```bash
docker compose up --build
```

## Дефолтные учётные данные

- `admin / novabanner`
