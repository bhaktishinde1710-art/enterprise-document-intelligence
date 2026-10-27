# Enterprise Document Intelligence Platform — Environment Variable Reference

This document provides a comprehensive specification of all configuration parameters supported by the platform across the application backend, security layer, database, and telemetry services.

---

## 1. Core Application Configuration

| Variable | Type | Default Value | Description |
| :--- | :--- | :--- | :--- |
| `PROJECT_NAME` | String | `Enterprise Document Intelligence Platform` | Platform display title in OpenAPI docs and headers. |
| `ENVIRONMENT` | String | `development` | Runtime mode: `development`, `testing`, `staging`, `production`. |
| `DEBUG` | Boolean | `False` | Enables detailed stack traces and verbose error logging. Must be `False` in production. |
| `LOG_LEVEL` | String | `INFO` | Logging severity threshold: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. |
| `API_V1_PREFIX` | String | `/api/v1` | URL route prefix for versioned REST API endpoints. |
| `DEPLOYMENT_MODE` | String | `saas` | Deployment topology: `saas` (multi-tenant) or `private` (single-tenant air-gapped). |
| `PRIVATE_TENANT_ID` | String | `default_tenant` | Default tenant identifier auto-assigned when running in `private` mode. |
| `ALLOW_PUBLIC_REGISTRATION` | Boolean | `True` | Allows unauthenticated self-service user signup. Disabled in private deployments. |
| `FRONTEND_URL` | String | `http://localhost:3000` | Frontend origin authorized for Cross-Origin Resource Sharing (CORS). |

---

## 2. Authentication, JWT & Security

| Variable | Type | Default Value | Description |
| :--- | :--- | :--- | :--- |
| `SECRET_KEY` | String | `(required)` | 256-bit cryptographically random secret string for JWT and HMAC generation. |
| `ALGORITHM` | String | `HS256` | Symmetric signature algorithm for access tokens. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Integer | `480` (8 Hours) | Lifespan of user JWT bearer access tokens before re-authentication is required. |
| `RATE_LIMIT_LOGIN_PER_MINUTE` | Integer | `5` | Maximum failed authentication attempts per IP per minute before throttling. |
| `RATE_LIMIT_API_PER_MINUTE` | Integer | `120` | General rate limit quota per authenticated API client IP. |
| `REQUIRE_AUDITED_SUPPORT_ACCESS` | Boolean | `True` | In SaaS mode, requires time-bound audited access grants for operator debugging. |

---

## 3. Database & Relational Storage

| Variable | Type | Default Value | Description |
| :--- | :--- | :--- | :--- |
| `POSTGRES_SERVER` | String | `localhost` | Hostname or IP of PostgreSQL primary node. |
| `POSTGRES_PORT` | Integer | `5432` | TCP port for PostgreSQL server. |
| `POSTGRES_USER` | String | `postgres` | Administrative or service database user. |
| `POSTGRES_PASSWORD` | String | `postgres` | Password for database user. |
| `POSTGRES_DB` | String | `document_intelligence` | Primary relational database name. |
| `DATABASE_URL` | String | `postgresql://...` | Full SQLAlchemy connection URI with credentials and connection pool flags. |
| `DB_POOL_SIZE` | Integer | `20` | Base database connection pool size per worker process. |
| `DB_MAX_OVERFLOW` | Integer | `10` | Maximum surge connections permitted beyond `DB_POOL_SIZE`. |

---

## 4. File Storage & Malware Security

| Variable | Type | Default Value | Description |
| :--- | :--- | :--- | :--- |
| `UPLOAD_DIR` | String | `./storage/uploads` | Path to persistent volume for incoming document uploads. |
| `PROCESSED_DIR` | String | `./storage/processed` | Path to persistent volume for normalized OCR outputs and extracted line caches. |
| `MAX_UPLOAD_SIZE_MB` | Integer | `25` | Maximum allowable file size per uploaded artifact in Megabytes. |
| `ALLOWED_FILE_TYPES` | String | `pdf,png,jpg,jpeg,tiff` | Comma-delimited list of accepted MIME file extensions verified via magic bytes. |
| `ENABLE_CLAMAV_SCAN` | Boolean | `False` | Toggles live TCP socket connection to ClamAV scanning daemon. |
| `CLAMAV_HOST` | String | `localhost` | Hostname for ClamAV daemon. |
| `CLAMAV_PORT` | Integer | `3310` | Port for ClamAV daemon. |

---

## 5. Machine Learning, OCR & DocOps Agent

| Variable | Type | Default Value | Description |
| :--- | :--- | :--- | :--- |
| `OCR_ENGINE` | String | `tesseract` | Primary OCR extraction engine: `tesseract`, `mock`. |
| `TESSERACT_CMD` | String | `(auto-detect)` | Explicit binary path for `tesseract.exe` or `tesseract` binary. |
| `CLASSIFIER_MODEL_PATH` | String | `./models/registry/classifier` | Path to pre-trained document classification models. |
| `EXTRACTION_MODEL_PATH` | String | `./models/registry/extraction` | Path to field extraction weights and tokenizers. |
| `CONFIDENCE_THRESHOLD` | Float | `0.75` | Minimum model confidence score before triggering human review routing. |
| `MLFLOW_TRACKING_URI` | String | `http://mlflow:5000` | Remote tracking URI for experiment metrics, artifact storage, and model registry. |
| `OPENAI_API_KEY` | String | `(optional)` | API key for external LLM inference. If omitted, built-in heuristic agent is used. |
| `AGENT_MAX_ITERATIONS` | Integer | `5` | Maximum multi-step reasoning cycles before agent terminates or awaits human action. |

---

## 6. Observability, Telemetry & Webhooks

| Variable | Type | Default Value | Description |
| :--- | :--- | :--- | :--- |
| `ENABLE_METRICS` | Boolean | `True` | Exposes Prometheus telemetry on `GET /metrics`. |
| `METRICS_PORT` | Integer | `8000` | Port hosting `/metrics` endpoint. |
| `WEBHOOK_TIMEOUT_SECONDS` | Integer | `10` | Maximum timeout when dispatching outbound transactional webhooks. |
| `WEBHOOK_MAX_RETRIES` | Integer | `5` | Maximum retry attempts for failed webhook events using exponential backoff. |
| `IDEMPOTENCY_CACHE_TTL_SECONDS` | Integer | `86400` (24h) | Time-to-live for idempotency keys stored in database/Redis. |
