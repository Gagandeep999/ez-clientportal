from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./clientportal.db"
    clerk_issuer: str = ""
    clerk_jwks_url: str = ""
    clerk_audience: str | None = None
    clerk_secret_key: str | None = None
    frontend_origin: str = "http://localhost:3000"
    max_upload_bytes: int = 10 * 1024 * 1024
    import_draft_ttl_hours: int = 24

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
