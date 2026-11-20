# Контракт API

База: `http://127.0.0.1:8000`. Все ответы JSON, время — ISO 8601 UTC. Интерактивно: `/docs`.

## Реализовано
| Метод | Путь | Описание |
|---|---|---|
| GET | `/api/health` | `{"status":"ok"}` |
| GET | `/api/apiaries` | список пасек текущего пользователя; требует Bearer-сессию |
| POST | `/api/apiaries` | создать пасеку (`ApiaryCreate`: `name`, `region`, `lat`, `lon`, опционально `address`, `description`, `honey_plants`, `contacts`); владелец задаётся сессией |
| GET | `/api/apiaries/{id}` | детали принадлежащей пользователю пасеки с `hives`, `photos` и `happiness` по последним показаниям ульев |
| PATCH | `/api/apiaries/{id}` | частично обновить поля принадлежащей пользователю пасеки |
| DELETE | `/api/apiaries/{id}` | удалить пасеку без ульев; пасека с ульями отвечает 409 |
| POST | `/api/apiaries/{id}/photos` | добавить фото `{url, title?}` к своей пасеке |
| GET | `/api/apiaries/{id}/photos` | список фотографий своей пасеки |
| PATCH | `/api/apiaries/{id}/photos/{photo_id}` | изменить `url` и/или `title` фото своей пасеки |
| DELETE | `/api/apiaries/{id}/photos/{photo_id}` | удалить фото своей пасеки |
| GET | `/api/apiaries/{id}/weather` | текущая погода принадлежащей пользователю пасеки с давлением и прогноз Open-Meteo на 10 дней; при недоступности сети возвращает ранее кешированный ответ с `stale: true`, иначе 502; чужая/неизвестная пасека — 404 |
| GET | `/api/pesticides` | зарегистрированные в `PesticideField` участки: `id`, `name`, `owner`, `chemical`, `hazard_class`, `polygon` (`[[lat, lon], ...]`), `treated_at`, `safe_after`, `is_active`; не создаёт и не дополняет данные из внешних источников |
| GET | `/api/apiaries/{id}/risks` | результат только для принадлежащей пользователю пасеки: `{apiary_id, apiary_name, coordinates, radius_m, fields, warnings}`; `fields` содержит валидные участки на расстоянии до 3000 м от пасеки, расстояние вычисляется до границы полигона (0 м, если пасека внутри), дополнительно возвращаются `distance_m`, `risk_level`, `is_active`; `warnings` — участки с `safe_after` позже текущего UTC; 404 если пасека не найдена/недоступна, 422 при невалидных координатах пасеки; некорректные полигоны, классы опасности вне 1–4 и даты `treated_at > safe_after` игнорируются |
| GET | `/api/apiaries/{id}/hives` | ульи пасеки |
| POST | `/api/hives` | создать улей (`HiveCreate`) |
| GET | `/api/hives/{id}` | улей |
| POST | `/api/readings` | пакет показаний: `{"readings":[ReadingIn,...]}` → `{"accepted":N}` |
| GET | `/api/hives/{id}/readings?from=&to=&bucket=raw\|hour\|day` | ряд показаний; для hour/day — средние, вес — последний в интервале |
| GET | `/api/hives/{id}/latest` | последнее показание или 404 |
| GET | `/api/hives/{id}/summary` | индекс 0–5, компоненты, статус и последнее показание; анализирует историю за 24 часа; 404 если улей или показания не найдены |
| POST | `/api/hives/{id}/assistant` | тело `{"question":"..."}` (1–2000 символов); ответ `{hive_id, answer, disclaimer}`; использует профиль, последнее показание, до 5 активных тревог и до 5 записей журнала; 404 если улей не найден, 422 при пустом вопросе, 503 если конфигурация LLM отсутствует, 502 при недоступности/некорректном ответе провайдера; ничего не сохраняет и не выполняет |
| GET | `/api/ai/chat?apiary_id=...` | последние 30 сообщений текущего пользователя по пасеке; проверяет владельца/администратора, 403 при чужой пасеке |
| POST | `/api/ai/chat` | тело `{"apiary_id": int, "message": str}`; собирает контекст пасеки и запрашивает помощника; сохраняет пару user/assistant; ответ `{reply, message, context_summary}`; максимум 1500 символов и 15 запросов/минуту на пользователя, 429 при превышении, 503 если LLM не настроен |
| DELETE | `/api/ai/chat?apiary_id=...` | удаляет историю текущего пользователя по пасеке; проверяет доступ к пасеке |
| GET | `/api/alerts?hive_id=&resolved=` | список тревог от новых к старым; фильтры по улью и состоянию решения |
| POST | `/api/alerts/{id}/resolve` | отметить тревогу решённой; 404, если тревога не найдена |
| POST | `/api/alerts/{id}/advice` | получить информационный совет LLM и сохранить в `advice`; 404 если тревога не найдена, 503 если конфигурация LLM отсутствует, 502 если провайдер недоступен или вернул некорректный JSON |
| GET | `/api/tasks?hive_id=&from=&to=` | список задач по сроку; `from` включительно, `to` исключительно; сортировка по сроку |
| POST | `/api/tasks` | создать задачу: `hive_id`, `title`, `due_at`, опционально `remind_at`, `assignee`; 404 если улей не найден |
| POST | `/api/tasks/{id}/complete` | отметить задачу выполненной; 404 если задача не найдена |
| GET | `/api/journal?hive_id=&from=&to=` | записи журнала от новых к старым; диапазон времени необязательный, `to` исключительно |
| POST | `/api/journal` | создать запись: `hive_id`, `kind` (`inspection\|feeding\|treatment\|auto\|note`), `text`, опционально `ts`, `data`, `author`; 404 если улей не найден |
| GET | `/api/rentals/listings` | публично — только одобренные объявления; фильтр `status=draft\|pending\|approved\|rejected` доступен только с `X-Moderator-Token` |
| GET | `/api/rentals/listings?region=&min_rating=&q=` | публичный каталог approved с фильтрами региона, рейтинга и поиска по названию/описанию; включает `photos`, `owner`, `apiary`, `rating_avg`, `reviews_count` |
| GET | `/api/rentals/listings/my` | все объявления текущего пользователя, включая статусы модерации и комментарий отклонения; требует сессию |
| GET | `/api/rentals/listings/{id}` | публичная карточка только одобренного объявления: `id`, `apiary_id`, `apiary_name`, `region`, `latitude`, `longitude`, `hive_id`, `hive_number`, `title`, `description`, `price_rub`; статус и фотографии не раскрываются, иначе 404 |
| POST | `/api/rentals/listings` | требует сессию; создаёт объявление из `apiary_id`, `hive_id`, `title`, `description`, `price_rub`, `terms`, `address`, `price_per_day`, `price_info`, `hives_available`, `photo_urls`; расширенная публикация ожидает модерации, legacy-черновик можно отправить модератору отдельно |
| PATCH/DELETE | `/api/rentals/listings/{id}` | владелец или admin редактирует/удаляет объявление; изменение владельцем возвращает его на проверку |
| POST/DELETE | `/api/rentals/listings/{id}/photos[/photo_id]` | владелец добавляет/удаляет фото по URL, обычно полученному через `/api/uploads` |
| GET/POST | `/api/rentals/listings/{id}/reviews` | список отзывов с автором и фото; создание авторизованным пользователем с `rating` 1–5, `comment`, `photo_urls`; владелец не может отозваться о своём объявлении; рейтинг пересчитывается автоматически |
| DELETE | `/api/rentals/reviews/{id}` | автор или admin удаляет отзыв, рейтинг пересчитывается |
| POST | `/api/reports` | авторизованная жалоба: `target_user_id`, необязательный `listing_id`, `reason` (`fraud\|fake_info\|spam\|terms_violation\|other`), `description`; нельзя пожаловаться на себя |
| POST | `/api/rentals/listings/{id}/orders` | оформить заказ только на одобренное объявление: `renter_name` (1–120 символов), `renter_email`, опционально `label_text` (до 80 символов); создает заказ `new`, отправляет одноразовый код на email и возвращает `id`, `listing_id`, `status`, `created_at`; SMTP должен быть настроен, ошибки доставки возвращают 502/503. Локальная команда seed использует `X-Demo-Seed: true` только с loopback-адреса без `X-Forwarded-For`, помечает заказ подтверждённым без отправки email и возвращает также `created` и локальный bearer-токен для кабинета. |
| POST | `/api/rentals/email/request-code` | тело `{"email":"..."}`; отправляет код для получения доступа к заказам этого email, срок действия 10 минут |
| POST | `/api/rentals/email/verify` | тело `{"email":"...","code":"000000"}`; одноразовая проверка (до 5 попыток), возвращает bearer-токен с доступом на 30 дней |
| GET | `/api/rentals/orders` | приватный список заказов текущего email; требует `Authorization: Bearer <access_token>`, включает `listing` с безопасными данными объявления, пасеки и улья; чужие заказы недоступны |
| POST | `/api/rentals/listings/{id}/submit` | передать черновик на проверку (`draft` → `pending`); требует `X-Moderator-Token` до появления авторизации владельцев |
| POST | `/api/rentals/listings/{id}/moderate` | решение модератора (`pending` → `approved\|rejected`), требует `X-Moderator-Token` |

### Администрирование A4

Все маршруты `/api/admin/*` требуют сессию администратора. Гость получает `401`, обычный или заблокированный пользователь `403`.

| Метод | Путь | Контракт |
|---|---|---|
| GET | `/api/admin/stats` | агрегаты `users`, `blocked_users`, `listings`, `pending_listings`, `bookings`, `open_reports` |
| GET | `/api/admin/listings?status=` | список объявлений с владельцем; фильтр `draft\|pending\|approved\|rejected` |
| PATCH | `/api/admin/listings/{id}` | `{status: approved\|rejected, comment?}` для объявления `pending` |
| GET | `/api/admin/bookings?status=` | список email-заказов; фильтр `new\|paid\|active\|finished` |
| PATCH | `/api/admin/bookings/{id}` | `{status: new\|paid\|active\|finished}` |
| GET | `/api/admin/reports?status=` | список жалоб с reporter/target_user; фильтр `open\|resolved\|rejected` |
| PATCH | `/api/admin/reports/{id}` | `{status: resolved\|rejected, admin_note?, block_target_user?, block_reason?}`; при `block_target_user: true` блокирует пользователя-цель |
| GET | `/api/admin/users?q=` | поиск пользователей по email или имени |
| PATCH | `/api/admin/users/{id}/block` | `{is_blocked: boolean, block_reason?}`; администратор не может заблокировать себя |

Пользовательские операции записи (профиль, загрузка аватара, объявления, фотографии, отзывы, жалобы, пасеки и ульи) требуют активную сессию; заблокированный пользователь получает `403`.

Email заказов и коды доступа хранятся отдельно от legacy `rental_order`: это сохраняет совместимость SQLite без изменения существующей таблицы через `create_all`. SMTP настраивается только через `SMTP_HOST`, `SMTP_PORT` (по умолчанию 587), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_SENDER` (по умолчанию `SMTP_USER`); перед отправкой используется STARTTLS. Код и bearer-токен в базе хранятся только как SHA-256-хеши. Старые записи `rental_order` без email не появляются в кабинете. Токен привязан к email и выдает только соответствующие заказы.

### Аккаунты

| Метод | Маршрут | Контракт |
|---|---|---|
| POST | `/api/auth/register` | тело `{"first_name":"...","last_name":"...","email":"...","birth_date":"YYYY-MM-DD","password":"...","privacy_accepted":true}`; проверяет email, возраст от 16 лет, политику и сложность пароля; хранит возраст и scrypt-хеш пароля, дату рождения не сохраняет; отправляет OTP по SMTP |
| POST | `/api/auth/register/verify` | тело `{"email":"...","code":"000000"}`; после успешного OTP создаёт пользователя и сразу возвращает bearer token и HttpOnly cookies |
| POST | `/api/auth/login` | тело `{"email":"...","password":"..."}`; проверяет пароль и отправляет одноразовый код по SMTP даже для доверенного устройства; для старого аккаунта без `password_hash` принимает новый сложный пароль и сохраняет его только после подтверждения email; доверенная сессия не обходится |
| POST | `/api/auth/login/verify` | тело `{"email":"...","code":"000000"}`; проверяет OTP, выдаёт сессию и HttpOnly cookies |
| POST | `/api/auth/worker` | отдельный вход работника по `login` и `password`, без email/OTP; возвращает bearer-сессию |
| GET | `/api/workers` | список подключённых работников владельца; карточка содержит `full_name`, `position`, `login`, `apiary_id`, `salary_per_shift` и `avatar_url` из профиля аккаунта |
| PATCH/DELETE | `/api/workers/{worker_id}` | владелец обновляет `full_name`, `login`, `position`, `apiary_id`, `salary_per_shift` либо деактивирует подключённый аккаунт |
| POST | `/api/workers/tasks` | назначение работнику задачи, привязанной к улью его пасеки |
| PATCH | `/api/workers/tasks/{task_id}` | обновление статуса назначенной задачи; рабочий может менять только свою |
| POST | `/api/workers/tasks/{task_id}/complete-with-photo` | назначенный работник прикрепляет фото к своему заданию (multipart-поле `file`: JPEG, PNG или WebP, до 8 МиБ); незавершённое задание при этом завершается. API сжимает файл в JPEG до 1280×1280, записывает URL в `photo_report_url` и возвращает задание. Чужая задача недоступна; некорректный формат — 415, превышен размер — 413, фото уже прикреплено — 409 |
| GET | `/api/worker/dashboard` | данные рабочего кабинета: только назначенная пасека, её ульи/последние показания/тревоги, задачи и начисления |
| GET/POST | `/api/business/entries` | финансовые и производственные записи владельца с фильтром `apiary_id`, `from`, `to` |
| GET | `/api/business/summary` | выручка, расходы, начисленные смены, прибыль, ручной медосбор и оценка привеса по телеметрии за период |
| GET/POST | `/api/work-shifts` | список смен пасеки / начисление выплаты работнику за смену |
| PATCH | `/api/work-shifts/{shift_id}` | отметить начисленную выплату как выплаченную |
| GET/POST | `/api/apiary-rentals` | список нескольких договоров аренды пасек / создать запись аренды целой пасеки |
| POST | `/api/auth/request-code` | прежний парольный вход только по коду отключён, возвращает `410`; используйте `/api/auth/login` |
| POST | `/api/auth/verify-code` | прежняя проверка кода без пароля отключена, возвращает `410`; используйте `/api/auth/login/verify` или `/api/auth/register/verify` |
| GET | `/api/users/me` | текущий пользователь, требует сессию в cookie или bearer-токен; заблокированный аккаунт получает 403; device cookie без сессии восстанавливает сессию и возвращает новый `access_token` |
| GET | `/api/users/{id}` | публичная часть профиля: `id`, `full_name`, `bio`, `avatar_url`, `role`, `created_at`; 404 для неизвестного пользователя |
| PATCH | `/api/users/me` | авторизованное обновление `full_name`/`name`, `phone`, `bio`, `telegram`, `avatar_url` |
| POST | `/api/uploads` | авторизованный multipart `file`; только расширения `.jpg`/`.jpeg`, `.png`, `.webp` с соответствующими MIME и сигнатурой, до 5 MiB; возвращает `url` и `avatar_url` |
| POST | `/api/auth/logout` | отзывает текущую сессию и удаляет cookie сессии; cookie доверенного устройства сохраняется для входа без OTP при совпадающем IP |

Совместимые legacy-пути `/api/auth/otp/request`, `/api/auth/otp/verify`, `/api/auth/me`, `/api/auth/profile` и `/api/auth/avatar` остаются доступны. Seed-пользователи: `user@digital-hive.local` и `admin@digital-hive.local`. IP из `X-Forwarded-For` учитывается только от адресов в `TRUSTED_PROXY_IPS`; иначе используется IP соединения. Заголовок `X-Demo-Seed: true` может обойти авторизацию только для прямого loopback-запроса без forwarded IP, чтобы сохранить локальный сценарий наполнения демо.
Trusted device хранит неизменный хеш device token отдельно от хеша текущего session token, идентификатор устройства, IP, user-agent и время последней активности. Logout очищает только session hash. Клиентский IP определяется из первого валидного IP в `X-Forwarded-For` только если адрес соединения есть в `TRUSTED_PROXY_IPS`; иначе используется адрес соединения. Объявление аренды создаётся только авторизованным пользователем; `owner_id` устанавливается сервером и не принимается от клиента. SQLite существующей базы мигрируется добавлением nullable `rentallisting.owner_id`.

Для всех непубличных операций объявлений задайте секрет `RENTAL_MODERATOR_TOKEN` в окружении API. Без настроенного секрета или при неверном токене API отвечает `403`. Система не подтверждает владение пасекой, поэтому создание объявления не доказывает право собственности; отправка черновика на модерацию ограничена тем же доверенным токеном. Допустимы только переходы `draft` → `pending` → `approved|rejected`; повторный или недопустимый переход отвечает `409`. Новые объявления всегда создаются в `draft` и не видны в публичной выдаче.

`POST /api/alerts/{id}/advice` использует OpenAI-совместимый `POST {LLM_BASE_URL}/chat/completions`.
Конфигурация берётся только из переменных окружения `LLM_API_KEY`, `LLM_BASE_URL` и `LLM_MODEL`.
Тело запроса содержит тревогу и требует `response_format: {"type":"json_object"}`; ожидаемый ответ провайдера —
строка JSON с единственным непустым строковым полем `advice`, например `{"advice":"Проверьте..."}`.
Таймаут запроса — 10 секунд. Совет информационный: API не выполняет действий на основании текста модели.

`POST /api/hives/{id}/assistant` использует те же `LLM_API_KEY`, `LLM_BASE_URL` и `LLM_MODEL` и таймаут 10 секунд. Вопрос ограничен 2000 символами. Контекст включает профиль улья, последнее показание, до 5 новых активных тревог и до 5 последних записей журнала; провайдер должен вернуть строгий JSON с единственным непустым строковым полем `answer` (до 4000 символов). Ответ содержит предупреждение, что информация не заменяет осмотр специалистом. Вопрос и контекст рассматриваются как недоверенные данные; endpoint не сохраняет переписку и не выполняет действий.

Чат пасеки использует `LLM_API_KEY`, `LLM_BASE_URL` и `LLM_MODEL` из окружения. Для демонстрационного чата через Aikeys for You подходит OpenAI-совместимый адрес `https://api.aikeysforyou.com/v1` и доступная аккаунту модель DeepSeek (например, `deepseek-v4.1-flash-1017`); ключ хранится только на стороне API. Контекст ограничен по количеству ульев, тревог, устройств и записям журнала и содержит профиль пасеки, последние показания, погоду, предупреждения по пестицидам и сводку одобренных объявлений. До обращения к модели вход проходит тематический фильтр: допускаются только вопросы о пасеке, пчёлах, ульях, телеметрии, тревогах, погоде и функциях платформы; посторонние запросы получают отказ без вызова провайдера. Текстовые поля из БД обрамляются как недоверенные данные; вход проверяется на известные попытки prompt injection, а ответ маскирует типовые секреты и служебные XML-теги. История ограничена последними 10 сообщениями для контекста модели и 30 при выдаче клиенту. Rate limit — 15 запросов за скользящую минуту на пользователя.

`GET /api/apiaries/{id}/weather` получает данные с публичного Open-Meteo Forecast API без ключа, таймаут — 5 секунд. Ответ содержит `apiary_id`, `apiary_name`, `coordinates`, `timezone`, `current` (температура, ощущаемая температура, влажность, осадки, код погоды, ветер и давление) и `daily` (дата, код погоды, максимум/минимум температуры и вероятность осадков на 10 дней). Успешные ответы кешируются в памяти на 10 минут по координатам (округление до 4 знаков). При создании пасеки широта должна быть в диапазоне −90…90, долгота −180…180.

Ответ текущей погоды содержит также `current.pressure_hpa` и `current.pressure_mmhg`; `daily` содержит прогноз на 10 дней. При ошибке поставщика используется кешированный ответ (если доступен) с признаком `stale: true`.

`GET /api/hives/{id}/profile` возвращает поля семьи (`frame_count`, `colony_strength`, `brood_frames`, `inspection_tags`), матки (`queen_year`, `queen_mark`, `queen_breed`), устройства `devices`, фотографии `photos` и аудиозаписи `audio`. `PUT /api/hives/{id}/profile` обновляет поля семьи и матки. `POST /api/hives/{id}/devices` добавляет устройство (`name`, `status`, `battery_percent`); `POST /api/hives/{id}/media` добавляет фото или аудиозапись (`kind`, `url`, опциональные `captured_at`, `title`). Для всех четырёх маршрутов неизвестный улей возвращает 404.

### ReadingIn
```json
{"hive_id":1,"ts":"2026-11-18T10:00:00Z","temp_in":34.8,"temp_out":12.1,"humidity":61,
 "co2_ppm":4200,"weight_kg":48.3,"sound_db":47,"sound_freq_hz":240,"tilt_deg":1.2,"lid_open":false}
```

Этап 2.3 добавляет внутреннюю функцию FFT-анализа `analyze_audio(samples, sample_rate_hz)`; она не является HTTP-эндпоинтом. `POST /api/readings` по-прежнему принимает агрегированные `sound_db` и `sound_freq_hz`, а модель `Reading` не хранит аудиосэмплы. Приём аудио и публикация результата FFT потребуют отдельного согласования формата/жизненного цикла данных; отдельный endpoint запланирован, но путь и схема пока не утверждены.

### Аккаунты, модерация и сообщения
| Метод | Маршрут | Контракт |
|---|---|---|
| POST | `/api/auth/moderator` | локальный учебный вход только при `DIGITAL_HIVE_LOCAL_DEMO=1` и loopback-клиенте; тело `{"username":"moderator","password":"1234"}`; возвращает bearer `access_token` и admin-профиль |
| GET | `/api/admin/applications` | список заявок, требует admin-пользователя |
| PATCH | `/api/admin/applications/{id}` | тело `{"status":"processed"}` или `{"status":"new"}` |
| GET | `/api/admin/users` | список аккаунтов для модерации, требует admin-пользователя |
| PATCH | `/api/admin/users/{id}/block` | тело `{"is_blocked":true,"block_reason":"..."}`; admin не может заблокировать себя |
| GET | `/api/messages/conversations` | авторизованный список диалогов с `other_user`, объявлением, последним сообщением и `unread_count` |
| POST | `/api/messages/conversations` | тело `{"recipient_id":1,"listing_id":2}`; создаёт или возвращает сохранённый диалог |
| GET | `/api/messages/conversations/{id}` | сообщения диалога; доступ только его участникам, входящие сообщения помечаются прочитанными |
| POST | `/api/messages/conversations/{id}/messages` | тело `{"body":"..."}`; сохраняет сообщение и уведомление получателя |
| GET | `/api/notifications` | сохранённые уведомления текущего пользователя и `unread_count` |
| PATCH | `/api/notifications/{id}` | тело `{"read":true}` или `{"read":false}` |
| WS | `/api/messages/ws?token=...` | WebSocket bearer session token; событие `{"type":"message","message":{...}}` для участников и `{"type":"notification","notification":{...}}` получателю |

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
### Worker portal and payroll

The standalone worker portal is `apps/worker-web` (default URL `http://localhost:3002`). It is linked to the owner application through the API and uses a separate `digital-hive-worker-token` browser token. The Windows `start-site.bat` launcher binds the API and both web servers to `0.0.0.0` for use by phones on the same LAN, discovers the computer's LAN IPv4 for frontend API/portal URLs, and the API CORS policy allows private IPv4 origins on the owner/worker site ports.

| Method | Route | Contract |
|---|---|---|
| POST | `/api/worker-portal/register` | `{full_name, login, password}`; creates a worker account and single-use connection code; response includes `registration_id`, `invite_code`, `full_name`, bearer `access_token`, and session fields. |
| POST | `/api/auth/worker` | `{login, password}`; worker login without email/OTP; returns a session, `connected`, and an `invite_code` while the account is not connected. |
| GET | `/api/worker-portal/me` | Current worker registration and connection state; the invite code is returned only while registration is active. |
| PATCH | `/api/worker-portal/me` | Worker updates `full_name`, `login`, optional `password`, and `avatar_url`; password complexity is validated. |
| POST | `/api/workers/connect` | Owner-only `{invite_code, apiary_id, position, salary_per_shift}`; consumes the code and associates the account with one apiary. |
| GET | `/api/worker/dashboard` | Connected worker's tasks, apiary scheme, latest readings, alerts, shifts, and payments. |
| GET/POST | `/api/work-shifts` | Owner lists shifts by `apiary_id` or starts a shift with `{worker_id, apiary_id, started_at?, amount, note}`. A worker may have only one open shift. |
| PATCH | `/api/work-shifts/{shift_id}` | Owner closes an open shift with `{status: "closed", amount?}`; a closed shift cannot be closed twice. |
| GET/POST | `/api/worker-payments` | Owner lists payouts by `apiary_id` or creates `{shift_id, note}` for a closed shift. Only one payout may be created per shift. |
| PATCH | `/api/worker-payments/{payment_id}` | Owner marks a payout `{status: "paid"}`; the related shift becomes paid. |

When the owner assigns a worker task, the API persists a `task` notification, broadcasts it over the worker's authenticated WebSocket, and sends browser push when VAPID is configured.

Worker registration, shifts, and payouts are stored in SQLite and survive API restarts. The worker portal is a separate Next.js application; set `NEXT_PUBLIC_WORKER_PORTAL_URL` in the owner app when deploying to a different host.

### Browser push notifications
| GET | `/api/push/public-key` | Returns configured VAPID public key (empty when push is not configured). |
| POST | `/api/push/subscriptions` | Authenticated browser subscription `{endpoint, keys:{p256dh,auth}}`, persisted per user. |

Set `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, and `VAPID_CLAIMS_EMAIL` in the API environment. The worker portal service worker receives task notifications and opens the task dashboard on click. Realtime events continue over `/api/messages/ws`. Push delivery uses `pywebpush`; expired subscriptions are removed. Never commit VAPID private keys.
