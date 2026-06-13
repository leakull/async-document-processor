# AI Document Processing Pipeline

Асинхронный backend-сервис для обработки документов (PDF, DOCX). Сервис принимает файл от пользователя, сохраняет в MinIO (S3), запускает распределённый пайплайн обработки через Celery (параллельный перевод + суммаризация), и транслирует статус выполнения клиенту в реальном времени через SSE.

## Технологический стек

- **Язык:** Python 3.12
- **Фреймворк:** FastAPI (async)
- **БД:** PostgreSQL 16 + SQLAlchemy 2.0 (async) + Alembic
- **Очередь задач:** Celery + RabbitMQ
- **Кэш / Pub-Sub:** Redis 7
- **Объектное хранилище:** MinIO (S3-совместимое)
- **Аутентификация:** JWT (python-jose) + Argon2 + Refresh Token Blacklist
- **Rate Limiting:** Redis sliding window (per-user + per-IP)
- **Мониторинг:** Prometheus + Grafana
- **Логирование:** structlog (JSON / console)
- **Контейнеризация:** Docker + Docker Compose (multi-stage)
- **Тестирование:** pytest + pytest-asyncio + httpx (131 тест)
- **CI/CD:** GitHub Actions

## Архитектура

```
src/
├── auth/              # Аутентификация (register, login, JWT, refresh, blacklist)
├── documents/         # Управление документами (upload, CRUD, SSE, rate limiter)
├── storage/           # Клиент MinIO (async обёртка)
├── tasks/             # Celery пайплайн (parse → translate + summarize → finalize)
├── monitoring/        # Prometheus метрики
├── config.py          # Конфигурация (Pydantic Settings + .env)
├── database.py        # Async SQLAlchemy engine + UnitOfWork
├── cache.py           # Redis cache с инвалидацией
├── security.py        # Security headers middleware
├── main.py            # FastAPI приложение + lifespan
├── models.py          # Базовая DeclarativeBase + TimestampMixin
├── exceptions.py      # Глобальные обработчики ошибок
└── logging_config.py  # structlog конфигурация
```

### Паттерны проектирования

- **Repository** — изоляция SQL-запросов от бизнес-логики
- **Service Layer** — бизнес-логика с управлением транзакциями
- **Unit of Work** — централизованное управление сессиями и коммитами
- **Cache-Aside** — кэширование документов в Redis с TTL и инвалидацией
- **Chord Workflow** — параллельное выполнение задач в Celery (translate + summarize) с финальным callback

## Сущности базы данных

```mermaid
erDiagram
    USERS {
        uuid id PK
        varchar email UK
        varchar username UK
        varchar hashed_password
        boolean is_active
        timestamp created_at
        timestamp updated_at
    }

    DOCUMENTS {
        uuid id PK
        varchar filename
        varchar original_file_key
        varchar result_file_key
        enum status "UPLOADED|PROCESSING|FAILED|DONE"
        timestamp created_at
        timestamp updated_at
    }

    PROCESSING_LOGS {
        uuid id PK
        uuid document_id FK
        varchar stage
        text message
        timestamp timestamp
    }

    USERS ||--o{ DOCUMENTS : "uploads"
    DOCUMENTS ||--o{ PROCESSING_LOGS : "has logs"
```

### Индексы

| Индекс | Тип | Таблица | Назначение |
|--------|-----|---------|------------|
| `ix_documents_status` | B-tree | documents | Фильтрация по статусу |
| `ix_documents_created_at` | B-tree | documents | Сортировка по дате |
| `ix_processing_logs_document_id` | B-tree | processing_logs | Связь с документом |
| `ix_users_email` | B-tree (UNIQUE) | users | Поиск по email |
| `ix_users_username` | B-tree (UNIQUE) | users | Поиск по username |

## Celery Pipeline

```mermaid
sequenceDiagram
    participant Client
    participant API
    participant RabbitMQ
    participant Worker
    participant MinIO
    participant Redis
    participant PostgreSQL

    Client->>API: POST /api/v1/documents/upload
    API->>MinIO: Upload file
    API->>PostgreSQL: INSERT document (UPLOADED)
    API->>RabbitMQ: Dispatch pipeline
    API-->>Client: 200 {document_id}

    Worker->>RabbitMQ: Consume parse_document
    Worker->>MinIO: Download file
    Worker->>Redis: Store extracted text
    Worker->>PostgreSQL: UPDATE status (PROCESSING)

    par Parallel
        Worker->>RabbitMQ: translate_document
        Worker->>Redis: [TRANSLATED] text
    and
        Worker->>RabbitMQ: summarize_document
        Worker->>Redis: [SUMMARY] text
    end

    Worker->>RabbitMQ: finalize_document (chord callback)
    Worker->>Redis: Read translated + summary
    Worker->>MinIO: Upload report
    Worker->>PostgreSQL: UPDATE status (DONE)
    Worker->>Redis: Publish SSE event
    Redis-->>Client: SSE {status: "DONE"}
```

## Запуск

```bash
# Клонирование
git clone <repository-url>
cd document-processing

# Настройка переменных окружения
cp .env.example .env

# Запуск всех сервисов
docker-compose up -d

# Миграции
docker-compose exec app alembic upgrade head

# Просмотр API документации
open http://localhost:8000/docs
```

### Сервисы

| Сервис | Порт | Описание |
|--------|------|----------|
| API | 8000 | FastAPI приложение |
| PostgreSQL | 5432 | База данных |
| RabbitMQ | 5672 / 15672 | Брокер сообщений / Management UI |
| Redis | 6379 | Кэш + Pub-Sub |
| MinIO | 9000 / 9001 | Объектное хранилище / Console |
| Prometheus | 9090 | Сбор метрик |
| Grafana | 3000 | Дашборды |

## API Endpoints

### Аутентификация

| Метод | Путь | Описание | Авторизация |
|-------|------|----------|-------------|
| POST | `/api/v1/auth/register` | Регистрация пользователя | Нет |
| POST | `/api/v1/auth/login` | Получение JWT токенов | Нет |
| POST | `/api/v1/auth/refresh` | Обновление токенов | Нет |
| POST | `/api/v1/auth/logout` | Выход (blacklist refresh token) | Нет |
| GET | `/api/v1/auth/me` | Данные текущего пользователя | Bearer |

### Документы

| Метод | Путь | Описание | Авторизация |
|-------|------|----------|-------------|
| POST | `/api/v1/documents/upload` | Загрузка документа | Bearer |
| POST | `/api/v1/documents/batch` | Пакетная загрузка | Bearer |
| GET | `/api/v1/documents/` | Список документов (пагинация) | Bearer |
| GET | `/api/v1/documents/{id}` | Информация о документе + presigned URLs | Bearer |
| GET | `/api/v1/documents/{id}/stream` | SSE: отслеживание статуса | Bearer |
| GET | `/api/v1/documents/{id}/logs` | Логи обработки | Bearer |
| DELETE | `/api/v1/documents/{id}` | Удаление документа | Bearer |

### Системные

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/health` | Проверка здоровья (DB + Redis) |
| GET | `/metrics` | Prometheus метрики |

## Примеры запросов

### Регистрация

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","username":"testuser","password":"securepass123"}'
```

### Получение токенов

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","password":"securepass123"}'
# Response: {"access_token": "...", "refresh_token": "...", "token_type": "bearer"}
```

### Загрузка документа

```bash
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer <access_token>" \
  -F "file=@document.pdf"
# Response: {"document_id": "...", "message": "Document uploaded successfully"}
```

### Отслеживание статуса (SSE)

```bash
curl -N http://localhost:8000/api/v1/documents/{document_id}/stream \
  -H "Authorization: Bearer <access_token>"
# SSE events: PARSING → TRANSLATING → SUMMARIZING → DONE
```

### Пакетная загрузка

```bash
curl -X POST http://localhost:8000/api/v1/documents/batch \
  -H "Authorization: Bearer <access_token>" \
  -F "files=@doc1.pdf" \
  -F "files=@doc2.docx"
```

### Пагинация

```bash
curl "http://localhost:8000/api/v1/documents/?page=1&size=20" \
  -H "Authorization: Bearer <access_token>"
```

## Конфигурация

Переменные окружения (`.env`):

| Переменная | По умолчанию | Описание |
|------------|-------------|----------|
| `DATABASE_URL` | `postgresql+asyncpg://user:password@localhost:5432/docproc` | URL подключения к PostgreSQL |
| `REDIS_URL` | `redis://localhost:6379/0` | URL подключения к Redis |
| `RABBITMQ_URL` | `amqp://user:password@localhost:5672//` | URL подключения к RabbitMQ |
| `MINIO_ENDPOINT` | `localhost:9000` | MinIO endpoint |
| `MINIO_ACCESS_KEY` | `minioadmin` | MinIO access key |
| `MINIO_SECRET_KEY` | `minioadmin` | MinIO secret key |
| `MINIO_BUCKET` | `documents` | Имя бакета |
| `JWT_SECRET_KEY` | — | Секрет для подписи JWT (обязательно) |
| `JWT_REFRESH_SECRET_KEY` | — | Секрет для refresh tokens (обязательно) |
| `JWT_ALGORITHM` | `HS256` | Алгоритм шифрования JWT |
| `JWT_EXPIRE_MINUTES` | `30` | Время жизни access token |
| `JWT_REFRESH_EXPIRE_DAYS` | `7` | Время жизни refresh token |
| `MAX_UPLOAD_SIZE_MB` | `10` | Максимальный размер файла |
| `RATE_LIMIT_PER_MINUTE` | `10` | Rate limit (запросов в минуту) |
| `CORS_ORIGINS` | `["*"]` | Разрешённые origins |
| `LOG_FORMAT` | `console` | Формат логов (`console` / `json`) |

### Чеклист безопасности

- [ ] Заменить `JWT_SECRET_KEY` и `JWT_REFRESH_SECRET_KEY`
- [ ] Указать `CORS_ORIGINS` для вашего домена
- [ ] Использовать HTTPS в production
- [ ] Сменить пароль Grafana
- [ ] Сменить учётные данные MinIO
- [ ] Сменить пароль PostgreSQL

## Тестирование

```bash
# Все тесты (131 тест)
python3 -m pytest tests/ -v

# С покрытием
python3 -m pytest tests/ --cov=src --cov-report=term-missing

# Только auth
python3 -m pytest tests/test_auth.py -v

# Только documents
python3 -m pytest tests/test_documents_api.py tests/test_document_service.py tests/test_document_repository.py -v
```

### Покрытие тестами

| Модуль | Тесты |
|--------|-------|
| auth | 15 (register, login, refresh, logout, blacklist, JWT) |
| documents API | 17 (upload, batch, get, delete, SSE, validation, rate limit) |
| document service | 15 (CRUD, presigned URLs, cache, delete) |
| document repository | 12 (create, get, update, delete, logs, pagination) |
| celery tasks | 10 (parse, translate, summarize, finalize, on_failure) |
| storage | 11 (upload, download, delete, presigned URL, S3 errors, bucket) |
| events | 4 (publish, format, close, error handling) |
| schemas | 9 (validation, model config, enums) |
| exceptions | 11 (all exception classes + handler) |
| logging | 6 (setup, contextvars) |
| middleware | 6 (request_id, metrics, 404) |
| validators | 7 (file size, rate limiter) |
| cache | 5 (set, get, delete, pattern, errors) |
| **Итого** | **131** |

## Структура проекта

```
.
├── alembic/                    # Миграции базы данных
│   ├── env.py
│   └── versions/
│       ├── 001_initial.py      # documents, processing_logs
│       └── 002_add_users.py    # users
├── src/
│   ├── auth/                   # Аутентификация и авторизация
│   │   ├── models.py           # Модель User
│   │   ├── schemas.py          # Pydantic схемы
│   │   ├── repository.py       # UserRepository
│   │   ├── service.py          # Бизнес-логика (register, login, refresh, logout)
│   │   ├── jwt.py              # JWT + argon2 (create/decode tokens)
│   │   ├── blacklist.py        # Redis blacklist для refresh tokens
│   │   ├── router.py           # API роутеры (/auth/*)
│   │   ├── dependencies.py     # get_current_user, get_user_service
│   │   └── exceptions.py       # Auth ошибки
│   ├── documents/              # Модуль документов
│   │   ├── models.py           # Document, ProcessingLog ORM
│   │   ├── schemas.py          # Pydantic модели
│   │   ├── repository.py       # DocumentRepository (CRUD + pagination)
│   │   ├── service.py          # Бизнес-логика + кэширование
│   │   ├── router.py           # API роутеры (/documents/*)
│   │   ├── rate_limiter.py     # Redis sliding window (per-user + per-IP)
│   │   ├── validators.py       # Валидация размера файла
│   │   ├── dependencies.py     # FastAPI Depends
│   │   └── exceptions.py       # Document ошибки
│   ├── storage/                # Клиент MinIO
│   │   ├── client.py           # Async обёртка (upload, download, presigned URL)
│   │   └── exceptions.py
│   ├── tasks/                  # Celery задачи
│   │   ├── celery_app.py       # Конфигурация Celery
│   │   ├── document_pipeline.py # Пайплайн (parse → translate+summarize → finalize)
│   │   └── events.py           # Redis Pub/Sub (publish status)
│   ├── monitoring/
│   │   └── metrics.py          # Prometheus метрики (15 метрик)
│   ├── config.py               # Pydantic Settings
│   ├── database.py             # Async engine + UnitOfWork + pooling
│   ├── cache.py                # Redis cache с TTL
│   ├── security.py             # Security headers middleware
│   ├── main.py                 # FastAPI app + lifespan + health check
│   ├── models.py               # TimestampMixin
│   ├── exceptions.py           # AppException handler
│   └── logging_config.py       # structlog
├── tests/
│   ├── conftest.py             # Фикстуры: engine, client, auth
│   ├── test_auth.py            # Тесты аутентификации (15)
│   ├── test_documents_api.py   # Тесты API документов (17)
│   ├── test_document_service.py # Тесты сервиса (15)
│   ├── test_document_repository.py # Тесты репозитория (12)
│   ├── test_celery_tasks.py    # Тесты Celery задач (10)
│   ├── test_storage.py         # Тесты хранилища (11)
│   ├── test_events.py          # Тесты Pub/Sub (4)
│   ├── test_schemas.py         # Тесты схем (9)
│   ├── test_exceptions.py      # Тесты ошибок (11)
│   ├── test_logging.py         # Тесты логирования (6)
│   ├── test_middleware.py       # Тесты middleware (6)
│   ├── test_validators.py      # Тесты валидаторов (7)
│   └── test_cache.py           # Тесты кэша (5)
├── .github/
│   └── workflows/
│       └── ci.yml              # GitHub Actions CI/CD
├── grafana/                    # Grafana дашборды (12 панелей)
├── prometheus/                 # Prometheus конфигурация
├── requirements/
│   ├── base.txt
│   ├── dev.txt
│   └── prod.txt
├── .env.example
├── .gitignore
├── Dockerfile                  # Multi-stage (builder + runtime)
├── docker-compose.yml          # Development
├── docker-compose.prod.yml     # Production (resource limits)
├── alembic.ini
└── pyproject.toml
```

## Мониторинг

### Prometheus метрики

| Метрика | Тип | Описание |
|---------|-----|----------|
| `http_requests_total` | Counter | Общее кол-во HTTP запросов |
| `http_request_duration_seconds` | Histogram | Длительность запросов |
| `http_requests_in_progress` | Gauge | Активные запросы |
| `documents_uploaded_total` | Counter | Загруженные документы |
| `documents_processed_total{status}` | Counter | Обработанные документы |
| `pipeline_duration_seconds{stage}` | Histogram | Длительность этапов пайплайна |
| `cache_hits_total` | Counter | Попадания в кэш |
| `cache_misses_total` | Counter | Промахи кэша |
| `auth_login_success_total` | Counter | Успешные логины |
| `auth_login_failed_total` | Counter | Неудачные логины |
| `rate_limit_blocks_total` | Counter | Блокировки rate limiter |

### Grafana дашборд

12 панелей: Documents Uploaded, Processed, Error Rate, Active Processing, Cache Hit Rate, Rate Limit Blocks, HTTP Duration, HTTP by Status, Pipeline Duration, Upload Rate, Auth Metrics, Cache Performance.

## Архитектурные решения

### Celery Chord Workflow

Пайплайн обработки документа реализован как chord в Celery:

1. **Parse Task** — извлечение текста из документа (MinIO → Redis)
2. **Group (parallel)** — параллельный запуск Translate и Summarize задач
3. **Finalize Task (chord callback)** — выполняется строго после завершения обеих параллельных задач, собирает отчёт

Это обеспечивает минимальное время обработки за счёт параллелизма.

### Per-User Rate Limiting

Rate limiter использует Redis sliding window с атомарными pipeline операциями. Ключ `rate_limit:user:{user_id}` хранит.timestamp'ы запросов в Sorted Set. При превышении лимита — 429 Too Many Requests.

### JWT Refresh Token Blacklist

Refresh tokens хранят уникальный `jti` (JWT ID). При logout/refresh, `jti` добавляется в Redis blacklist с TTL = время жизни токена. При обновлении токена старый автоматически блокируется.

### Кэширование документов

- Документы кэшируются в Redis с TTL 60 секунд
- Presigned URLs кэшируются с TTL 5 минут
- Инвалидация при upload/update/delete
- Cache hit/miss отслеживаются в Prometheus

### Graceful Shutdown

При SIGTERM:
1. FastAPI завершает текущие запросы (graceful timeout 30s)
2. Закрываются соединения с Redis и PostgreSQL
3. Celery worker завершает текущие задачи

### Security Headers

Middleware добавляет заголовки:
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `X-XSS-Protection: 1; mode=block`
- `Strict-Transport-Security` (для HTTPS)
- `Referrer-Policy: strict-origin-when-cross-origin`
