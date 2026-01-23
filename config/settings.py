from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Database Configuration
    DB_DRIVER: str = "psycopg2"
    DB_CONNECTION: str
    DATABASE_USER: str
    DATABASE_PASSWORD: str
    DATABASE_HOST: str
    DATABASE_PORT: int
    DATABASE_NAME: str

    # JWT Configuration
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Redis Configuration
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: str | None = None

    # Encryption Configuration (AES-256-GCM)
    CHAT_ENCRYPTION_KEY: str  # Base64 encoded 32-byte key

    # App Configuration
    DEBUG: bool = False
    APP_NAME: str = "FastAPI Chat Application"

    model_config = SettingsConfigDict(env_file=".env")


# Instantiate the Settings class
settings = Settings()
