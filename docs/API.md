# FitMe API

Базовый путь `/api`. Полная схема — Swagger `http://localhost:8000/docs` (dev).
Ошибки: `{"detail": "текст"}` или для полей `{"detail": [{"loc": ["body","buyer","height_cm"], "msg": "…"}]}`.

## Публичные
| Метод | Путь | Тело / ответ |
| --- | --- | --- |
| GET | `/api/health` | `{status, postgres, redis}`; 503, если что-то недоступно |
| GET | `/api/config` | `{max_screens, max_photos, required_fields, photo_retention_days, max_upload_mb, try_on_enabled, try_on_provider}` (`openai`, если задан `OPENAI_API_KEY`, иначе `gemini` при `GEMINI_API_KEY`, иначе примерка выключена) |
| POST | `/api/uploads` | multipart: `file`, `kind` = `product_screen` \| `buyer_photo` → 201 `{id, kind, width, height, size}`; 413 / 415 / 429 |
| GET | `/api/product-preview?url=` | что движок импорта прочитал по ссылке (см. «Импорт карточки товара») → `{title, garment_type, status, message, sizes[], size_table}`; `status: null`, если это не ссылка. Ответ кешируется — анализ и примерка берут ту же карточку без нового запроса к магазину; 60 запросов в час с IP |
| POST | `/api/analyses` | `{product: {source_url?, screen_ids[], size_text?, characteristics: {composition?, fit?, length?}, details?, garment_type? (top\|bottom\|full\|shoes)}, buyer: {height_cm, weight_kg, chest?, waist?, hips?, shoulders? (ширина плеч, см), sleeve_length? (длина рукава, см), inseam? (длина ног по внутреннему шву, 50–110), thigh? (обхват бедра одной ноги, 35–90), neck? (обхват шеи, 28–55), foot_length? (длина стопы, 12–35, до 0,1 см), foot_width? (ширина стопы, 5–14), reference_item? (вещь, которая хорошо сидит, до 300 символов), gender? (female\|male), body_type? (hourglass\|trapezoid\|rectangle\|pear\|inverted_triangle\|apple; у мужчин pear = «треугольник», apple = «овал»), usual_size?, fit_preference? (tight\|regular\|loose\|oversize), description?, photo_ids[], consent}}` → 201 `{id, status}` (`done` сразу, если ответ взят из кеша) |
| GET | `/api/analyses/{id}` | `{id, status, created_at, result: FitResult\|null, error, feedback, product{…}, buyer{…, photos_count}, try_on_sizes: [{size, summary}], try_ons: [{id, size, status}]}` |
| POST | `/api/analyses/{id}/feedback` | `{value: "up"\|"down"}` → 204 |
| POST | `/api/analyses/{id}/try-ons` | `{size, photo_id?, consent}` → 201 `{id, status}`. Новое фото (`buyer_photo`) — с `consent: true`; без `photo_id` берётся фото из анкеты (согласие дано в форме), и повторный запрос на тот же размер возвращает ту же примерку; 503 без ключа OpenAI или Gemini, 409 пока анализ не готов, 422 размер не из `try_on_sizes`; 10 в час с IP |
| GET | `/api/try-ons/{id}` | `{id, status, size, fit_summary, image_url\|null, error}` |
| GET | `/api/try-ons/{id}/image` | JPEG примерки (`Cache-Control: private`); 404 после удаления по сроку хранения |

`FitResult` — см. `backend/app/schemas/fit_result.py`.

## Импорт карточки товара
| Метод | Путь | Тело / ответ |
| --- | --- | --- |
| POST | `/api/v1/products/import` | `{url, ocr?: bool}` → всегда 200 `ImportedProduct`: `{status (ok\|partial\|blocked\|not_found\|unsupported\|invalid_url\|throttled\|error), message, source{url, final_url, marketplace, adapter, methods[], fetched_at, cached}, product{title, brand, description, category, garment_type, sku, colors[], materials[{name, percent}], composition_text}, price{amount, currency}\|null, availability, images[{url, kind: product\|size_chart}], variants[{sku, color, size, price, availability, image}], sizes[{label, availability}], size_tables[{measurement_type: garment\|body\|unknown, unit, source: api\|html\|jsonld\|ocr, title, headers[], rows[][], evidence[]}], fit{model_height_cm, model_size, fit_type, notes[]}, missing[], warnings[], rights}`; 429 — больше `IMPORT_LIMIT_PER_HOUR` ссылок в час с IP |

Значения берутся только из источника; чего нет — в `missing`. Матрица магазинов и правила —
`docs/IMPORT_AUDIT.md`. Схема — `backend/app/schemas/product_import.py`.

## Админка (cookie `fitme_admin`, httpOnly JWT)
| Метод | Путь | Назначение |
| --- | --- | --- |
| POST | `/api/admin/login` | `{email, password}` → ставит cookie; 10 попыток / 15 мин с IP |
| POST | `/api/admin/logout` | удаляет cookie |
| GET | `/api/admin/me` | `{email, role}` |
| GET | `/api/admin/prompts?key=fit_analysis` | версии, новые сверху |
| GET | `/api/admin/prompts/{id}` | одна версия |
| POST | `/api/admin/prompts` | `{system_prompt, user_template, comment?}` → новая неактивная версия (шаблон проверяется) |
| PATCH | `/api/admin/prompts/{id}` | `{is_active: true}` — активировать, остальные версии ключа выключаются |
| POST | `/api/admin/prompts/test` | `{system_prompt, user_template, analysis_id? \| case_name?}` → `{result, error, tokens_in, tokens_out, latency_ms, expected_size, size_matched}` — синхронно, ничего не сохраняет |
| GET | `/api/admin/cases` | тестовые кейсы из `backend/tests/fixtures/cases` |
| GET, PUT | `/api/admin/settings` | параметры проверки |
| GET | `/api/admin/analyses` | `page, page_size, period_days, status, verdict, feedback (up\|down\|none), prompt_version, q` → `{items, total, page, page_size, summary}` |
| GET | `/api/admin/analyses/{id}` | карточка: запрос (без фото — только их число), `result_json`, токены, ошибка |
