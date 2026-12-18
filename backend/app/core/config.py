import os
from typing import Optional
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.extra_ca import trust_extra_certificates

trust_extra_certificates()

DEVELOPMENT_ENVIRONMENTS = frozenset({"development", "local", "test", "qa"})

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PASSWORD_RESET_EXPIRE_MINUTES: int = int(os.getenv("PASSWORD_RESET_EXPIRE_MINUTES", "60"))
    FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://localhost:5173")
    BACKEND_URL: str = os.getenv("BACKEND_URL", "http://localhost:8000")
    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "uploads")
    PRIVATE_UPLOAD_DIR: str = os.getenv("PRIVATE_UPLOAD_DIR", "private_uploads")
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "http://localhost:5173")
    CORS_ORIGIN_REGEX: Optional[str] = os.getenv("CORS_ORIGIN_REGEX") or None
    SMTP_HOST: Optional[str] = os.getenv("SMTP_HOST")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME: Optional[str] = os.getenv("SMTP_USERNAME")
    SMTP_PASSWORD: Optional[str] = os.getenv("SMTP_PASSWORD")
    SMTP_FROM_EMAIL: Optional[str] = os.getenv("SMTP_FROM_EMAIL")
    SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")
    OPENAI_TRANSCRIPTION_MODEL: str = os.getenv("OPENAI_TRANSCRIPTION_MODEL", "gpt-transcribe")
    OPENAI_ANALYSIS_MODEL: str = os.getenv(
        "OPENAI_ANALYSIS_MODEL", os.getenv("OPENAI_ACTION_MODEL", "gpt-5.6-luna")
    )
    OPENAI_ACTION_MODEL: Optional[str] = os.getenv("OPENAI_ACTION_MODEL")
    OPENAI_TIMEOUT_SECONDS: float = float(os.getenv("OPENAI_TIMEOUT_SECONDS", "60"))
    OPENAI_ANALYSIS_REASONING_EFFORT: str = os.getenv("OPENAI_ANALYSIS_REASONING_EFFORT", "low")
    VOICE_FEATURE_ENABLED: bool = os.getenv("VOICE_FEATURE_ENABLED", "false").lower() == "true"
    VOICE_TRANSCRIPT_SIMULATION_ENABLED: bool = os.getenv(
        "VOICE_TRANSCRIPT_SIMULATION_ENABLED", "false"
    ).lower() == "true"
    VOICE_MAX_FILE_MB: int = int(os.getenv("VOICE_MAX_FILE_MB", "25"))
    VOICE_MAX_DURATION_SECONDS: int = int(os.getenv("VOICE_MAX_DURATION_SECONDS", "600"))
    VOICE_AUDIO_RETENTION_DAYS: int = int(os.getenv("VOICE_AUDIO_RETENTION_DAYS", "30"))
    VOICE_MIN_EXECUTION_CONFIDENCE: float = float(
        os.getenv("VOICE_MIN_EXECUTION_CONFIDENCE", "0.80")
    )
    VOICE_NATURAL_RESPONSES_ENABLED: bool = os.getenv(
        "VOICE_NATURAL_RESPONSES_ENABLED", "true"
    ).lower() == "true"
    OPENAI_RESPONSE_MODEL: str = os.getenv(
        "OPENAI_RESPONSE_MODEL", os.getenv("OPENAI_RAG_MODEL", "gpt-4.1-mini")
    )
    VOICE_CONVERSATION_WINDOW_MINUTES: int = int(
        os.getenv("VOICE_CONVERSATION_WINDOW_MINUTES", "20")
    )
    AGENT_AUTO_ANALYSIS_ENABLED: bool = os.getenv("AGENT_AUTO_ANALYSIS_ENABLED", "false").lower() == "true"
    AI_REASONING_AGENT_ENABLED: bool = os.getenv("AI_REASONING_AGENT_ENABLED", "false").lower() == "true"
    AI_REASONING_MODEL: str = os.getenv(
        "AI_REASONING_MODEL", os.getenv("OPENAI_RAG_MODEL", "gpt-4.1-mini")
    )
    AI_REASONING_MAX_FINDINGS: int = int(os.getenv("AI_REASONING_MAX_FINDINGS", "10"))
    AI_REASONING_FOCUSED_CHECKS: bool = os.getenv("AI_REASONING_FOCUSED_CHECKS", "true").lower() == "true"
    DOMAIN_EVENT_WORKER_ENABLED: bool = os.getenv(
        "DOMAIN_EVENT_WORKER_ENABLED", "false"
    ).lower() == "true"
    DOMAIN_EVENT_WORKER_INTERVAL_SECONDS: int = int(os.getenv(
        "DOMAIN_EVENT_WORKER_INTERVAL_SECONDS", "10"
    ))
    DOMAIN_EVENT_WORKER_BATCH_SIZE: int = int(os.getenv(
        "DOMAIN_EVENT_WORKER_BATCH_SIZE", "20"
    ))
    DOMAIN_EVENT_LEASE_SECONDS: int = int(os.getenv(
        "DOMAIN_EVENT_LEASE_SECONDS", "300"
    ))
    DOMAIN_EVENT_MAX_ATTEMPTS: int = int(os.getenv(
        "DOMAIN_EVENT_MAX_ATTEMPTS", "5"
    ))
    DOMAIN_EVENT_BACKOFF_BASE_SECONDS: int = int(os.getenv(
        "DOMAIN_EVENT_BACKOFF_BASE_SECONDS", "10"
    ))
    DOMAIN_EVENT_BACKOFF_MAX_SECONDS: int = int(os.getenv(
        "DOMAIN_EVENT_BACKOFF_MAX_SECONDS", "900"
    ))
    IFC_FEATURE_ENABLED: bool = os.getenv("IFC_FEATURE_ENABLED", "true").lower() == "true"
    IFC_MAX_FILE_MB: int = int(os.getenv("IFC_MAX_FILE_MB", "500"))
    IFC_PARSE_TIMEOUT_SECONDS: int = int(os.getenv("IFC_PARSE_TIMEOUT_SECONDS", "600"))
    IFC_GEOMETRY_ENABLED: bool = os.getenv("IFC_GEOMETRY_ENABLED", "true").lower() == "true"
    IFC_GEOMETRY_TIMEOUT_SECONDS: int = int(os.getenv("IFC_GEOMETRY_TIMEOUT_SECONDS", "900"))
    IFC_GEOMETRY_MAX_VERTICES: int = int(os.getenv("IFC_GEOMETRY_MAX_VERTICES", "8000000"))
    IFC_GEOMETRY_WORKERS: int = int(os.getenv("IFC_GEOMETRY_WORKERS", "2"))
    IFC_MAX_ENTITY_COUNT: int = int(os.getenv("IFC_MAX_ENTITY_COUNT", "500000"))
    IFC_PARSE_MEMORY_MB: int = int(os.getenv("IFC_PARSE_MEMORY_MB", "3072"))
    IFC_COMPARISON_ENABLED: bool = os.getenv("IFC_COMPARISON_ENABLED", "true").lower() == "true"
    IFC_COORDINATION_CHECKS_ENABLED: bool = os.getenv("IFC_COORDINATION_CHECKS_ENABLED", "true").lower() == "true"
    IFC_AI_ANALYSIS_ENABLED: bool = os.getenv("IFC_AI_ANALYSIS_ENABLED", "false").lower() == "true"
    IFC_AI_MODEL: str = os.getenv("IFC_AI_MODEL", os.getenv("OPENAI_ANALYSIS_MODEL", "gpt-5.6-luna"))
    IFC_BACKGROUND_PROCESSING_ENABLED: bool = os.getenv("IFC_BACKGROUND_PROCESSING_ENABLED", "true").lower() == "true"
    IFC_MAX_CONCURRENT_PROCESSING: int = int(os.getenv("IFC_MAX_CONCURRENT_PROCESSING", "2"))
    IFC_ENGINEER_UPLOAD_ENABLED: bool = os.getenv("IFC_ENGINEER_UPLOAD_ENABLED", "false").lower() == "true"
    JOB_QUEUE: str = os.getenv("JOB_QUEUE", "default")
    JOB_RUNNER_EMBEDDED: bool = os.getenv("JOB_RUNNER_EMBEDDED", "true").lower() == "true"
    JOB_POLL_INTERVAL_SECONDS: float = float(os.getenv("JOB_POLL_INTERVAL_SECONDS", "2"))
    JOB_HEARTBEAT_SECONDS: int = int(os.getenv("JOB_HEARTBEAT_SECONDS", "15"))
    JOB_STALE_SECONDS: int = int(os.getenv("JOB_STALE_SECONDS", "120"))
    JOB_MAX_ATTEMPTS: int = int(os.getenv("JOB_MAX_ATTEMPTS", "3"))
    JOB_MAX_EXECUTION_SECONDS: int = 1800
    PRIVATE_STORAGE_BACKEND: str = os.getenv("PRIVATE_STORAGE_BACKEND", "local")

    INGESTION_ENABLED: bool = os.getenv("INGESTION_ENABLED", "true").lower() == "true"
    INGESTION_MAX_FILE_MB: int = int(os.getenv("INGESTION_MAX_FILE_MB", "200"))
    INGESTION_BACKGROUND_PROCESSING_ENABLED: bool = os.getenv(
        "INGESTION_BACKGROUND_PROCESSING_ENABLED", "true"
    ).lower() == "true"
    INGESTION_ZIP_MAX_ENTRIES: int = int(os.getenv("INGESTION_ZIP_MAX_ENTRIES", "500"))
    INGESTION_ZIP_MAX_TOTAL_MB: int = int(os.getenv("INGESTION_ZIP_MAX_TOTAL_MB", "1000"))
    INGESTION_ZIP_MAX_ENTRY_MB: int = int(os.getenv("INGESTION_ZIP_MAX_ENTRY_MB", "200"))
    INGESTION_ZIP_MAX_RATIO: int = int(os.getenv("INGESTION_ZIP_MAX_RATIO", "100"))
    INGESTION_ZIP_MAX_DEPTH: int = int(os.getenv("INGESTION_ZIP_MAX_DEPTH", "1"))
    REMINDER_SCHEDULER_ENABLED: bool = os.getenv("REMINDER_SCHEDULER_ENABLED", "true").lower() == "true"
    REMINDER_SCHEDULER_INTERVAL_SECONDS: int = int(os.getenv("REMINDER_SCHEDULER_INTERVAL_SECONDS", "300"))

    OTP_LENGTH: int = int(os.getenv("OTP_LENGTH", "6"))
    OTP_EXPIRE_MINUTES: int = int(os.getenv("OTP_EXPIRE_MINUTES", "10"))
    OTP_MAX_VERIFY_ATTEMPTS: int = int(os.getenv("OTP_MAX_VERIFY_ATTEMPTS", "5"))
    OTP_MAX_SENDS_PER_WINDOW: int = int(os.getenv("OTP_MAX_SENDS_PER_WINDOW", "5"))
    OTP_SEND_WINDOW_MINUTES: int = int(os.getenv("OTP_SEND_WINDOW_MINUTES", "15"))
    OTP_RESEND_COOLDOWN_SECONDS: int = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))
    STEP_UP_VALIDITY_MINUTES: int = int(os.getenv("STEP_UP_VALIDITY_MINUTES", "10"))
    OTP_DEV_ECHO_ENABLED: bool = os.getenv("OTP_DEV_ECHO_ENABLED", "false").lower() == "true"
    STEP_UP_PERMISSION_EDIT_BYPASS: bool = (
        os.getenv("STEP_UP_PERMISSION_EDIT_BYPASS", "false").lower() == "true"
    )
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "").strip().lower()

    REALTIME_ENABLED: bool = os.getenv("REALTIME_ENABLED", "true").lower() == "true"
    REALTIME_TICKET_TTL_SECONDS: int = int(os.getenv("REALTIME_TICKET_TTL_SECONDS", "60"))
    REALTIME_AUTH_TTL_SECONDS: int = int(os.getenv("REALTIME_AUTH_TTL_SECONDS", "30"))
    REALTIME_HEARTBEAT_SECONDS: int = int(os.getenv("REALTIME_HEARTBEAT_SECONDS", "25"))
    REALTIME_RETRY_MS: int = int(os.getenv("REALTIME_RETRY_MS", "3000"))
    REALTIME_MAX_QUEUE: int = int(os.getenv("REALTIME_MAX_QUEUE", "100"))

    RAG_ENABLED: bool = os.getenv("RAG_ENABLED", "false").lower() == "true"
    RAG_AUTO_INDEX_ENABLED: bool = os.getenv("RAG_AUTO_INDEX_ENABLED", "true").lower() == "true"
    OPENAI_EMBEDDING_MODEL: str = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
    OPENAI_RAG_MODEL: str = os.getenv("OPENAI_RAG_MODEL", "gpt-4.1-mini")
    RAG_EMBEDDING_DIMENSIONS: int = int(os.getenv("RAG_EMBEDDING_DIMENSIONS", "1536"))
    RAG_HNSW_ITERATIVE_SCAN: str = os.getenv("RAG_HNSW_ITERATIVE_SCAN", "strict_order")

    RAG_INDEX_STALE_MINUTES: int = int(os.getenv("RAG_INDEX_STALE_MINUTES", "30"))
    RAG_REAPER_ENABLED: bool = os.getenv("RAG_REAPER_ENABLED", "true").lower() == "true"
    RAG_REAPER_INTERVAL_MINUTES: int = int(os.getenv("RAG_REAPER_INTERVAL_MINUTES", "10"))
    RAG_REINDEX_MAX_ATTEMPTS: int = int(os.getenv("RAG_REINDEX_MAX_ATTEMPTS", "3"))
    RAG_REINDEX_MAX_SOURCES: int = int(os.getenv("RAG_REINDEX_MAX_SOURCES", "500"))

    RAG_CHUNK_TOKENS: int = int(os.getenv("RAG_CHUNK_TOKENS", "500"))
    RAG_CHUNK_OVERLAP: int = int(os.getenv("RAG_CHUNK_OVERLAP", "75"))
    RAG_TOP_K: int = int(os.getenv("RAG_TOP_K", "5"))
    RAG_MAX_FILE_MB: int = int(os.getenv("RAG_MAX_FILE_MB", "25"))
    RAG_MAX_PAGES: int = int(os.getenv("RAG_MAX_PAGES", "300"))

    MCP_ENABLED: bool = os.getenv("MCP_ENABLED", "false").lower() == "true"

    MCP_RATE_LIMIT_CALLS: int = int(os.getenv("MCP_RATE_LIMIT_CALLS", "120"))
    MCP_RATE_LIMIT_WINDOW_SECONDS: int = int(
        os.getenv("MCP_RATE_LIMIT_WINDOW_SECONDS", "60")
    )

    MCP_TOKEN_DEFAULT_LIFETIME_DAYS: int = int(
        os.getenv("MCP_TOKEN_DEFAULT_LIFETIME_DAYS", "30")
    )
    MCP_TOKEN_MAX_LIFETIME_DAYS: int = int(
        os.getenv("MCP_TOKEN_MAX_LIFETIME_DAYS", "90")
    )
    MCP_TOKENS_PER_USER_MAX: int = int(os.getenv("MCP_TOKENS_PER_USER_MAX", "10"))

    PUSH_ENABLED: bool = os.getenv("PUSH_ENABLED", "false").lower() == "true"
    FCM_PROJECT_ID: Optional[str] = os.getenv("FCM_PROJECT_ID")
    FCM_CREDENTIALS_FILE: Optional[str] = os.getenv("FCM_CREDENTIALS_FILE")
    FCM_CREDENTIALS_JSON: Optional[str] = os.getenv("FCM_CREDENTIALS_JSON")
    PUSH_TIMEOUT_SECONDS: float = float(os.getenv("PUSH_TIMEOUT_SECONDS", "10"))
    PUSH_ANDROID_CHANNEL_ID: str = os.getenv("PUSH_ANDROID_CHANNEL_ID", "Constrix_default")
    PUSH_WEB_ICON_PATH: str = os.getenv("PUSH_WEB_ICON_PATH", "/favicon.svg")
    PUSH_SYNCHRONOUS: bool = os.getenv("PUSH_SYNCHRONOUS", "false").lower() == "true"
    NOTIFICATION_DEV_TEST_ENABLED: bool = os.getenv(
        "NOTIFICATION_DEV_TEST_ENABLED", "false"
    ).lower() == "true"

    LOGIN_MAX_ATTEMPTS: int = int(os.getenv("LOGIN_MAX_ATTEMPTS", "10"))
    LOGIN_ATTEMPT_WINDOW_MINUTES: int = int(os.getenv("LOGIN_ATTEMPT_WINDOW_MINUTES", "15"))
    
    DATABASE_URL: str

    @model_validator(mode="after")
    def validate_voice_configuration(self):
        self.OPENAI_ACTION_MODEL = self.OPENAI_ACTION_MODEL or self.OPENAI_ANALYSIS_MODEL
        if self.VOICE_FEATURE_ENABLED and not self.OPENAI_API_KEY:
            raise ValueError(
                "VOICE_FEATURE_ENABLED=true requires OPENAI_API_KEY in the backend environment"
            )
        if not 1 <= self.VOICE_MAX_FILE_MB <= 25:
            raise ValueError("VOICE_MAX_FILE_MB must be between 1 and 25")
        if not 1 <= self.VOICE_MAX_DURATION_SECONDS <= 1800:
            raise ValueError("VOICE_MAX_DURATION_SECONDS must be between 1 and 1800")
        if not 0 <= self.VOICE_MIN_EXECUTION_CONFIDENCE <= 1:
            raise ValueError("VOICE_MIN_EXECUTION_CONFIDENCE must be between 0 and 1")
        if not 1 <= self.IFC_MAX_FILE_MB <= 2048:
            raise ValueError("IFC_MAX_FILE_MB must be between 1 and 2048")
        if not 1000 <= self.IFC_MAX_ENTITY_COUNT <= 5_000_000:
            raise ValueError("IFC_MAX_ENTITY_COUNT must be between 1000 and 5000000")
        if not 512 <= self.IFC_PARSE_MEMORY_MB <= 65536:
            raise ValueError("IFC_PARSE_MEMORY_MB must be between 512 and 65536")
        if not 100_000 <= self.IFC_GEOMETRY_MAX_VERTICES <= 50_000_000:
            raise ValueError("IFC_GEOMETRY_MAX_VERTICES must be between 100000 and 50000000")
        if not 1 <= self.IFC_GEOMETRY_WORKERS <= 8:
            raise ValueError("IFC_GEOMETRY_WORKERS must be between 1 and 8")
        if not 1 <= self.IFC_MAX_CONCURRENT_PROCESSING <= 16:
            raise ValueError("IFC_MAX_CONCURRENT_PROCESSING must be between 1 and 16")
        if not self.JOB_HEARTBEAT_SECONDS * 3 <= self.JOB_STALE_SECONDS:
            raise ValueError("JOB_STALE_SECONDS must be at least three heartbeats")
        if not 1 <= self.JOB_MAX_ATTEMPTS <= 10:
            raise ValueError("JOB_MAX_ATTEMPTS must be between 1 and 10")
        if self.JOB_MAX_EXECUTION_SECONDS < 1:
            raise ValueError("JOB_MAX_EXECUTION_SECONDS must be positive")
        if not 1 <= self.DOMAIN_EVENT_WORKER_INTERVAL_SECONDS <= 3600:
            raise ValueError(
                "DOMAIN_EVENT_WORKER_INTERVAL_SECONDS must be between 1 and 3600"
            )
        if not 1 <= self.DOMAIN_EVENT_WORKER_BATCH_SIZE <= 1000:
            raise ValueError("DOMAIN_EVENT_WORKER_BATCH_SIZE must be between 1 and 1000")
        if not 30 <= self.DOMAIN_EVENT_LEASE_SECONDS <= 86400:
            raise ValueError("DOMAIN_EVENT_LEASE_SECONDS must be between 30 and 86400")
        if not 1 <= self.DOMAIN_EVENT_MAX_ATTEMPTS <= 100:
            raise ValueError("DOMAIN_EVENT_MAX_ATTEMPTS must be between 1 and 100")
        if not 1 <= self.DOMAIN_EVENT_BACKOFF_BASE_SECONDS <= 86400:
            raise ValueError(
                "DOMAIN_EVENT_BACKOFF_BASE_SECONDS must be between 1 and 86400"
            )
        if not (
            self.DOMAIN_EVENT_BACKOFF_BASE_SECONDS
            <= self.DOMAIN_EVENT_BACKOFF_MAX_SECONDS
            <= 604800
        ):
            raise ValueError(
                "DOMAIN_EVENT_BACKOFF_MAX_SECONDS must be at least the base and at most 604800"
            )
        if not 6 <= self.OTP_LENGTH <= 10:
            raise ValueError("OTP_LENGTH must be between 6 and 10")
        if not 1 <= self.OTP_EXPIRE_MINUTES <= 30:
            raise ValueError("OTP_EXPIRE_MINUTES must be between 1 and 30")
        if not 1 <= self.OTP_MAX_VERIFY_ATTEMPTS <= 10:
            raise ValueError("OTP_MAX_VERIFY_ATTEMPTS must be between 1 and 10")
        if not 1 <= self.STEP_UP_VALIDITY_MINUTES <= 60:
            raise ValueError("STEP_UP_VALIDITY_MINUTES must be between 1 and 60")
        if self.OTP_DEV_ECHO_ENABLED and self.ENVIRONMENT not in DEVELOPMENT_ENVIRONMENTS:
            raise ValueError(
                "OTP_DEV_ECHO_ENABLED=true requires ENVIRONMENT to be one of "
                + ", ".join(sorted(DEVELOPMENT_ENVIRONMENTS))
                + f" (got {self.ENVIRONMENT or 'nothing'})"
            )
        if self.STEP_UP_PERMISSION_EDIT_BYPASS and self.ENVIRONMENT not in DEVELOPMENT_ENVIRONMENTS:
            raise ValueError(
                "STEP_UP_PERMISSION_EDIT_BYPASS=true requires ENVIRONMENT to be one of "
                + ", ".join(sorted(DEVELOPMENT_ENVIRONMENTS))
                + f" (got {self.ENVIRONMENT or 'nothing'})"
            )
        if self.PUSH_ENABLED:
            has_credentials = bool(
                (self.FCM_CREDENTIALS_FILE or "").strip()
                or (self.FCM_CREDENTIALS_JSON or "").strip()
            )
            if not has_credentials:
                raise ValueError(
                    "PUSH_ENABLED=true requires FCM_CREDENTIALS_FILE or "
                    "FCM_CREDENTIALS_JSON in the backend environment"
                )
        if not 1 <= self.PUSH_TIMEOUT_SECONDS <= 60:
            raise ValueError("PUSH_TIMEOUT_SECONDS must be between 1 and 60")
        if self.RAG_ENABLED and not self.OPENAI_API_KEY:
            raise ValueError(
                "RAG_ENABLED=true requires OPENAI_API_KEY in the backend environment"
            )
        if not 100 <= self.RAG_CHUNK_TOKENS <= 4000:
            raise ValueError("RAG_CHUNK_TOKENS must be between 100 and 4000")
        if not 0 <= self.RAG_CHUNK_OVERLAP < self.RAG_CHUNK_TOKENS:
            raise ValueError("RAG_CHUNK_OVERLAP must be >= 0 and less than RAG_CHUNK_TOKENS")
        if not 1 <= self.RAG_TOP_K <= 50:
            raise ValueError("RAG_TOP_K must be between 1 and 50")
        if not 1 <= self.RAG_MAX_FILE_MB <= 200:
            raise ValueError("RAG_MAX_FILE_MB must be between 1 and 200")
        if not 1 <= self.RAG_MAX_PAGES <= 5000:
            raise ValueError("RAG_MAX_PAGES must be between 1 and 5000")
        if not 10 <= self.REALTIME_TICKET_TTL_SECONDS <= 300:
            raise ValueError("REALTIME_TICKET_TTL_SECONDS must be between 10 and 300")
        if not 5 <= self.REALTIME_AUTH_TTL_SECONDS <= 300:
            raise ValueError("REALTIME_AUTH_TTL_SECONDS must be between 5 and 300")
        if not 5 <= self.REALTIME_HEARTBEAT_SECONDS <= 50:
            raise ValueError("REALTIME_HEARTBEAT_SECONDS must be between 5 and 50")
        if not 10 <= self.REALTIME_MAX_QUEUE <= 10000:
            raise ValueError("REALTIME_MAX_QUEUE must be between 10 and 10000")
        return self
    
settings = Settings()
