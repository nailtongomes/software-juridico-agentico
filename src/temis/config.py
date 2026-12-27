"""Configuração por variáveis de ambiente (prefixo TEMIS_)."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TEMIS_", env_file=".env", extra="ignore")

    banco: Path = Path("dados/temis.db")
    modelo_peca: Path | None = None  # .docx com o papel timbrado do escritório
    escritorio: str = "Escritório"
    # sem TEMIS_URL_PUBLICA, usa o endereço que o Render informa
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
    # atrás de mais de um proxy (cloudflared e Caddy), o cabeçalho com o endereço de quem visita
    ip_do_visitante: str = ""  # no Cloudflare: CF-Connecting-IP
    rotinas: bool = False  # diário e cópia no mesmo processo do servidor (um contêiner só)
    demo: bool = False  # escritório inventado, num banco temporário
    aviso_url: str = ""  # para onde vai o aviso de falha: ntfy, Slack, Discord, Google Chat…
    lembretes: str = "08:00,18:00"  # abrir e fechar o dia, pelo mesmo canal; "nenhum" desliga
    alarme: str = "17:00"  # e-mail do prazo fatal de hoje sem comprovante (R-210); ou "nenhum"
    email_servidor: str = ""  # smtp.exemplo.com:587; vazio: ninguém recebe aviso por e-mail
    email_usuario: str = ""
    email_senha: str = ""  # de preferência, uma senha só para isto (senha de aplicativo)
    email_de: str = ""  # vazio: o usuário
    # quem hospeda para outros recebe os pedidos aqui, num banco à parte; vazio: vão para o GitHub
    mestre: Path | None = None
    # vários escritórios neste endereço: a pasta com o banco de cada um (docs/varios-escritorios.md)
    escritorios: Path | None = None
    abertos: int = Field(default=150, ge=1)  # quantos ficam na memória; uns 4 MB cada (R-412)
    # contas que o público cria sozinho neste endereço; 0: só por convite. Precisa dos dois abaixo
    contas: int = Field(default=0, ge=0)
    responsavel: str = ""  # quem hospeda, como nos termos: nome ou razão social
    contato: str = ""  # e-mail ou telefone para onde os escritórios escrevem
    onde: str = ""  # cidade e país do servidor, como nos termos: São Paulo, Brasil
    chamados_repo: str = "nailtongomes/software-juridico-agentico"
    chamados_token: str = ""  # do GitHub, só com permissão de issues; vazio: a pessoa abre o link

    @field_validator("mestre", "escritorios", "copias", "modelo_peca", mode="before")
    @classmethod
    def _vazio(cls, valor: object) -> object:
        return valor or None  # vazio no .env é "não tenho", e não a pasta atual

    @model_validator(mode="after")
    def _quem_hospeda_tem_mestre(self) -> "Config":
        if self.escritorios and not self.mestre:
            self.mestre = self.escritorios / "mestre.db"
        return self

    @property
    def pasta_copias(self) -> Path:
        return self.copias or Path(self.banco).parent / "copias"


@lru_cache
def config() -> Config:
    return Config()
