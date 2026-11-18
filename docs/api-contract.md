# Контракт API

База: `http://127.0.0.1:8000`. Все ответы JSON, время — ISO 8601 UTC. Интерактивно: `/docs`.

## Реализовано (этапы 0–4.2)
| Метод | Путь | Описание |
|---|---|---|
| GET | `/api/health` | `{"status":"ok"}` |
| GET | `/api/apiaries` | список пасек |
| POST | `/api/apiaries` | создать пасеку (`ApiaryCreate`) |
| GET | `/api/apiaries/{id}/weather` | текущая погода и прогноз на 5 дней Open-Meteo по координатам пасеки; 404 если пасека не найдена, 422 если координаты вне диапазона, 502 если провайдер недоступен или вернул неверные данные |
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

`POST /api/alerts/{id}/advice` использует OpenAI-совместимый `POST {LLM_BASE_URL}/chat/completions`.
Конфигурация берётся только из переменных окружения `LLM_API_KEY`, `LLM_BASE_URL` и `LLM_MODEL`.
Тело запроса содержит тревогу и требует `response_format: {"type":"json_object"}`; ожидаемый ответ провайдера —
строка JSON с единственным непустым строковым полем `advice`, например `{"advice":"Проверьте..."}`.
Таймаут запроса — 10 секунд. Совет информационный: API не выполняет действий на основании текста модели.

`GET /api/apiaries/{id}/weather` получает данные с публичного Open-Meteo Forecast API без ключа, таймаут — 5 секунд. Ответ содержит `apiary_id`, `apiary_name`, `coordinates`, `timezone`, `current` (температура, ощущаемая температура, влажность, осадки, код погоды и ветер) и `daily` (дата, код погоды, максимум/минимум температуры и вероятность осадков на пять дней). Успешные ответы кешируются в памяти на 10 минут по координатам (округление до 4 знаков); ошибокный ответ не кешируется. При создании пасеки широта должна быть в диапазоне −90…90, долгота −180…180.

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
| POST | `/api/voice` (multipart audio) → JournalEntry | 5 |
| GET/POST | `/api/rentals/listings`, `/api/rentals/orders` | 6 |
| POST | `/api/fgis/mercury/vsd` | 7 |
