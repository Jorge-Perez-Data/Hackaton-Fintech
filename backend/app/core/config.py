from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_secret_key: str = "dev-secret-change-me"
    jwt_secret_key: str = "dev-jwt-secret-change-me"
    qr_hmac_secret: str = "dev-qr-hmac-secret-change-me"

    database_url: str = "sqlite:///./altiro_dev.db"

    public_frontend_url: str = "http://localhost:8001"
    public_backend_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:8001,http://127.0.0.1:8001"

    # Payku Sandbox (never production in hackathon)
    payku_base_url: str = "https://des.payku.cl/api"
    payku_public_token: str = ""
    payku_private_token: str = ""
    payku_allow_sandbox_simulator: bool = True
    payku_mode: str = "standard"  # standard | marketplace
    payku_default_payment: int = 99

    # AI Vision (receipt parser)
    ai_vision_provider: str = "mock"  # mock | anthropic | gemini
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-5"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Guardrails
    max_single_charge_clp: int = 5_000_000

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
