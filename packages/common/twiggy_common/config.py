from datetime import datetime
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["openai", "gemini", "groq"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    app_env: Literal["local", "test", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    mongodb_uri: str = "mongodb://localhost:27017/?replicaSet=rs0&directConnection=true"
    mongodb_database: str = "twiggy"
    timezone: str = "Asia/Kolkata"
    # Money is integer paise to avoid float rounding.
    delivery_fee_paise: int = Field(1100, ge=0)
    tax_rate_bps: int = Field(500, ge=0)
    high_value_threshold_paise: int = Field(200_000, gt=0)
    # ETA model: straight-line km x road_factor at a fixed speed, plus handling time.
    road_factor: float = Field(1.3, ge=1)
    delivery_speed_kmph: float = Field(20, gt=0)
    handling_minutes: int = Field(5, ge=0)
    # ISO time used instead of the real clock, for tests and evals only.
    clock_override: datetime | None = None

    jwt_secret: SecretStr = SecretStr("")
    jwt_access_token_expire_minutes: int = Field(15, gt=0)
    # Eval clients only get one token, so theirs lasts longer.
    eval_token_expire_minutes: int = Field(1440, gt=0)
    jwt_refresh_token_expire_days: int = Field(14, gt=0)
    eval_token_enabled: bool = True
    eval_rate_limit_per_minute: int = Field(60, gt=0)
    auth_rate_limit_per_minute: int = Field(10, gt=0)

    confirmation_ttl_seconds: int = Field(300, gt=0)
    # Seconds spent in PLACED, ACCEPTED, PREPARING and OUT_FOR_DELIVERY.
    order_step_seconds: tuple[int, int, int, int] = (10, 10, 10, 15)

    commerce_api_url: str = "http://localhost:8000"
    # Host headers the MCP endpoint accepts (DNS-rebinding protection).
    mcp_allowed_hosts: list[str] = ["localhost:*", "127.0.0.1:*", "mcp-server:*"]

    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = ""
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = ""
    primary_provider: Provider = "openai"
    secondary_provider: Provider = "gemini"
    tertiary_provider: Provider = "groq"
    llm_timeout_seconds: float = Field(30, gt=0)
    llm_max_retries: int = Field(1, ge=0, le=5)

    mcp_server_url: str = "http://localhost:8001/mcp"
    agent_max_steps: int = Field(16, ge=2, le=20)

    mcp_rate_limit_per_minute: int = Field(120, gt=0)
    chat_rate_limit_per_minute: int = Field(20, gt=0)
    sentry_dsn: SecretStr = SecretStr("")

    google_client_id: str = ""  # public; no client secret is used

    embedding_model: str = "text-embedding-3-small"
    vector_backend: Literal["memory", "atlas"] = "memory"

    # Overrides for ranking weights, e.g. {"weather": 0}
    recommendation_weights: dict[str, float] = {}

    @model_validator(mode="after")
    def no_fake_clock_in_production(self):
        if self.app_env == "production" and self.clock_override:
            raise ValueError("CLOCK_OVERRIDE is not allowed in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
