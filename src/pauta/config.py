"""Configuração por variáveis de ambiente (prefixo PAUTA_)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PAUTA_", env_file=".env", extra="ignore")

    banco: Path = Path("dados/pauta.db")
    arquivos: Path | None = None  # padrão: pasta "arquivos" ao lado do banco
    modelo_peca: Path | None = None  # .docx com o papel timbrado do escritório
    escritorio: str = "Escritório"
    url_publica: str = "http://localhost:8000"
    fuso: str = "America/Sao_Paulo"
    validade_view_horas: int = 24
    validade_envio_dias: int = 7
    djen_url: str = "https://comunicaapi.pje.jus.br"
    diario_horas: str = "07:00"  # horário de Brasília; aceita mais de um: 07:00,13:00
    diario_tribunais: str = ""  # vazio: os da carteira; ex.: TJRN,TRT21; "nenhum" desliga cadernos
    copias: Path | None = None  # padrão: pasta "copias" ao lado do banco
    copia_hora: str = "02:00"  # horário de Brasília
    apps_ia: str = ""  # outros endereços de aplicativo de IA que podem pedir login (vírgulas)

    @property
    def pasta_arquivos(self) -> Path:
        return self.arquivos or Path(self.banco).parent / "arquivos"

    @property
    def pasta_copias(self) -> Path:
        return self.copias or Path(self.banco).parent / "copias"


@lru_cache
def config() -> Config:
    return Config()
