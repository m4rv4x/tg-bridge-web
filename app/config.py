"""Configuration chargée depuis les variables d'environnement."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    telegram_api_id: int
    telegram_api_hash: str
    session_name: str = "bridge_session"
    admin_password: str | None = None
    db_path: str = "data/db.sqlite"
    session_path: str = "data/sessions"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
