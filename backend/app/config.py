import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Hortifruti API"
    database_url: str
    cors_origins: str = "http://localhost:5173"
    jwt_secret: str = ""
    jwt_secret_file: str = ".jwt_secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    # Senhas usadas somente na criação dos primeiros usuários.
    admin_senha_inicial: str = ""
    operador_senha_inicial: str = ""
    fuso_horario: str = "America/Sao_Paulo"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        if not self.cors_origins or self.cors_origins.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


def _segredo_local(caminho: Path) -> str:
    """Gera (uma única vez) um segredo aleatório exclusivo desta instalação."""
    try:
        descritor = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(descritor, "w") as arquivo:
            arquivo.write(secrets.token_hex(32))
    return caminho.read_text().strip()


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.jwt_secret:
        settings.jwt_secret = _segredo_local(Path(settings.jwt_secret_file))
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET precisa ter pelo menos 32 caracteres.")
    return settings
