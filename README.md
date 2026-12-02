# FitMe

Сервис подбора размера одежды с маркетплейсов на базе Claude API.

- ТЗ — [docs/PRD.md](docs/PRD.md) · план и статус — [docs/PLAN.md](docs/PLAN.md)
- Дизайн — [docs/design/](docs/design/README.md) · API — [docs/API.md](docs/API.md)
- Деплой на сервер — [docs/DEPLOY.md](docs/DEPLOY.md)
- Правила для Claude Code — [CLAUDE.md](CLAUDE.md)

## Быстрый старт (локально)

Нужен только Docker.

```bash
cp .env.example .env
# заполнить: ANTHROPIC_API_KEY, JWT_SECRET, ADMIN_EMAIL, ADMIN_PASSWORD
docker compose up --build
```

- Фронт: http://localhost:3000
- API и Swagger: http://localhost:8000/docs
- Админка: http://localhost:3000/admin (логин и пароль из `.env`)

При первом старте backend сам применит миграции и создаст промпт v1, параметры по умолчанию
и администратора.

## Первый запуск — что проверить

1. `curl localhost:8000/api/health` → `{"status":"ok",...}`.
2. Тесты бэкенда: `cd backend && uv run pytest` (SQLite + fakeredis, Claude замокан).
3. Линтеры: `cd backend && uv run ruff check .`, `cd frontend && npm install && npm run lint`.
4. Сценарий с телефона (или DevTools 390 px): скрин сетки + рост/вес → ожидание → результат.
5. Админка: изменить промпт → «Сохранить как v2» → «Тестовый прогон» на кейсе → «Активировать».
6. `cd backend && uv run python scripts/eval_prompt.py` — прогон тестовых кейсов
   (скрины кейсов лежат в `backend/tests/fixtures/screens/`).

Без `ANTHROPIC_API_KEY` всё запустится, но анализы будут завершаться ошибкой
«Что-то пошло не так».

## Прод

```bash
docker compose -f docker-compose.prod.yml up -d --build
```
Подробно — [docs/DEPLOY.md](docs/DEPLOY.md).
