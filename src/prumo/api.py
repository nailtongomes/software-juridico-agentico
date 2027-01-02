"""API HTTP (/v1) para integrações e telas. Mesmas regras do MCP: chama o caderno."""

from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from prumo import (
    assentos,
    balanco,
    caderno,
    central_prazos,
    chegou,
    conexao,
    coordenacao,
    db,
    diario,
    limites,
    markdown,
    novidades,
    pessoas,
    plano_prazo,
    progresso,
    regras_plantao,
    revisao,
    trabalho,
    wiki,
)
from prumo.acesso import Ator
from prumo.formularios_web import RegraPlantao


def _banco(request: Request) -> Path:
    return request.app.state.banco


def ator_api(request: Request, authorization: Annotated[str | None, Header()] = None) -> Ator:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    ator = pessoas.autenticar(_banco(request), token, "api")
    request.app.state.freio.exigir(ator.pessoa_id, limites.plano(_banco(request)))
    return ator


Banco = Annotated[Path, Depends(_banco)]
Quem = Annotated[Ator, Depends(ator_api)]


class NovaNota(BaseModel):
    tipo: str
    campos: dict[str, Any] = Field(default_factory=dict)
    titulo: str | None = None
    corpo_md: str = ""
    visibilidade: str = "escritorio"


class Alteracao(BaseModel):
    versao: int
    campos: dict[str, Any] | None = None
    titulo: str | None = None
    corpo_md: str | None = None
    acrescentar_ao_corpo: str | None = None


class NovoVinculo(BaseModel):
    origem: str
    destino: str
    rotulo: str = "relacionado"


rotas = APIRouter(prefix="/v1")


class DecisaoTriagem(BaseModel, extra="forbid"):
    versao: int = Field(ge=1, strict=True)
    destino: Literal["prazo", "interno", "compromisso", "ciencia", "descartar"]
    campos: dict[str, Any] = Field(default_factory=dict)
    motivo: str = ""
    simular: bool = Field(default=True, strict=True)


@rotas.post("/triagem/{publicacao}/regra")
def regra_plantao(
    publicacao: str, pedido: RegraPlantao, banco: Banco, quem: Quem
) -> dict[str, Any]:
    """Simula por padrão. Para revogar, escolha vazia."""
    return regras_plantao.mudar(banco, quem, publicacao, **pedido.model_dump())


@rotas.get("/triagem")
def fila_de_publicacoes(
    banco: Banco, quem: Quem, inicio: Annotated[int, Query(ge=0)] = 0
) -> dict[str, Any]:
    """Publicações pendentes e visíveis. Após decidir, releia desde o início."""
    return chegou.fila_compacta(banco, quem, inicio)


@rotas.post("/triagem/{publicacao}")
def decidir_publicacao(
    publicacao: str, pedido: DecisaoTriagem, banco: Banco, quem: Quem
) -> dict[str, Any]:
    """Simula por padrão. Agente autônomo só sugere. Decisão desatualizada retorna 409."""
    resultado = chegou.triar(banco, quem, publicacao, fila="publicacoes", **pedido.model_dump())
    return {
        "simulacao": pedido.simular,
        "versao_lida": pedido.versao,
        "somente_proposta": quem.sozinha,
        "publicacao": publicacao,
        "resultado": resultado,
    }


@rotas.get("/diario/cobertura")
def cobertura_diario(request: Request, banco: Banco, quem: Quem) -> dict[str, Any]:
    """Cobertura local. Advogados designados consultam apenas as OABs."""
    with db.leitura(banco) as con:
        return diario.consultar_cobertura(con, quem, request.app.state.diario_tribunais)


@rotas.get("/fechamento")
def fechamento(banco: Banco, quem: Quem) -> dict[str, Any]:
    """Totais e até dez exemplos visíveis por grupo, incluindo pendências anteriores."""
    return balanco.consultar(banco, quem)


class Cumprimento(BaseModel, extra="forbid"):
    versao: int = Field(ge=1, strict=True)
    mensagem: str = Field(min_length=1, max_length=2000)


@rotas.post("/prazos/{prazo}/cumprir")
def cumprir(banco: Banco, quem: Quem, prazo: str, pedido: Cumprimento) -> dict[str, Any]:
    """Registra a declaração de cumprimento de um prazo judicial."""
    return trabalho.entregar(
        banco, quem, prazo, comprovante=True, texto=pedido.mensagem, versao=pedido.versao
    )


@rotas.get("/fila")
def fila(banco: Banco, quem: Quem) -> dict[str, Any]:
    """Primeiros dez trabalhos da própria fila, sem iniciar nenhum."""
    return assentos.pegar(banco, quem)


@rotas.get("/fila/coordenacao")
def fila_coordenador(
    banco: Banco,
    quem: Quem,
    em_andamento: bool = False,
    inicio: Annotated[int, Query(ge=0, le=1000000)] = 0,
) -> dict[str, Any]:
    """Etapas próprias liberadas, ou já iniciadas, sem carregar o dossiê do caso."""
    return coordenacao.listar(banco, quem, em_andamento, inicio)


@rotas.post("/fila/coordenacao")
def iniciar_lote(banco: Banco, quem: Quem, lote: coordenacao.Lote) -> dict[str, Any]:
    """Inicia de uma a cinco etapas novas na mesma transação. Subagentes rodam fora."""
    return coordenacao.iniciar(banco, quem, lote)


@rotas.get("/eu")
def eu(banco: Banco, quem: Quem) -> dict[str, Any]:
    return conexao.onde_estamos(banco, quem)


@rotas.get(
    "/avisos",
    summary="O que pede atenção agora ou, com o `cursor` da última vez em `desde`, só o que mudou",
)
def avisos(banco: Banco, quem: Quem, desde: str = "") -> dict[str, Any]:
    return novidades.consultar(banco, quem, desde)


@rotas.get("/equipe")
def equipe(banco: Banco, quem: Quem) -> list[dict[str, Any]]:
    return caderno.equipe(banco, quem)


@rotas.get("/tipos", response_class=PlainTextResponse)
def tipos(banco: Banco, quem: Quem, tipo: str | None = None) -> str:
    return markdown.pagina(wiki.ler(banco, quem, tipo))


@rotas.get("/notas")
def buscar(
    banco: Banco,
    quem: Quem,
    texto: str | None = None,
    tipo: str | None = None,
    caso: str | None = None,
    limite: int = 20,
    pagina: int = 1,
) -> dict[str, Any]:
    return caderno.buscar(
        banco, quem, texto=texto, tipo=tipo, caso=caso, limite=limite, pagina=pagina
    )


@rotas.get("/notas/{nota_id}")
def ler(banco: Banco, quem: Quem, nota_id: str, formato: str = "json") -> Any:
    dados = caderno.ler(banco, quem, nota_id)
    if formato == "md":
        return PlainTextResponse(markdown.nota(dados))
    dados.pop("_nomes", None)
    return dados


@rotas.post("/notas", status_code=201)
def registrar(banco: Banco, quem: Quem, nova: NovaNota) -> dict[str, Any]:
    return conexao.registrar(banco, quem, **nova.model_dump())


@rotas.patch("/notas/{nota_id}")
def atualizar(banco: Banco, quem: Quem, nota_id: str, alt: Alteracao) -> dict[str, Any]:
    return conexao.atualizar(banco, quem, nota_id, **alt.model_dump())


@rotas.post("/vinculos", status_code=201)
def vincular(banco: Banco, quem: Quem, v: NovoVinculo) -> dict[str, Any]:
    return caderno.vincular(banco, quem, v.origem, v.destino, v.rotulo)


class Transferencia(BaseModel, extra="forbid"):
    de: str = Field(min_length=1)
    para: str = Field(min_length=1)
    confirmar: str | None = None


@rotas.post("/fila/transferir")
def transferir_fila(banco: Banco, quem: Quem, pedido: Transferencia) -> dict[str, Any]:
    """Confira os trabalhos antes de confirmar. Use para=mim para retomar a fila."""
    return central_prazos.passar_fila(banco, quem, pedido.de, pedido.para, pedido.confirmar)


class Distribuicao(BaseModel):
    plano: list[plano_prazo.Entrega] = Field(min_length=1, max_length=10)
    confirmar: str | None = None


@rotas.post("/prazos/{prazo}/distribuir")
def distribuir(banco: Banco, quem: Quem, prazo: str, pedido: Distribuicao) -> dict[str, Any]:
    """Ensaia o plano. Repita com o código da prévia após aprovação."""
    return plano_prazo.distribuir(banco, quem, prazo, pedido.plano, pedido.confirmar)


class Antecedencia(BaseModel):
    dias_revisao: int = Field(strict=True, ge=1, le=30)


@rotas.get("/eu/revisao")
def minha_revisao(banco: Banco, quem: Quem) -> dict[str, int]:
    with db.leitura(banco) as con:
        return {"dias_revisao": revisao.dias(con, quem)}


@rotas.put("/eu/revisao")
def ajustar_revisao(banco: Banco, quem: Quem, pedido: Antecedencia) -> dict[str, Any]:
    return revisao.guardar(banco, quem, pedido.dias_revisao)


@rotas.post("/trabalhos/{item}/assumir")
def assumir(banco: Banco, quem: Quem, item: str) -> dict[str, Any]:
    """Inicia prazo ou etapa e devolve contexto e versão para a entrega."""
    return trabalho.assumir(banco, quem, item)


@rotas.post("/trabalhos/{item}/progresso")
def salvar_progresso(
    banco: Banco, quem: Quem, item: str, parcial: progresso.Parcial
) -> dict[str, Any]:
    """Registra o ponto de retomada e devolve a nova versão sem enviar para revisão."""
    return progresso.salvar(banco, quem, item, parcial)


class Minuta(BaseModel, extra="forbid"):
    versao: int = Field(strict=True, ge=1)
    texto: str = Field(default="", max_length=trabalho.MAX_TEXTO)
    link: str = Field(default="", max_length=4096)
    nome: str = Field(default="", max_length=200)
    recado: str = Field(default="", max_length=2000)
    revisor: str | None = None


@rotas.post("/trabalhos/{item}/minutas")
def enviar_minuta(
    request: Request,
    banco: Banco,
    quem: Quem,
    item: str,
    minuta: Minuta,
    tentativa: Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9._:-]{1,128}$")],
) -> dict[str, Any]:
    """Envia texto ou link para revisão. Repita a mesma chave e conteúdo após falha de rede."""
    return trabalho.entregar_minuta(
        banco,
        quem,
        item,
        tentativa=tentativa,
        modelo_peca=request.app.state.modelo_peca,
        **minuta.model_dump(),
    )


@rotas.post("/prazos")
def criar_prazo(
    banco: Banco,
    quem: Quem,
    cadastro: central_prazos.Cadastro | central_prazos.Rascunho,
    tentativa: Annotated[central_prazos.Chave, Header(alias="Idempotency-Key")],
) -> dict[str, Any]:
    """Cria prazo com etapas ou trabalho de cadastro parcial. Repita a chave para obter os ids."""
    return central_prazos.criar(banco, quem, cadastro, tentativa)
