# Контракт API

База: `http://127.0.0.1:8000`. Все ответы JSON, время — ISO 8601 UTC. Интерактивно: `/docs`.

## Реализовано
| Метод | Путь | Описание |
|---|---|---|
| GET | `/api/health` | `{"status":"ok"}` |
| GET | `/api/apiaries` | список пасек |
| POST | `/api/apiaries` | создать пасеку (`ApiaryCreate`) |
| GET | `/api/apiaries/{id}/weather` | текущая погода с давлением и прогноз Open-Meteo на 10 дней; при недоступности сети возвращает ранее кешированный ответ с `stale: true`, иначе 502 |
| GET | `/api/pesticides` | зарегистрированные в `PesticideField` участки: `id`, `name`, `owner`, `chemical`, `hazard_class`, `polygon` (`[[lat, lon], ...]`), `treated_at`, `safe_after`, `is_active`; не создаёт и не дополняет данные из внешних источников |
| GET | `/api/apiaries/{id}/risks` | `{apiary_id, apiary_name, coordinates, radius_m, fields, warnings}`; `fields` содержит валидные участки на расстоянии до 3000 м от пасеки, расстояние вычисляется до границы полигона (0 м, если пасека внутри), дополнительно возвращаются `distance_m`, `risk_level`, `is_active`; `warnings` — участки с `safe_after` позже текущего UTC; 404 если пасека не найдена, 422 при невалидных координатах пасеки; некорректные полигоны, классы опасности вне 1–4 и даты `treated_at > safe_after` игнорируются |
| GET | `/api/apiaries/{id}/hives` | ульи пасеки |
| POST | `/api/hives` | создать улей (`HiveCreate`) |
| GET | `/api/hives/{id}` | улей |
| POST | `/api/readings` | пакет показаний: `{"readings":[ReadingIn,...]}` → `{"accepted":N}` |
| GET | `/api/hives/{id}/readings?from=&to=&bucket=raw\|hour\|day` | ряд показаний; для hour/day — средние, вес — последний в интервале |
| GET | `/api/hives/{id}/latest` | последнее показание или 404 |
| GET | `/api/hives/{id}/summary` | индекс 0–5, компоненты, статус и последнее показание; анализирует историю за 24 часа; 404 если улей или показания не найдены |
| GET | `/api/alerts?hive_id=&resolved=` | список тревог от новых к старым; фильтры по улью и состоянию решения |
| POST | `/api/alerts/{id}/resolve` | отметить тревогу решённой; 404, если тревога не найдена |
| POST | `/api/alerts/{id}/advice` | получить информационный совет LLM и сохранить в `advice`; 404 если тревога не найдена, 503 если конфигурация LLM отсутствует, 502 если провайдер недоступен или вернул некорректный JSON |
| GET | `/api/tasks?hive_id=&from=&to=` | список задач по сроку; `from` включительно, `to` исключительно; сортировка по сроку |
| POST | `/api/tasks` | создать задачу: `hive_id`, `title`, `due_at`, опционально `remind_at`, `assignee`; 404 если улей не найден |
| POST | `/api/tasks/{id}/complete` | отметить задачу выполненной; 404 если задача не найдена |
| GET | `/api/journal?hive_id=&from=&to=` | записи журнала от новых к старым; диапазон времени необязательный, `to` исключительно |
| POST | `/api/journal` | создать запись: `hive_id`, `kind` (`inspection\|feeding\|treatment\|auto\|note`), `text`, опционально `ts`, `data`, `author`; 404 если улей не найден |
| GET | `/api/rentals/listings` | публично — только одобренные объявления; фильтр `status=draft\|pending\|approved\|rejected` доступен только с `X-Moderator-Token` |
| GET | `/api/rentals/listings/{id}` | публичная карточка только одобренного объявления: `id`, `apiary_id`, `apiary_name`, `region`, `latitude`, `longitude`, `hive_id`, `hive_number`, `title`, `description`, `price_rub`; статус и фотографии не раскрываются, иначе 404 |
| POST | `/api/rentals/listings` | создать черновик по `apiary_id`, `hive_id`, `title`, `description`, `price_rub`; проверяет существование пасеки и принадлежность ей улья |
| POST | `/api/rentals/listings/{id}/orders` | оформить заказ только на одобренное объявление: `renter_name` (1–120 символов), `renter_email`, опционально `label_text` (до 80 символов); создает заказ `new`, отправляет одноразовый код на email и возвращает `id`, `listing_id`, `status`, `created_at`; SMTP должен быть настроен, ошибки доставки возвращают 502/503. Локальная команда seed использует `X-Demo-Seed: true` только с loopback-адреса без `X-Forwarded-For`, помечает заказ подтверждённым без отправки email и возвращает также `created` и локальный bearer-токен для кабинета. |
| POST | `/api/rentals/email/request-code` | тело `{"email":"..."}`; отправляет код для получения доступа к заказам этого email, срок действия 10 минут |
| POST | `/api/rentals/email/verify` | тело `{"email":"...","code":"000000"}`; одноразовая проверка (до 5 попыток), возвращает bearer-токен с доступом на 30 дней |
| GET | `/api/rentals/orders` | приватный список заказов текущего email; требует `Authorization: Bearer <access_token>`, включает `listing` с безопасными данными объявления, пасеки и улья; чужие заказы недоступны |
| POST | `/api/rentals/listings/{id}/submit` | передать черновик на проверку (`draft` → `pending`); требует `X-Moderator-Token` до появления авторизации владельцев |
| POST | `/api/rentals/listings/{id}/moderate` | решение модератора (`pending` → `approved\|rejected`), требует `X-Moderator-Token` |

Email заказов и коды доступа хранятся отдельно от legacy `rental_order`: это сохраняет совместимость SQLite без изменения существующей таблицы через `create_all`. SMTP настраивается только через `SMTP_HOST`, `SMTP_PORT` (по умолчанию 587), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_SENDER` (по умолчанию `SMTP_USER`); перед отправкой используется STARTTLS. Код и bearer-токен в базе хранятся только как SHA-256-хеши. Старые записи `rental_order` без email не появляются в кабинете. Токен привязан к email и выдает только соответствующие заказы.

Для всех непубличных операций объявлений задайте секрет `RENTAL_MODERATOR_TOKEN` в окружении API. Без настроенного секрета или при неверном токене API отвечает `403`. Это временная MVP-граница доступа: система пока не имеет учётных записей и не подтверждает владение пасекой, поэтому создание объявления не доказывает, что отправитель — её владелец; отправка черновика на модерацию ограничена тем же доверенным токеном. Допустимы только переходы `draft` → `pending` → `approved|rejected`; повторный или недопустимый переход отвечает `409`. Новые объявления всегда создаются в `draft` и не видны в публичной выдаче.

`POST /api/alerts/{id}/advice` использует OpenAI-совместимый `POST {LLM_BASE_URL}/chat/completions`.
Конфигурация берётся только из переменных окружения `LLM_API_KEY`, `LLM_BASE_URL` и `LLM_MODEL`.
Тело запроса содержит тревогу и требует `response_format: {"type":"json_object"}`; ожидаемый ответ провайдера —
строка JSON с единственным непустым строковым полем `advice`, например `{"advice":"Проверьте..."}`.
Таймаут запроса — 10 секунд. Совет информационный: API не выполняет действий на основании текста модели.

`GET /api/apiaries/{id}/weather` получает данные с публичного Open-Meteo Forecast API без ключа, таймаут — 5 секунд. Ответ содержит `apiary_id`, `apiary_name`, `coordinates`, `timezone`, `current` (температура, ощущаемая температура, влажность, осадки, код погоды, ветер и давление) и `daily` (дата, код погоды, максимум/минимум температуры и вероятность осадков на 10 дней). Успешные ответы кешируются в памяти на 10 минут по координатам (округление до 4 знаков). При создании пасеки широта должна быть в диапазоне −90…90, долгота −180…180.

Ответ текущей погоды содержит также `current.pressure_hpa` и `current.pressure_mmhg`; `daily` содержит прогноз на 10 дней. При ошибке поставщика используется кешированный ответ (если доступен) с признаком `stale: true`.

`GET /api/hives/{id}/profile` возвращает поля семьи (`frame_count`, `colony_strength`, `brood_frames`, `inspection_tags`), матки (`queen_year`, `queen_mark`, `queen_breed`), устройства `devices`, фотографии `photos` и аудиозаписи `audio`. `PUT /api/hives/{id}/profile` обновляет поля семьи и матки. `POST /api/hives/{id}/devices` добавляет устройство (`name`, `status`, `battery_percent`); `POST /api/hives/{id}/media` добавляет фото или аудиозапись (`kind`, `url`, опциональные `captured_at`, `title`). Для всех четырёх маршрутов неизвестный улей возвращает 404.

### ReadingIn
```json
{"hive_id":1,"ts":"2026-11-18T10:00:00Z","temp_in":34.8,"temp_out":12.1,"humidity":61,
 "co2_ppm":4200,"weight_kg":48.3,"sound_db":47,"sound_freq_hz":240,"tilt_deg":1.2,"lid_open":false}
```

Этап 2.3 добавляет внутреннюю функцию FFT-анализа `analyze_audio(samples, sample_rate_hz)`; она не является HTTP-эндпоинтом. `POST /api/readings` по-прежнему принимает агрегированные `sound_db` и `sound_freq_hz`, а модель `Reading` не хранит аудиосэмплы. Приём аудио и публикация результата FFT потребуют отдельного согласования формата/жизненного цикла данных; отдельный endpoint запланирован, но путь и схема пока не утверждены.

## Запланировано
| Метод | Путь | Этап |
|---|---|---|
| POST | endpoint приёма аудио и FFT-анализа (путь/схема TBD) | 2.3, после согласования контракта |
| GET/POST | `/api/rentals/orders` | 6.2+ |
| POST | `/api/fgis/mercury/vsd` | создать демонстрационный ВСД, 7.1 |
| GET | `/api/fgis/mercury/vsd/{document_id}/pdf` | скачать PDF демонстрационного ВСД текущего процесса API, 7.1 |

### Демонстрационный ВСД ФГИС «Меркурий» (этап 7.1)
`POST /api/fgis/mercury/vsd` принимает `apiary_id`, `recipient`, `product_name`, `weight_kg`, `batch_number`, `production_date`, `expiry_date` и `examination_conclusion`. Пасека должна существовать; масса должна быть положительной, даты — ISO `YYYY-MM-DD`, а срок годности не может предшествовать дате выработки. Ответ содержит `document_id`, `issued_at`, сведения пасеки, поля партии, `document_type: "DEMO_VSD"` и `disclaimer`. Запись хранится только в памяти процесса API до перезапуска и не является реестром или официальным документом. `GET /api/fgis/mercury/vsd/{document_id}/pdf` возвращает PDF (`application/pdf`) либо 404, если документ неизвестен текущему процессу. И JSON, и PDF явно помечены как «ДЕМОНСТРАЦИОННЫЙ ДОКУМЕНТ (заглушка ФГИС «Меркурий»)» и указывают, что это не официальный государственный ВСД.

## Демонстрационные данные (этап 8.1)
Из корня репозитория команда `\.venv\Scripts\python -m apps.api.app.seed_demo --dry-run` показывает состав набора без изменений. `\.venv\Scripts\python -m apps.api.app.seed_demo` обращается к запущенному API, готовит 3 пасеки/45 ульев, недостающую контрольную телеметрию, задачи, журнал, объявления, локальный заказ и ВСД в памяти процесса. Для повторного запуска используются идентификаторы demo-записей и пары `hive_id + ts`; ничего существующего не удаляется и не перезаписывается. Полный сценарий и порядок экранов: `docs/demo-scenario.md`.

### Голосовой ввод (этап 5.1)
`POST /api/voice` принимает `multipart/form-data`: обязательные поля `hive_id` (целое число) и `audio` (файл). Допустимы MIME-типы `audio/mpeg`, `audio/wav`, `audio/x-wav`, `audio/mp4`, `audio/x-m4a`, `audio/ogg`, `audio/webm`, `audio/flac` с соответствующим расширением. Максимальный размер — 20 MiB. Ответ `201` — созданный `JournalEntry`; `404` — улей не найден, `413` — размер превышен, `415` — пустой/неподдерживаемый аудиофайл, `503` — отсутствующая/ошибочная конфигурация, `502` — ошибка STT/LLM или некорректный ответ LLM. Аудио временно записывается в системный temp-каталог, удаляется после распознавания и не хранится в базе или репозитории.

STT использует `faster-whisper`, загружаемый лениво при первом запросе. Установка необязательной тяжёлой зависимости: `python -m pip install faster-whisper`; CPU по умолчанию использует `STT_MODEL=small`, `STT_LANGUAGE=ru`, `STT_DEVICE=cpu`, `STT_COMPUTE_TYPE=int8`. Параметры можно задавать через окружение; допустимые устройства `cpu`/`cuda`, типы вычислений `int8`, `int8_float16`, `float16`, `float32`. Первый запрос загружает модель faster-whisper из источника моделей и требует сетевого доступа; веса не загружаются при импорте API и в тестах.

LLM берёт ключ и endpoint только из `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` и возвращает JSON с `kind` (`inspection|feeding|treatment|auto|note`), `text` (1–4000 символов) и объектом `data`. Записывается только прошедший валидацию объект журнала; других действий по тексту LLM не выполняется.
