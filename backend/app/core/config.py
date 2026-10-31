from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables or the .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "development" or "production". Production turns on stricter checks.
    environment: str = "development"
    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    # Must be True in production so the refresh cookie is only sent over HTTPS.
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:5173"
    # Run entity extraction in the background after evidence is added or edited.
    auto_process: bool = True
    # Limit login, register and password-change attempts per IP.
    rate_limit_enabled: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @model_validator(mode="after")
    def check_security(self):
        if len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        if "*" in self.cors_origin_list:
            raise ValueError("CORS_ORIGINS must not contain *")
        if self.is_production and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true when ENVIRONMENT=production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()