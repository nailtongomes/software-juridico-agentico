"""Configuração por variáveis de ambiente (prefixo PAUTA_)."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PAUTA_", env_file=".env", extra="ignore")

    banco: Path = Path("dados/pauta.db")
    arquivos: Path | None = None  # de versões antigas: hoje os arquivos ficam no Drive (R-198)
    modelo_peca: Path | None = None  # .docx com o papel timbrado do escritório
    escritorio: str = "Escritório"
    # sem PAUTA_URL_PUBLICA, usa o endereço que o Render informa
    url_publica: str = Field(
        default_factory=lambda: os.environ.get("RENDER_EXTERNAL_URL") or "http://localhost:8000"
    )
    fuso: str = "America/Sao_Paulo"
    validade_view_horas: int = 24
    validade_envio_dias: int = 7
    djen_url: str = "https://comunicaapi.pje.jus.br"
    diario_horas: str = "07:00"  # horário de Brasília; aceita mais de um: 07:00,13:00
    diario_tribunais: str = ""  # vazio: os da carteira; ex.: TJRN,TRT21; "nenhum" desliga cadernos
    copias: Path | None = None  # padrão: pasta "copias" ao lado do banco
    copia_hora: str = "02:00"  # horário de Brasília
    primeiro_socio: str = ""  # onde não há terminal: o convite sai no registro (log) do servidor
    rotinas: bool = False  # diário e cópia no mesmo processo do servidor (um contêiner só)
    demo: bool = False  # escritório inventado, num banco temporário
    aviso_url: str = ""  # para onde vai o aviso de falha: ntfy, Slack, Discord, Google Chat…
    lembretes: str = "08:00,18:00"  # abrir e fechar o dia, pelo mesmo canal; "nenhum" desliga
    alarme: str = "17:00"  # e-mail do prazo fatal de hoje sem comprovante (R-210); ou "nenhum"
    email_servidor: str = ""  # smtp.exemplo.com:587; vazio: ninguém recebe aviso por e-mail
    email_usuario: str = ""
    email_senha: str = ""  # de preferência, uma senha só para isto (senha de aplicativo)
    email_de: str = ""  # vazio: o usuário
    chamados_repo: str = "nailtongomes/software-juridico-agentico"
    chamados_token: str = ""  # do GitHub, só com permissão de issues; vazio: a pessoa abre o link

    @property
    def pasta_arquivos(self) -> Path:
        return self.arquivos or Path(self.banco).parent / "arquivos"

    @property
    def pasta_copias(self) -> Path:
        return self.copias or Path(self.banco).parent / "copias"


@lru_cache
def config() -> Config:
    return Config()
