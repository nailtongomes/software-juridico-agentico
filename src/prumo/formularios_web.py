"""Contratos de entrada do painel e dos links, sem acesso ao banco."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class RespostaDoDia(BaseModel):
    id: str
    resposta: Literal["feito", "amanha", "travou"]
    motivo: str = ""


class RespostaDaPendencia(BaseModel):
    id: str
    resposta: str = Field(max_length=2000)


class PedidoAoPrumo(BaseModel):
    tipo: Literal["erro", "ideia"]
    texto: str = Field(max_length=3000)


class Noticia(BaseModel):
    acao: Literal["aprovar", "devolver", "preparar", "mandei", "escrever"]
    id: str = ""
    cliente: str = ""
    texto: str = ""
    falta: str = ""
    motivo: str = ""


class Mover(BaseModel):
    id: str
    quando: str | None = None
    dono: str | None = None


class Resposta(BaseModel):
    id: str
    situacao: str
    resposta: str | None = None
    link: str = Field("", max_length=2000)


class Conclusao(BaseModel):
    id: str
    feito: bool = True


class Decisao(BaseModel):
    id: str
    confirmar: bool


class Conferencia(BaseModel):
    id: str
    certo: bool
    motivo: str = ""


class Chegada(BaseModel):
    resumo: str = Field(max_length=20_000)
    de: str = ""
    link: str = Field("", max_length=2000)


class Entrega(BaseModel):
    """O que a tela do trabalho manda. IA com internet e sem MCP usa o mesmo endereço."""

    link: str = Field("", max_length=2000)
    texto: str = Field("", max_length=400_000)
    comprovante: bool = False
    rascunho: bool = False
    recado: str = Field("", max_length=2000)
    protocolado_em: str | None = None


class DeOutroSistema(BaseModel):
    sistema: str = Field(max_length=300)


class ParaOutroSistema(DeOutroSistema):
    cliente: str = Field("", max_length=200)


class Fonte(BaseModel):
    ia: str


class AvisosPorEmail(BaseModel):
    email: str = Field("", max_length=200)
    quando: Literal["urgente", "tudo", "nunca"] = "urgente"
    resumo: str = Field("", max_length=10)


class RegraPlantao(BaseModel, extra="forbid"):
    alvo: Literal["processo", "cliente"]
    escolha: str
    versoes: dict[str, int]
    simular: bool = Field(default=True, strict=True)


class Destino(BaseModel):
    versao: int | None = None
    simular: bool = False
    id: str
    destino: str
    campos: dict[str, Any] = {}
    motivo: str = ""


class Vista(BaseModel):
    versao: int | None = None
    id: str
    data: str = ""  # a data que a tela mostrou: se mudou, não entra
    quem: str = ""  # o advogado escolhido ali, só para este prazo


class EmBloco(BaseModel):
    itens: list[Vista]
    destino: str


class Contagem(BaseModel):
    id: str
    campos: dict[str, Any]


class Email(BaseModel):
    email: str = Field(default="", max_length=200)


class Lista(BaseModel):
    texto: str = Field(max_length=200_000)


class Ajuste(BaseModel):
    mapa: dict[str, str] = {}
    ajustes: dict[str, Any] = {}


class Nivel(BaseModel):
    nivel: str = Field("", max_length=10)


class Conexao(BaseModel):
    codigo: str = Field(max_length=40)
    programa: str = Field("", max_length=200)


class Engano(BaseModel):
    id: str


class JanelaLida(BaseModel):
    oab: str = ""
    processo: str = ""
    nome: str = ""
    de: str
    ate: str
    itens: list[dict[str, Any]]
    total: int


class CadernoLido(BaseModel):
    tribunal: str
    dia: str
    itens: list[dict[str, Any]]
    publicado: bool = True


class NaoLeu(BaseModel):
    motivo: str = Field(max_length=2_000)


class Arrumacao(BaseModel):
    """O que a tela de arrumar manda; cada ação usa a sua parte."""

    id: str = ""
    pares: list[list[str]] = []
    lista: str = ""
    termo: str = ""


class Liberacao(BaseModel):
    id: str
    sim: bool


class Pessoa(BaseModel):
    id: str


class QuemEntra(BaseModel):
    nome: str = Field(max_length=120)
    papel: str = Field(max_length=20)


class Funcao(BaseModel):
    id: str
    papel: str = Field(max_length=20)


class Nome(BaseModel):
    nome: str = Field(max_length=80)


class Saida(BaseModel):
    id: str
    para: str = ""
    so_passar: bool = False


class Talvez(BaseModel):
    id: str = ""


class PlanoPessoal(BaseModel):
    etapas: list[str] = Field(min_length=1, max_length=2)
    confirmar: str | None = None


class Protocolo(BaseModel):
    anexos: list[str] = []
    confirmar: bool = False
    desistir: bool = False


class Executor(BaseModel):
    nome: str = ""
    desligar: bool = False


class MudancaDoPainel(BaseModel):
    mudar: dict[str, Any]


class Visto(BaseModel):
    ate: int


class Reorganizar(BaseModel):
    data: str
    ordem: list[str]
