from typing import Any, List, Optional, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
import os
from pathlib import Path

# Base project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Environment & General
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    PROJECT_NAME: str = "Enterprise Document Intelligence Platform"
    API_V1_PREFIX: str = "/api/v1"

    # Security & Auth
    SECRET_KEY: str = "change-this-ultra-secure-secret-key-in-production-min-32-chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # Tenancy & Deployment Architecture (Phase 6)
    DEPLOYMENT_MODE: str = "saas"  # "saas" or "private"
    DEFAULT_TENANT_ID: str = "default_tenant"
    ALLOW_PUBLIC_REGISTRATION: bool = True
    ALLOW_TENANT_CREATION: bool = True
    ENFORCE_TENANT_ISOLATION: bool = True
    REQUIRE_AUDITED_SUPPORT_ACCESS: bool = True
    DEFAULT_TENANT_STORAGE_LIMIT_BYTES: int = 53687091200  # 50 GB
    DEFAULT_TENANT_MONTHLY_DOC_LIMIT: int = 10000
    DEFAULT_TENANT_USER_LIMIT: int = 50
    DEFAULT_TENANT_RATE_LIMIT_PER_MINUTE: int = 120
    DEFAULT_DATA_RETENTION_DAYS: int = 365

    # PostgreSQL Database
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "document_intelligence"
    DATABASE_URL: Optional[str] = None

    # Connection Pool Settings
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_POOL_RECYCLE: int = 1800

    # Storage Paths
    UPLOAD_DIR: str = str(PROJECT_ROOT / "storage" / "uploads")
    PROCESSED_DIR: str = str(PROJECT_ROOT / "storage" / "processed")
    MAX_UPLOAD_SIZE_MB: int = 25
    ALLOWED_FILE_TYPES: Union[str, List[str]] = ["pdf", "png", "jpg", "jpeg"]

    @field_validator("ALLOWED_FILE_TYPES", mode="before")
    @classmethod
    def assemble_allowed_file_types(cls, v: Any) -> List[str]:
        if isinstance(v, str):
            v_stripped = v.strip()
            if v_stripped.startswith("[") and v_stripped.endswith("]"):
                import json
                try:
                    return json.loads(v_stripped)
                except Exception:
                    pass
            return [x.strip() for x in v_stripped.split(",") if x.strip()]
        return v

    # OCR Settings
    OCR_ENGINE: str = "tesseract"
    TESSERACT_CMD: Optional[str] = None
    PADDLEOCR_LANG: str = "en"

    # ML Inference & Thresholds
    CLASSIFIER_MODEL_PATH: str = str(PROJECT_ROOT / "models" / "registry" / "classifier")
    EXTRACTION_MODEL_PATH: str = str(PROJECT_ROOT / "models" / "registry" / "extraction")
    LAYOUT_MODEL_PATH: str = str(PROJECT_ROOT / "models" / "registry" / "layout")
    CONFIDENCE_THRESHOLD: float = 0.75
    CLASSIFICATION_CONFIDENCE_THRESHOLD: float = 0.70
    EXTRACTION_CONFIDENCE_THRESHOLD: float = 0.75
    ENABLE_GPU: bool = False

    # MLOps & Experiment Tracking
    MLFLOW_TRACKING_URI: Optional[str] = None
    MLFLOW_EXPERIMENT_NAME: str = "enterprise-document-intelligence"
    DVC_REMOTE_URL: str = str(PROJECT_ROOT / "dvc_remote")

    @property
    def effective_mlflow_tracking_uri(self) -> str:
        """
        Resolves the active MLflow tracking URI.
        Prioritizes environment variables, configured remote URI, or falls back to
        a local SQLite database in storage/mlflow/mlflow.db to enable full Model Registry functionality.
        """
        env_uri = os.getenv("MLFLOW_TRACKING_URI", "").strip()
        if env_uri:
            return env_uri
        if self.MLFLOW_TRACKING_URI and not self.MLFLOW_TRACKING_URI.startswith("http://localhost:5000"):
            return self.MLFLOW_TRACKING_URI
        mlflow_dir = PROJECT_ROOT / "storage" / "mlflow"
        mlflow_dir.mkdir(parents=True, exist_ok=True)
        db_path = (mlflow_dir / "mlflow.db").as_posix()
        return f"sqlite:///{db_path}"

    # Observability & Metrics
    PROMETHEUS_PORT: int = 9090
    GRAFANA_PORT: int = 3000
    ENABLE_METRICS: bool = True
    PROMETHEUS_METRICS_PATH: str = "/metrics"
    METRICS_SCRAPE_TOKEN: Optional[str] = None
    PROMETHEUS_SCRAPE_INTERVAL_SECONDS: int = 15

    # Drift & Monitoring Parameters
    DRIFT_PSI_THRESHOLD: float = 0.25
    DRIFT_PSI_WARNING_THRESHOLD: float = 0.10
    DRIFT_KS_ALPHA: float = 0.05
    DRIFT_KS_STATISTIC_THRESHOLD: float = 0.15
    DRIFT_CHI2_ALPHA: float = 0.05
    DRIFT_MIN_SAMPLE_SIZE: int = 30
    DRIFT_DEFAULT_WINDOW_DAYS: int = 7
    DRIFT_REFERENCE_DATASET_VERSION: str = "v1.0.0-synthetic-base"

    # Notification & Alerts
    SMTP_SERVER: str = "smtp.example.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = "alerts@example.com"
    SMTP_PASSWORD: str = "securepassword"
    ALERT_SENDER_EMAIL: str = "alerts@example.com"
    ENABLE_EMAIL_ALERTS: bool = False
    DEFAULT_REMINDER_DAYS: List[int] = [30, 15, 7, 1]
    DEADLINE_SCHEDULER_INTERVAL_MINUTES: int = 60
    ENABLE_DEADLINE_SCHEDULER: bool = True

    # Operational Agent & Tool Registry
    AGENT_PROVIDER: str = "deterministic_fallback"  # options: deterministic_fallback, openai_compatible
    AGENT_MODEL_ENDPOINT: Optional[str] = None
    AGENT_MODEL_API_KEY: Optional[str] = None
    AGENT_MODEL_NAME: str = "gpt-4o-mini"
    AGENT_MAX_ITERATIONS: int = 6
    AGENT_TIMEOUT_SECONDS: float = 30.0
    AGENT_DEFAULT_TENANT: str = "default_tenant"
    AGENT_MAX_TOKENS_PER_TURN: int = 4096

    # Private Enterprise Finance Copilot & RAG (Phase 11)
    COPILOT_ENABLED: bool = True
    COPILOT_LLM_PROVIDER: str = "deterministic"  # options: deterministic, ollama, openai_compatible
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_CHAT_MODEL: str = "llama3.2"
    OLLAMA_EMBEDDING_MODEL: str = "nomic-embed-text"
    COPILOT_REQUIRE_LOCAL_INFERENCE: bool = False
    COPILOT_REQUEST_TIMEOUT_SECONDS: float = 60.0
    COPILOT_MAX_RETRIEVED_CHUNKS: int = 5
    COPILOT_CONTEXT_WINDOW_TOKENS: int = 4096
    COPILOT_CONVERSATION_RETENTION_DAYS: int = 90

    # Frontend CORS
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Testing toggle
    TESTING: bool = False

    @property
    def sync_database_url(self) -> str:
        """Returns the PostgreSQL connection URL, or explicit DATABASE_URL if configured."""
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@"
            f"{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


settings = Settings()
