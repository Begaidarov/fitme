# Деплой FitMe на сервер

Схема: один VPS с Docker. Caddy принимает HTTPS на домене, отдаёт `/api/*` в FastAPI,
остальное — в Next.js. Сертификат Let's Encrypt Caddy получает сам.

```
браузер ──https──▶ Caddy ─┬─ /api/* ──▶ backend (FastAPI, 2 воркера uvicorn)
                          └─ /*     ──▶ frontend (Next.js standalone)
                 backend ─┬─ PostgreSQL 16
                          ├─ Redis 7 (кеш, лимиты, очередь arq)
                          └─ volume uploads (скрины и фото)
                 worker (arq) ── Claude API; cron удаления фото каждые 30 минут
```

## 1. Сервер
- Ubuntu 22.04/24.04, от 2 vCPU / 4 ГБ RAM / 30 ГБ диска.
- Открыты порты 22, 80, 443.
- Нужен исходящий доступ к `api.anthropic.com` (из РФ напрямую API Anthropic недоступен —
  выбирайте сервер в регионе, где он работает, например EU).
- Установите Docker: `curl -fsSL https://get.docker.com | sh`.

## 2. Домен
A-запись домена (например `fitme.example.ru`) → IP сервера. Дождитесь, пока она начнёт резолвиться.

## 3. Код и настройки
```bash
git clone <ваш-репозиторий> fitme && cd fitme
cp .env.example .env
nano .env
```
Обязательно заполнить:

| Переменная | Значение |
| --- | --- |
| `DOMAIN` | `fitme.example.ru` |
| `FRONTEND_URL` | `https://fitme.example.ru` |
| `ANTHROPIC_API_KEY` | ключ из console.anthropic.com |
| `JWT_SECRET` | `openssl rand -hex 32` |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | вход в админку (создаётся при первом старте) |
| `POSTGRES_PASSWORD` | надёжный пароль |
| `DATABASE_URL` | `postgresql+asyncpg://fitme:<тот же пароль>@postgres:5432/fitme` |
| `NEXT_PUBLIC_API_URL` | **пусто** (фронт и API на одном домене) |
| `PRICE_INPUT_PER_MTOK`, `PRICE_OUTPUT_PER_MTOK` | цена выбранной модели за 1M токенов (для сводки в админке) |

## 4. Запуск
```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml logs -f backend   # миграции + сид
```
При старте backend сам выполняет `alembic upgrade head` и `scripts/seed.py`
(промпт v1, параметры по умолчанию, админ).

Проверка:
- `https://<домен>/api/health` → `{"status":"ok","postgres":true,"redis":true}`
- `https://<домен>/` — главная, `https://<домен>/admin` — вход в админку.
- Пройдите сценарий с телефона: скрин сетки + рост/вес → результат за 10–30 секунд.

Необязательно — браузер и OCR для чтения ссылок (нужно ещё ~1–1,5 ГБ RAM):
в `.env` поставьте `IMPORT_WORKER_ENABLED=true`, `IMPORT_OCR_ENABLED=true`,
`IMPORT_BROWSER_ENABLED=true` и запустите воркер импорта:
```bash
docker compose -f docker-compose.prod.yml --profile import up -d --build
```
На Railway это отдельный сервис `import-worker` (см. `docs/IMPORT_AUDIT.md`, раздел 4).

## 5. Обновление
```bash
git pull
docker compose -f docker-compose.prod.yml up -d --build
```
Миграции применяются автоматически.

## 6. Резервные копии
```bash
# база
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U fitme fitme | gzip > backup-$(date +%F).sql.gz
# скрины (фото удаляются сами по сроку)
docker run --rm -v fitme_uploads:/data -v $PWD:/b alpine tar czf /b/uploads-$(date +%F).tgz /data
```
Поставьте это в cron и уносите копии с сервера.

## 7. Мониторинг
- `SENTRY_DSN` / `NEXT_PUBLIC_SENTRY_DSN` — ошибки бэка (фронт: подключите `@sentry/nextjs` при необходимости).
- Логи — JSON в stdout: `docker compose -f docker-compose.prod.yml logs -f backend worker`.
  Персональные данные (замеры, фото, пароли) в логи не пишутся.

## 8. Частые проблемы
| Симптом | Что проверить |
| --- | --- |
| Caddy не получает сертификат | A-запись домена, открыт ли 80/443 |
| Анализ висит в «Подбираем размер» | `logs worker`: ключ Anthropic, доступ к api.anthropic.com |
| «Сервис ещё не настроен» | не выполнился сид — `docker compose … exec backend python scripts/seed.py` |
| Не входит в админку | `ADMIN_EMAIL/ADMIN_PASSWORD` заданы до первого старта? `COOKIE_SECURE=true` требует HTTPS |
| 413 при загрузке | файл > 10 МБ (`MAX_UPLOAD_MB`, `request_body` в Caddyfile) |

## Swagger
В проде `/docs` наружу не открыт: Caddy проксирует на backend только `/api/*`.
Схему можно получить так:
`docker compose -f docker-compose.prod.yml exec backend python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/openapi.json').read().decode())"`
или смотреть Swagger в локальном dev-окружении.
