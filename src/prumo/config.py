"""Configuração por variáveis de ambiente (prefixo PRUMO_)."""

import ipaddress
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from prumo.erros import Invalido

_CADERNOS = ("computador", "carteira", "nenhum")


def _de_casa(host: str | None) -> bool:
    try:
        return not ipaddress.ip_address(host or "").is_global
    except ValueError:  # nome sem ponto é de outro contêiner da mesma rede
        return "." not in (host or ".")


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PRUMO_", env_file=".env", extra="ignore")

    banco: Path = Path("dados/prumo.db")
    modelo_peca: Path | None = None  # .docx com o papel timbrado do escritório
    escritorio: str = "Escritório"
    # sem PRUMO_URL_PUBLICA, usa o endereço que o Render informa
    url_publica: str = Field(
        default_factory=lambda: os.environ.get("RENDER_EXTERNAL_URL") or "http://localhost:8000"
    )
    fuso: str = "America/Sao_Paulo"
    validade_view_horas: int = 24
    validade_envio_dias: int = 7
    djen_url: str = "https://comunicaapi.pje.jus.br"
    # quem consulta o DJEN por este servidor, separados por vírgula (docs/maquinas.md, R-474)
    maquinas: str = ""
    maquinas_chave: str = ""
    diario_horas: str = "07:00"  # horário de Brasília; aceita mais de um: 07:00,13:00
    # cadernos inteiros: "computador" (o servidor não lê), "carteira" ou TJRN,TRT21 (o servidor
    # também lê), "nenhum" (ninguém lê). Pesa: veja docs/instalacao.md
    diario_tribunais: str = "computador"
    diario_historico: bool = False  # os últimos 5 anos lidos por este servidor, se o CNJ o atender
    copias: Path | None = None  # padrão: pasta "copias" ao lado do banco
    copia_hora: str = "02:00"  # horário de Brasília
    primeiro_socio: str = ""  # onde não há terminal: o convite sai no registro (log) do servidor
    # atrás de mais de um proxy (cloudflared e Caddy), o cabeçalho com o endereço de quem visita
    ip_do_visitante: str = ""  # no Cloudflare: CF-Connecting-IP
    rotinas: bool = False  # diário e cópia no mesmo processo do servidor (um contêiner só)
    reiniciar: bool = False  # travou: o processo morre, e quem o subiu sobe de novo (R-416)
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

    @field_validator("maquinas")
    @classmethod
    def _enderecos_certos(cls, valor: str) -> str:
        """A chave vai no cabeçalho: fora da rede de casa, só com HTTPS."""
        lista = [x.strip().rstrip("/") for x in valor.split(",") if x.strip()]
        for url in lista:
            x = urlsplit(url)
            serve = x.scheme == "https" or (x.scheme == "http" and _de_casa(x.hostname))
            if not serve or not x.hostname or x.query:
                raise ValueError("Cada máquina precisa de um endereço https://, separados por ,")
        return ",".join(lista)

    @model_validator(mode="after")
    def _maquina_tem_chave(self) -> "Config":
        if self.maquinas and len(self.maquinas_chave.strip()) < 20:
            raise ValueError("Falta PRUMO_MAQUINAS_CHAVE. Crie com: prumo maquina --nova-chave")
        return self

    @field_validator("diario_tribunais")
    @classmethod
    def _quem_le_os_cadernos(cls, valor: str) -> str:
        dito = valor.strip()
        return dito.lower() if dito.lower() in _CADERNOS else dito or "computador"

    @field_validator("fuso")
    @classmethod
    def _fuso_existe(cls, valor: str) -> str:
        try:
            ZoneInfo(valor)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            raise ValueError("Use um como America/Sao_Paulo ou America/Manaus.") from None
        return valor

    @property
    def pasta_copias(self) -> Path:
        return self.copias or Path(self.banco).parent / "copias"

    @property
    def pasta_do_mestre(self) -> Path:
        return self.copias or (
            self.escritorios / "copias" if self.escritorios else self.pasta_copias
        )


@lru_cache
def config() -> Config:
    try:
        return Config()
    except ValidationError as erro:
        raise em_portugues(erro) from None


_ESPERADO = {
    "int": "Use um número inteiro, sem ponto nem palavra.",
    "bool": "Use 1 para ligar ou 0 para desligar.",
    "greater": "Use um número maior.",
}


def em_portugues(erro: ValidationError) -> Invalido:
    """Todos de uma vez: consertar um, reiniciar e achar o seguinte cansa. Senha não se repete."""
    linhas = []
    for e in erro.errors():
        campo = str(e["loc"][0]) if e["loc"] else ""
        segredo = any(x in campo for x in ("senha", "token", "url", "maquinas", "chave"))
        veio = "" if segredo or not campo else f" (veio “{str(e['input'])[:60]}”)"
        ajuda = next((v for k, v in _ESPERADO.items() if e["type"].startswith(k)), "")
        if e["type"] == "value_error":
            ajuda = str(e["ctx"]["error"])
        nome = f"PRUMO_{campo.upper()} não serve{veio}." if campo else ""
        linhas.append(f"{nome} {ajuda}".strip())
    return Invalido("\n".join(linhas), "Corrija no .env e suba de novo.")
