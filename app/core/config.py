from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

# Apunta siempre a: C:\Users\veraj\Documents\SistemaBarberia\SistemaBarberia
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/sistema_barberia"
    )
    SECRET_KEY: str = "cambia_esta_clave_por_una_segura"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # SMTP ligero (RN07)
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASS: str = ""

    # Almacenamiento privado de comprobantes (RN06)
    UPLOAD_DIR: Path = BASE_DIR / "uploads" / "comprobantes"
    MAX_UPLOAD_MB: int = 2


settings = Settings()