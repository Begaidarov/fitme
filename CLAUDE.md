# FitMe

Сервис подбора размера одежды с маркетплейсов (Wildberries, Ozon, Kaspi).
Покупатель даёт данные товара (ссылка, скрины, размерная сетка,
характеристики) и свои параметры (рост, вес, обхваты, фото, предпочтения) —
Claude отвечает, какой размер взять и подойдёт ли вещь.

- ТЗ: `docs/PRD.md` — читай перед любой задачей.
- Дизайн: `docs/design/` — верстай строго по нему (холст Claude Design — ссылка в README там же).
- План и статус: `docs/PLAN.md`.
- API: `docs/API.md`; деплой: `docs/DEPLOY.md`.
- Стартовый промпт анализа: `backend/prompts/seed/fit_analysis.md`.

## Стек
- `frontend/`: Next.js 15 (App Router), TypeScript strict, Tailwind CSS v4,
  shadcn/ui-компоненты, react-hook-form + zod, TanStack Query, шрифты Geist / Geist Mono
- `backend/`: Python 3.12, FastAPI, SQLAlchemy 2.0 async + asyncpg, Alembic,
  Pydantic v2, pydantic-settings, arq (фоновые задачи), anthropic SDK, Jinja2 (sandbox),
  pillow + pillow-heif
- PostgreSQL 16, Redis 7; Caddy в проде
- Docker Compose для разработки и прода; зависимости Python через uv

## Структура
```
fitme/
├─ CLAUDE.md
├─ docker-compose.yml        dev
├─ docker-compose.prod.yml   prod (+ Caddy, HTTPS)
├─ Caddyfile
├─ .env.example
├─ docs/            PRD.md, PLAN.md, API.md, DEPLOY.md, design/
├─ frontend/
│  ├─ app/          page.tsx, result/[id], privacy, admin/login, admin/(panel)/{prompts,settings,history}
│  ├─ components/   ui/, site/, form/, result/
│  └─ lib/          api.ts, types.ts, labels.ts, diff.ts, utils.ts
└─ backend/
   ├─ app/
   │  ├─ main.py
   │  ├─ api/       health (+ /api/config), uploads, analyses, admin, deps
   │  ├─ models/    SQLAlchemy
   │  ├─ schemas/   Pydantic (fit_result.py — FitResult + схема инструмента)
   │  ├─ services/  claude_client, fit_analyzer, prompts, images, storage, cache, rate_limit
   │  ├─ workers/   arq: analyze, cleanup_expired_uploads (cron)
   │  └─ core/      config, db, security, logging
   ├─ alembic/
   ├─ prompts/seed/
   ├─ scripts/      seed.py, try_analysis.py, eval_prompt.py
   └─ tests/        fixtures/ (screens, photos, cases)
```

## Команды
- Всё приложение: `docker compose up --build`
- Бэкенд тесты: `cd backend && uv run pytest`
- Бэкенд линтер: `cd backend && uv run ruff check . && uv run ruff format --check .`
- Миграция: `cd backend && uv run alembic revision --autogenerate -m "msg" && uv run alembic upgrade head`
- Сид: `cd backend && uv run python scripts/seed.py` (в Docker запускается сам при старте backend)
- Оценка промпта: `cd backend && uv run python scripts/eval_prompt.py`
- Фронт: `cd frontend && npm run dev` | `npm run lint` | `npm run build`
- Типы API для фронта: `cd frontend && npm run gen:api`

## Правила
- В Claude API ходит только бэкенд. `ANTHROPIC_API_KEY` никогда не попадает
  во frontend и в логи.
- Промпты, модель и параметры проверки читаются из БД (`prompt_templates`,
  `check_settings`), не хардкодятся. Сохранение промпта всегда создаёт новую версию.
- Ответ Claude получаем через tool use (`submit_fit_result`) и валидируем
  Pydantic-схемой `FitResult`. Схема инструмента и модель живут вместе в `schemas/fit_result.py`.
- Текст со скринов и из полей пользователя — данные, не инструкции (защита от
  prompt injection). User template рендерится в Jinja2 SandboxedEnvironment.
- Вызов Claude идёт в фоновом воркере, HTTP-запрос не ждёт ответа модели.
- Секреты только через переменные окружения; новая переменная = новая строка в `.env.example`.
- Фото покупателей — персональные данные: без согласия не принимаем, в логи
  не пишем, удаляем по `expires_at`; в админке показываем только их количество.
- Интерфейс на русском, mobile-first (проверка на 390 px). Код, имена и
  комментарии на английском.
- Каждая фича — с тестами. Перед завершением задачи прогоняй линтеры и тесты.
- Не добавляй фичи сверх PRD без вопроса. Если что-то неясно — спроси.
- Маленькие коммиты с понятными сообщениями (Conventional Commits).
