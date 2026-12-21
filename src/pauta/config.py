"""Configuração por variáveis de ambiente (prefixo PAUTA_)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PAUTA_", env_file=".env", extra="ignore")

    banco: Path = Path("dados/pauta.db")
    escritorio: str = "Escritório"
    url_publica: str = "http://localhost:8000"


@lru_cache
def config() -> Config:
    return Config()
