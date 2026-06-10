from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # Define settings with types and defaults
    database_url: str = "sqlite:///./shop.db"
    app_title: str = "Shop Management Core API"
    debug: bool = False
    api_key: SecretStr

    # Configuration to handle .env file loading
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

settings = Settings()