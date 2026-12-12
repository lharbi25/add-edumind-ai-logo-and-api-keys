"""Application settings loaded from environment variables."""
import logging

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Never allow the shipped default signing key in a production deployment.
INSECURE_DEFAULT_SECRET = "change-me-in-production"


class Settings(BaseSettings):
    """EduMind AI backend configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "postgresql+psycopg://edumind:edumind@localhost:5432/edumind"

    @field_validator("database_url")
    @classmethod
    def _use_psycopg3_driver(cls, value: str) -> str:
        # Neon/Vercel provide postgres:// or postgresql:// URLs; SQLAlchemy would
        # pick psycopg2 for those, but only psycopg 3 is installed.
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        return value

    # Security
    secret_key: str = "change-me-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 480  # 8 hours per spec
    # Comma-separated allowed CORS origins (frontend dev server, preview
    # deployments, etc.). Parsed by cors_origin_list below.
    cors_origins: str = "http://localhost:4200"

    # AI providers
    llm_mode: str = "offline"  # "local", "zai", "ollama", or "offline"
    zai_api_key: str = ""
    zai_base_url: str = "https://api.z.ai/api/paas/v4"
    zai_model: str = "GLM-5.3"

    # Ollama running on the local machine (native /api/chat, no API key).
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:4b"
    ollama_timeout_seconds: float = 120.0
    ollama_temperature: float = 0.3
    ollama_context_window: int = 4096

    # Ollama Cloud (hosted, OpenAI-compatible endpoint).
    ollama_cloud_api_key: str = ""
    ollama_cloud_base_url: str = "https://ollama.com/v1"
    # Model identifier verified against GET {OLLAMA_CLOUD_BASE_URL}/models.
    ollama_cloud_model: str = "glm-5.3-flash"

    # Cost ceilings (AC-I4: latency and cost of every model call are measured)
    zai_price_per_mtok_usd: float = 0.50
    ollama_price_per_mtok_usd: float = 0.0
    llm_max_latency_ms: int = 15000
    llm_max_tokens: int = 4096

    # Demo / debug
    environment: str = "development"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse CORS_ORIGINS into a deduplicated list of trimmed origins."""
        seen: dict[str, None] = {}
        for origin in self.cors_origins.split(","):
            origin = origin.strip()
            if origin:
                seen.setdefault(origin, None)
        return list(seen)


settings = Settings()


def validate_secret_key() -> None:
    """Refuse the shipped default JWT signing key in production.

    Called once at application startup. A default key would let anyone
    forge admin tokens, so production deployments must fail fast.
    """
    if settings.secret_key != INSECURE_DEFAULT_SECRET:
        return
    if settings.environment == "production":
        raise RuntimeError(
            "SECRET_KEY still has its default value. Generate a strong key "
            "(e.g. `python -c \"import secrets; print(secrets.token_urlsafe(48))\"`) "
            "and set it before starting in production."
        )
    logging.getLogger("edumind.security").warning(
        "SECRET_KEY uses the default development value; generate a strong "
        "key before any real deployment."
    )
