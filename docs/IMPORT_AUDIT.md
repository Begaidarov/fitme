# Импорт карточки товара: аудит и матрица поддержки

Дата проверки: 2026-12-17. Проверка — один обычный запрос к реальной карточке
(браузерный User-Agent, без прокси, без cookies, без обхода защит), локально и
с продакшн-сервера Railway (`/api/product-preview`). Скрипты проверки:
`market_probe*.py` в рабочей папке сессии (не в репозитории).

## 1. Принципы, по которым построен импорт

1. **Читаем только то, что сайт отдаёт обычному посетителю**: JSON-LD
   (schema.org — разметка, которую магазины публикуют для машин), OpenGraph,
   видимый текст и HTML-таблицы размеров. Закрытые API и мобильные API не
   реверсим, капчи не решаем, TLS/браузерные отпечатки не подделываем, прокси
   не используем. Защита от ботов = статус `blocked`, а не задача на обход.
2. **robots.txt соблюдаем**: если путь карточки закрыт для `*` — статус
   `unsupported`, запрос карточки не делаем.
3. **Один запрос на ссылку покупателя** + кеш (успех — 24 ч, отказ — 30 мин; метки utm_* и подобные не различают ссылки),
   лимит на IP и на домен магазина — мы не краулер.
4. **Не выдумываем размеры.** Таблица попадает в ответ, только если её ячейки
   есть в источнике (API, HTML, JSON-LD, OCR фото). Нет данных — поле пустое и
   имя поля в `missing`.
5. **Изображения** возвращаем ссылками на сервер магазина (для показа
   покупателю и примерки), не копируем и не перепубликуем. Права — у
   продавца/бренда (`rights` в ответе).
6. **SSRF**: только http(s), порты 80/443, без логина в ссылке, все IP хоста —
   публичные; каждый редирект и каждый запрос браузера проверяется так же.
7. Платные/партнёрские API — только опциональный fallback по ключу в
   переменных окружения; по умолчанию выключены.

## 2. Аудит репозиториев

| Репозиторий | Лицензия | Свежесть / зависимости | Как добывает данные | Решение |
| --- | --- | --- | --- | --- |
| ru-marketplace-mcp | MIT | активен; httpx, опц. ключи WB/Ozon/ЯМ/Avito | без ключей — HTTP, есть режим CHROME_STEALTH, прокси, передача капчи человеку | код не берём (stealth); идеи: цена `null`, а не 0; нормализация единиц |
| Cross-Platform-Clothing-Comparison | нет | Camoufox | «обходит Cloudflare» | не берём (нет лицензии, обход) |
| MarketSpider | MIT | Selenium | cookies входа Taobao/JD/1688 | не берём (чужие аккаунты) |
| kaspi-parse-product | нет | FastAPI + Playwright + BS4 | HTML Kaspi | только справочно; у нас свой адаптер Kaspi |
| Marketplace-Parser | MIT | Playwright + curl_cffi | внутренние API Ozon/WB, подмена отпечатка | не берём (обход) |
| Market_Parser | нет | selenium-stealth | cookies | не берём |
| omkarcloud 1688-scraper | MIT | curl_cffi, прокси | платный хостинг на RapidAPI (1000 вызовов/мес бесплатно) | не берём код; как платный fallback — только после юр. проверки (сам сервис обходит защиту) |
| omkarcloud taobao-scraper | MIT | curl_cffi, резидентные прокси TW | то же | то же |
| omkarcloud alibaba-scraper | MIT | patchright, browserforge | то же | то же |
| Northxw/Pinduoduo | нет | реверс `anti_content` | подпись запросов | не берём |
| 2scraper/farfetch-scraper | MIT (2Captcha) | Playwright; Akamai отдаёт 403; с 2026-10-16 не работает | платные капча/прокси | код не берём; идея «JSON-LD сначала» — стандартная, реализована у нас |
| cyclehacker/Asos-Basic | нет | заготовка | — | не берём |
| crawl4ai | Apache-2.0 (+ требование атрибуции) | v0.9.6, 2026-11-20; тянет playwright, patchright, playwright-stealth, форк litellm | краулер общего назначения | не берём: тяжёлый, включает stealth, нам нужна одна страница |
| playwright-python | Apache-2.0 | 1.66.0, 2026-12-10; колесо 54,5 МБ + Chromium ~281 МБ (`--only-shell` меньше), нужен `/dev/shm` | честный браузер | **опционально** для страниц, которые рисуются JavaScript; без stealth |
| extruct | BSD-3 | 0.18.0, 2024-11-08, низкая активность; тянет lxml и др. | JSON-LD/microdata/OpenGraph | не берём: JSON-LD и OpenGraph уже разбираем своим кодом без зависимостей |
| PaddleOCR | Apache-2.0 | paddleocr 3.8.0, 2026-12-03; paddlepaddle CPU ~195 МБ (cp312) + модели; RAM ~1–2 ГБ | OCR; zh/en — PP-OCRv6, кириллица — мультиязычная PP-OCRv5 | **опционально** для фото таблиц размеров |

Скрытых платных API в библиотеках (playwright, extruct, PaddleOCR) нет;
crawl4ai имеет отдельный платный облачный сервис (необязателен). Скрапер-репозитории
omkarcloud и 2scraper — витрины платных сервисов (RapidAPI, 2Captcha/прокси).

Итог: **ни один скрапер-репозиторий не годится для копирования** — у части
нет лицензии, остальные работают через обход защит. Берём только идеи и
две опциональные библиотеки (Playwright, PaddleOCR).

## 3. Матрица маркетплейсов

Обозначения: ✅ читается, ⚠️ частично, ⛔ защита от ботов (`blocked`),
🚫 закрыто правилами сайта (`unsupported`).

| Маркетплейс | Проверенная карточка | Результат (локально) | Railway | Статус в FitMe | Чем читаем | Легальная альтернатива |
| --- | --- | --- | --- | --- | --- | --- |
| Wildberries | — | ✅ card.json CDN: название, состав, таблица продавца, фото, отзывы | ✅ | ✅ ok | адаптер WB | — |
| Kaspi | — | ✅ JSON в странице: характеристики, размеры, фото | ✅ | ✅ ok/partial | адаптер Kaspi | — |
| Nike | club-mens-full-zip-fleece-hoodie | ✅ 200, JSON-LD ProductGroup: 12 цветов, SKU, цены, фото; размеров в JSON-LD нет | ✅ | ⚠️ partial (размеры — на скринах) | JSON-LD | — |
| Uniqlo | E465185-000 | 403 для каталога локально | ✅ название и тип | ⚠️ partial | JSON-LD/OG | — |
| Amazon Fashion | B0DPJCWWDJ | ⚠️ 200, данных для машин (JSON-LD/OG) нет; Условия Amazon запрещают роботов для сбора данных | ⛔ пусто | ⚠️ partial / ⛔ | только общий разбор | Amazon Product Advertising API (нужен аккаунт Associates) |
| Temu | категория | ⚠️ страница отдаётся, товары рисуются JavaScript | — | ⚠️ partial; браузер (опц.) | JSON-LD/OG, Playwright | партнёрская программа (проверить условия) |
| Zara | p03245409 | ⛔ Akamai `bm-verify` (JS-проверка) | ⛔ | ⛔ blocked | — | — |
| H&M | productpage.1359410001 | ⛔ 403 Access Denied | ⛔ | ⛔ blocked | — | — |
| Mango | _17044119 | ⛔ 403 | ⛔ | ⛔ blocked | — | — |
| ASOS | prd/210979718 | ⛔ таймаут (Akamai) | ⛔ | ⛔ blocked | — | — |
| Farfetch | категория | ⛔ таймаут соединения | — | ⛔ blocked | — | партнёрская платформа Farfetch |
| Adidas | категория | ⛔ 403 | — | ⛔ blocked | — | — |
| Zalando | категория | ⛔ 403 | — | ⛔ blocked | — | партнёрский API (закрытый) |
| SHEIN | категория | ⛔ `risk/challenge` | — | ⛔ blocked | — | партнёрская программа |
| Lamoda | категория | ⛔ JS-защита Servicepipe | — | ⛔ blocked | — | — |
| Ozon | категория | ⛔ 403 | — | ⛔ blocked | — | Seller API только для своих товаров |
| AliExpress | категория | ⛔ `punish` x5sec | — | ⛔ blocked | — | AliExpress Open Platform (affiliate, ключ приложения) |
| Alibaba | product-detail | ⛔ капча `punish` | ⛔ | ⛔ blocked | — | Alibaba Open Platform |
| 1688 | offer | ⛔ капча x5sec | — | ⛔ blocked | — | 1688 Open Platform (бизнес-аккаунт) |
| Taobao | item.htm | 🚫 robots.txt закрывает карточки + x5sec, вход по аккаунту | — | 🚫 unsupported | — | Taobao Open Platform |
| Tmall | item.htm | 🚫 то же | — | 🚫 unsupported | — | Taobao Open Platform |
| Pinduoduo | goods.html | 🚫 robots.txt закрывает, карточки — в приложении | — | 🚫 unsupported | — | — |
| Trendyol | -p-4143689 | 🚫 robots.txt закрывает `/pd/`, редирект на выбор страны | — | 🚫 unsupported | — | партнёрская программа |

Вывод: честно и стабильно читаются WB, Kaspi и магазины с JSON-LD (Nike, Uniqlo
и большинство небольших магазинов). Для крупных fashion-сайтов с защитой
от ботов единственный честный путь — их партнёрские API (по ключам) или
скриншоты покупателя (уже есть в анализе, Claude читает таблицу со скрина).

## 4. Тяжёлые компоненты на Railway

| Компонент | Размер образа | Память | Включение |
| --- | --- | --- | --- |
| Playwright + chromium-headless-shell | +~150–300 МБ | ~300–500 МБ на страницу, нужен `/dev/shm` | `IMPORT_BROWSER_ENABLED=true` + `uv pip install playwright && playwright install --with-deps --only-shell chromium` |
| PaddleOCR (CPU) | +~200 МБ колесо + ~100 МБ моделей | 1–2 ГБ | `IMPORT_OCR_ENABLED=true` + `uv pip install paddlepaddle paddleocr` |

В коде оба необязательны: импортируются лениво, без них импорт работает на
JSON-LD/HTML. Решение (2026-12-17): ставим в основной образ backend
(`Dockerfile`, `ARG IMPORT_EXTRAS=1`; пакеты вне `uv.lock` — paddlex
фиксирует `PyYAML==6.0.2`). Модели PaddleOCR (мобильные PP-OCRv5:
детектор + распознаватель для ch / eslav / en) скачиваются при первом
распознавании.

**Проверка на Railway (2026-12-17):** образ собрался, Chromium и PaddleOCR
запускаются. Но проект на тарифе **trial** (~1 ГБ RAM на сервис, а в одном
контейнере API и воркер): при распознавании фото процесс API был убит по
памяти (`Killed`), сервис перезапустился.
Ещё найдено и исправлено: paddlepaddle 3.3 на CPU падает в oneDNN
(`enable_mkldnn=False`); сбой OCR больше не портит прочитанную карточку.

**Отдельный воркер импорта (2026-12-17).** Браузер и OCR вынесены в свой
сервис Railway `import-worker` — тот же образ с `SERVICE_ROLE=import-worker`
(`app/workers/import_worker.py`, очередь arq `arq:import`, одно задание за раз).
API и основной воркер только ставят задание и ждут ответ
(`product_import/remote.py`): OCR — до 60 с на фото, рендер — до 60 с. Если
воркер импорта не ответил, карточка остаётся с предупреждением, а остальные
фото уже не ждём. Backend собирается без тяжёлых пакетов (`IMPORT_EXTRAS=0`).

| Сервис | Переменные |
| --- | --- |
| backend | `IMPORT_WORKER_ENABLED=true`, `IMPORT_OCR_ENABLED=true`, `IMPORT_BROWSER_ENABLED=true`, `IMPORT_EXTRAS=0` |
| import-worker | `SERVICE_ROLE=import-worker`, `REDIS_URL=${{Redis.REDIS_URL}}`, `SENTRY_DSN=${{backend.SENTRY_DSN}}`, `IMPORT_EXTRAS=1` |

Память воркера (лимит trial — 1 ГБ): модели в покое ~560 МБ. Первое
распознавание упёрлось в 1,01 ГБ и убило процесс: PaddleOCR по умолчанию
(`text_det_limit_type="min"`) **увеличивает** фото до короткой стороны
≥ 1280 px. Теперь детектор только уменьшает (`max`, 960 px), распознавание
пачкой по 1, в памяти модель одного языка. После этого: фото — 1–4 с,
рендер страницы — 4 с, пик 836 МБ (Chromium поверх загруженной модели OCR).
Не проверено на проде: распознавание настоящей таблицы размеров с фото —
в проверенных карточках WB сетки картинкой не было.

Где используется: превью ссылки в форме, анализ (с OCR фото — таблицы
с фото идут Claude с пометкой «распознано с фото») и примерка (фото вещи,
без таблиц размеров) читают одну и ту же закешированную карточку.

Что они реально дают по матрице: браузер без stealth **не открывает**
сайты из колонки ⛔ (защита срабатывает и на настоящий Chromium с IP
дата-центра) — он помогает только страницам, которые рисуются JavaScript
без защиты (Temu-подобные). OCR полезен для таблиц размеров, которые
продавцы WB/1688/Taobao кладут картинкой в галерею.

## 5. Единый формат ответа

`POST /api/v1/products/import` `{url, ocr?: bool}` → `ImportedProduct`
(см. `backend/app/schemas/product_import.py` и `docs/API.md`). Ключевое:

- `status`: `ok` | `partial` | `blocked` | `not_found` | `unsupported` |
  `invalid_url` | `error` и `message` по-русски;
- `product`: название, бренд, описание, категория, `garment_type`
  (top/bottom/full/shoes), SKU, цвета, материалы с процентами;
- `price`, `availability`, `variants` (SKU × цвет × размер × цена × наличие),
  `sizes`;
- `size_tables[]`: `measurement_type` = `garment` (замеры изделия) |
  `body` (параметры тела покупателя) | `unknown`, `unit`, `source`
  (api/html/jsonld/ocr), `evidence` — почему так решено, ячейки как в источнике;
- `fit`: рост модели, размер на модели, тип посадки;
- `images[]` (`product` | `size_chart`), `missing[]`, `warnings[]`, `rights`.

## 6. Проверка движка на реальных ссылках (2026-12-17, локально)

| Ссылка | Статус | Что получено |
| --- | --- | --- |
| Wildberries 160737571 | ok | название, бренд, 3 цвета, состав с % (хлопок 95, спандекс 5), 13 размеров, таблица продавца → `body` (обхваты тела, RU), рост модели 165, 12 фото; цены нет (её нет в card.json) |
| Kaspi кожаная куртка | ok | название, 10 размеров (RUS), состав, силуэт, цена 8000 KZT, 5 фото; таблицы нет |
| Nike Club hoodie | partial | 12 вариантов (цвет, SKU, цена, фото), цена 52.97 USD, модель 188 см в M; размеров в JSON-LD нет |
| Amazon B0DPJCWWDJ | partial | только заголовок страницы и посадка; данных для машин нет |
| Zara, H&M, Alibaba | blocked | — (для Alibaba в сообщении — Alibaba Open Platform) |
| Taobao, Trendyol | unsupported | robots.txt, карточка не запрашивалась |
| Temu (каталог) | unsupported | редирект на вход / нет данных |
| `http://169.254.169.254/…` | invalid_url | запрос не отправлялся |

Браузер (Playwright 1.66, chromium-headless-shell) проверен вживую: Nike
рендерится (те же данные + рост модели), Zara — 403 → `blocked`, Lamoda —
страница защиты → `blocked`, Temu — редирект на вход → `unsupported`.

PaddleOCR 3.8.0: проверены установка и API (`PaddleOCR(lang=…)`, `predict`,
поля `rec_texts`/`rec_boxes`/`rec_scores`), но распознать на этой машине
нельзя — процессор без AVX (Celeron N4500), а paddlepaddle требует AVX.
Сборка таблицы из блоков текста и разметка garment/body покрыты тестами;
живой прогон OCR нужно сделать на сервере с AVX (Railway — с AVX) после
включения `IMPORT_OCR_ENABLED`.
