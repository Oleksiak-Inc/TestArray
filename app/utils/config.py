import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import AnyUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

BASE_DIR = Path(__file__).resolve().parent.parent.parent

ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

if ENVIRONMENT == "development":
    ENV_FILE = BASE_DIR / ".env.development"
else:
    ENV_FILE = BASE_DIR / f".env.{ENVIRONMENT}"

load_dotenv(ENV_FILE)

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=None,
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "TestArray"

    API_V1_STR: str

    ACCESS_TOKEN_EXPIRE_SECONDS: int = 60 * 60 * 12

    SERVER_HOST: str
    SERVER_PORT: int

    POSTGRES_SERVER: str
    POSTGRES_PORT: int
    POSTGRES_DB: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str

    DATABASE_URL: Optional[AnyUrl] = None

    FRONTEND_ORIGINS: str

    SECURE_COOKIES: bool = False

    REQUEST_LOGGER_URL: str = "http://logger:8001"
    REQUEST_LOGGER_TOKEN: str | None = None
    REQUEST_LOGGER_TIMEOUT_SECONDS: float = Field(default=3.0, gt=0)
    REQUEST_LOGGER_RETRIES: int = Field(default=2, ge=0, le=5)

    UPLOAD_DIR: str
    CHUNK_SIZE: int
    MAX_FILE_SIZE: int

    ALLOWED_FILE_EXTENSIONS: set = {
        ".txt",
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".csv",
        ".json",
        ".xml",
    }

    SUPERUSER_LOGIN: str
    SUPERUSER_PASSWORD: str
    FIRST_ADMIN_BOOTSTRAP_TOKEN: str | None = Field(default=None, repr=False)

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.DATABASE_URL is not None:
            return str(self.DATABASE_URL)
        return URL.create(
            drivername="postgresql+psycopg2",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_SERVER,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        ).render_as_string(hide_password=False)

    @field_validator("UPLOAD_DIR")
    @classmethod
    def resolve_upload_dir(cls, value: str) -> str:
        upload_dir = Path(value).expanduser()
        if not upload_dir.is_absolute():
            upload_dir = BASE_DIR / upload_dir
        return str(upload_dir.resolve())

settings = Settings()