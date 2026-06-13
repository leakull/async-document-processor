# AI Document Processing Pipeline

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green?logo=fastapi&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)
![Tests](https://img.shields.io/badge/Tests-131%20passed-brightgreen)
![Docker](https://img.shields.io/badge/Docker-Ready-blue?logo=docker&logoColor=white)

B2B/B2C backend service for asynchronous document processing (PDF, DOCX). Accepts files, stores in MinIO, runs Celery pipeline (parse → translate + summarize → finalize), streams status via SSE.

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Web Framework | FastAPI (async) |
| Database | PostgreSQL + asyncpg + SQLAlchemy 2.0 |
| Object Storage | MinIO (S3-compatible) |
| Task Queue | Celery + RabbitMQ |
| Cache / Pub-Sub | Redis |
| Auth | JWT (argon2 + refresh tokens) |
| Monitoring | Prometheus + Grafana |
| Logging | structlog |
| Infrastructure | Docker Compose (multi-stage) |
| Migrations | Alembic |
| CI/CD | GitHub Actions |

## API Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/v1/auth/register` | No | Register user |
| `POST` | `/api/v1/auth/login` | No | Login |
| `POST` | `/api/v1/auth/refresh` | No | Refresh tokens |
| `POST` | `/api/v1/auth/logout` | No | Logout (blacklist) |
| `GET` | `/api/v1/auth/me` | Yes | Current user |
| `POST` | `/api/v1/documents/upload` | Yes | Upload document |
| `POST` | `/api/v1/documents/batch` | Yes | Batch upload |
| `GET` | `/api/v1/documents/` | Yes | List documents |
| `GET` | `/api/v1/documents/{id}` | Yes | Get document |
| `GET` | `/api/v1/documents/{id}/stream` | Yes | SSE status |
| `GET` | `/api/v1/documents/{id}/logs` | Yes | Processing logs |
| `DELETE` | `/api/v1/documents/{id}` | Yes | Delete document |
| `GET` | `/health` | No | Health check |
| `GET` | `/metrics` | No | Prometheus metrics |

## Quick Start (Development)

```bash
# 1. Clone and configure
cp .env.example .env

# 2. Start all services
docker-compose up -d

# 3. Run migrations
docker-compose exec app alembic upgrade head

# 4. Register + Login
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@test.com","username":"testuser","password":"pass123"}'

TOKEN=$(curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","password":"pass123"}' | jq -r '.access_token')

# 5. Upload document
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@sample.pdf"

# 6. Stream status
curl -N http://localhost:8000/api/v1/documents/{id}/stream \
  -H "Authorization: Bearer $TOKEN"

# 7. Grafana dashboard
open http://localhost:3000  # admin/admin
```

## Production Deployment

### 1. Prepare environment
```bash
cp .env.production .env
# Edit .env with production values
```

### 2. Build and deploy
```bash
# Build images
docker compose -f docker-compose.prod.yml build

# Start services
docker compose -f docker-compose.prod.yml up -d

# Run migrations
docker compose -f docker-compose.prod.yml exec app alembic upgrade head
```

### 3. Verify
```bash
# Health check
curl http://localhost:8000/health

# Metrics
curl http://localhost:8000/metrics
```

### 4. SSL/TLS (recommended)
Use nginx reverse proxy with Let's Encrypt:
```nginx
server {
    listen 443 ssl http2;
    server_name api.yourdomain.com;

    ssl_certificate /etc/letsencrypt/live/api.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/api.yourdomain.com/privkey.pem;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://...` | Async PostgreSQL URL |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection |
| `RABBITMQ_URL` | `amqp://...` | RabbitMQ connection |
| `MINIO_ENDPOINT` | `localhost:9000` | MinIO endpoint |
| `JWT_SECRET_KEY` | (required) | JWT signing key |
| `JWT_REFRESH_SECRET_KEY` | (required) | Refresh token key |
| `CORS_ORIGINS` | `["*"]` | Allowed origins |
| `MAX_UPLOAD_SIZE_MB` | `10` | Max file size |
| `RATE_LIMIT_PER_MINUTE` | `10` | Rate limit |
| `LOG_FORMAT` | `console` | `console` or `json` |

### Security Checklist

- [ ] Change `JWT_SECRET_KEY` and `JWT_REFRESH_SECRET_KEY`
- [ ] Set `CORS_ORIGINS` to your domain
- [ ] Use HTTPS in production
- [ ] Change default Grafana password
- [ ] Change MinIO credentials
- [ ] Change PostgreSQL credentials

## Architecture

```mermaid
graph TB
    Client[Client] -->|HTTP| FastAPI[FastAPI App]
    FastAPI -->|Upload| MinIO[MinIO Storage]
    FastAPI -->|CRUD| PostgreSQL[PostgreSQL]
    FastAPI -->|Dispatch| RabbitMQ[RabbitMQ]
    FastAPI -->|SSE Stream| Redis[Redis Pub/Sub]
    RabbitMQ -->|Consume| CeleryWorker[Celery Worker]
    CeleryWorker -->|Download| MinIO
    CeleryWorker -->|Read/Write| Redis
    CeleryWorker -->|Update Status| PostgreSQL
    Prometheus -->|Scrape| FastAPI
    Grafana -->|Query| Prometheus
```

**Patterns:** Repository, Service Layer, Unit of Work

## Project Structure

```
src/
├── main.py                 # FastAPI app + lifespan + middleware
├── config.py               # Pydantic Settings
├── database.py             # async engine, session, UoW, pooling
├── cache.py                # Redis cache
├── security.py             # Security headers
├── exceptions.py           # Global exceptions
├── logging_config.py       # structlog
├── auth/                   # Auth module
│   ├── router.py           # /auth endpoints
│   ├── models.py           # User ORM
│   ├── schemas.py          # Pydantic models
│   ├── repository.py       # User repository
│   ├── service.py          # Auth logic
│   ├── jwt.py              # JWT + argon2
│   ├── blacklist.py        # Token blacklist
│   ├── dependencies.py     # get_current_user
│   └── exceptions.py
├── documents/              # Documents module
│   ├── router.py           # /documents endpoints
│   ├── models.py           # Document, ProcessingLog ORM
│   ├── schemas.py          # Pydantic models
│   ├── repository.py       # Document repository
│   ├── service.py          # Business logic + cache
│   ├── rate_limiter.py     # Redis rate limiter
│   ├── validators.py       # File size validation
│   ├── dependencies.py     # FastAPI deps
│   └── exceptions.py
├── storage/                # S3/MinIO client
├── tasks/                  # Celery tasks
│   ├── celery_app.py
│   ├── document_pipeline.py # async pipeline
│   └── events.py
└── monitoring/
    └── metrics.py          # Prometheus metrics
```

## Metrics

| Metric | Type | Labels |
|--------|------|--------|
| `http_requests_total` | Counter | method, endpoint, status_code |
| `http_request_duration_seconds` | Histogram | method, endpoint, status_code |
| `http_requests_in_progress` | Gauge | method, endpoint |
| `documents_uploaded_total` | Counter | |
| `documents_processed_total` | Counter | status |
| `pipeline_duration_seconds` | Histogram | stage |
| `cache_hits_total` | Counter | cache_type |
| `cache_misses_total` | Counter | cache_type |
| `auth_login_success_total` | Counter | |
| `auth_login_failed_total` | Counter | |
| `rate_limit_blocks_total` | Counter | type |

## Contributing

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
