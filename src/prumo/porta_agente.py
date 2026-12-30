"""As portas dos agentes de IA: a tela em que o sócio os cria e o endereço em que trabalham.

Regra nenhuma mora aqui: tudo é de `agentes`. O endereço responde em texto a quem é programa e em
página a quem abre no navegador, para a pessoa colar o que a IA dela não conseguiu enviar.
"""

import json
import re
from functools import partial
from pathlib import Path
from typing import Any, Literal

import anyio
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile

from prumo import (
    agentes,
    assentos,
    colunas,
    convites,
    db,
    entrada,
    leitura_sql,
    pessoas,
    planilha,
    subtipos,
    views,
)
from prumo.acesso import Ator
from prumo.config import Config
from prumo.erros import ErroPrumo, Invalido, SemPermissao
from prumo.web import DE_ACESSO, SEM_CACHE, _corpo, erro_html, telas, zip_da_copia


class PortaAberta:
    """O coletor roda na página do tribunal, em outro endereço: sem estes cabeçalhos o navegador
    não o deixa entregar (R-337). A chave está no endereço, e não há cookie que alguém use de
    carona."""

    CAMINHO = re.compile(r"/agente/[^/]+/dados")
    CABECALHOS = (
        (b"access-control-allow-origin", b"*"),
        (b"access-control-allow-methods", b"POST"),
        (b"access-control-allow-headers", b"content-type"),
        (b"access-control-max-age", b"3600"),
    )

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or not self.CAMINHO.fullmatch(scope["path"]):
            await self.app(scope, receive, send)
            return

        async def responder(m: Any) -> None:
            if m["type"] == "http.response.start":
                m = {**m, "headers": [*m.get("headers", []), *self.CABECALHOS]}
            await send(m)

        if scope["method"] == "OPTIONS":
            await Response(status_code=204)(scope, receive, responder)
        else:
            await self.app(scope, receive, responder)


class Escolhas(BaseModel):
    pode: list[str]
    nomes: bool = False
    por_dia: int = agentes.POR_DIA


class Novo(Escolhas):
    nome: str = Field("", max_length=60)
    responsavel: str = ""
    dias: int = agentes.DIAS


class DaTarefa(BaseModel):
    texto: str = Field(max_length=400_000)
    recado: str = Field("", max_length=1_500)


class Pergunta(BaseModel):
    texto: str


class Visita(BaseModel):
    situacao: str
    recado: str = ""
    processos: list[str] = []


class Lote(BaseModel):
    linhas: list[dict[str, Any]]


class Ajuste(BaseModel):
    texto: str = Field("", max_length=2_000)
    motivo: str = Field("", max_length=2_000)
    processo: str = Field("", max_length=60)


class NoCaderninho(BaseModel):
    id: str = Field(max_length=40)
    resposta: str = Field(max_length=2_000)


class Ocupar(BaseModel):
    qual: str = Field("", max_length=30)


class Consulta(BaseModel):
    sql: str
    formato: Literal["json", "csv"] = "json"
    separador: Literal[";", ","] = ";"


class Correcao(BaseModel):
    mapa: dict[str, str] | None = None
    ajustes: dict[str, Any] | None = None


def renderizar_agentes(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    estatico: str = "/estatico",
    demo: bool = False,
    voltar: str = "",
) -> str:
    itens = [a for a in agentes.listar(banco, ator) if not (a["ligada"] and a["assento"])]
    with db.leitura(banco) as con:
        gente = [p for p in pessoas.listar(con) if p["papel"] not in ("agente", "estagiario")]
    return telas.get_template("agentes.html").render(
        agentes=itens,
        assentos=assentos.listar(banco, ator),
        gente=gente,
        eu=ator.pessoa_id,
        pode=agentes.PODE,
        padrao={"por_dia": agentes.POR_DIA, "dias": agentes.DIAS, "teto": agentes.MAX_POR_DIA},
        escritorio=escritorio,
        base_acoes=base,
        estatico=estatico,
        demo=demo,
        voltar=voltar,
    )


async def _json(request: Request) -> dict[str, Any]:
    bruto = await _corpo(request, "É dado demais de uma vez.")
    try:
        d = json.loads(bruto)
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise Invalido("Não entendi o que chegou.", "Mande um objeto JSON, em UTF-8.")
    return d


def rotas_do_agente(cfg: Config) -> APIRouter:
    r = APIRouter(include_in_schema=False)

    def banco(request: Request) -> Path:
        return request.app.state.banco

    def entrar(request: Request, token: str, precisa: str = "") -> agentes.Acesso:
        return agentes.abrir(banco(request), token, cfg.url_publica, precisa)

    def texto(conteudo: str) -> PlainTextResponse:
        return PlainTextResponse(conteudo, headers=SEM_CACHE)

    # ---- a IA (ou a pessoa, no navegador)

    @r.get("/agente/{token}")
    def ver_guia(request: Request, token: str) -> Response:
        navegador = "text/html" in request.headers.get("accept", "")
        try:
            x = entrar(request, token)
            guia = (assentos if x.assento else agentes).guia(banco(request), x)
        except ErroPrumo as erro:
            if navegador:
                return erro_html(erro)
            raise
        if not navegador:
            return texto(guia)
        html = telas.get_template("agente.html").render(
            nome=x.ator.nome,
            guia=guia,
            tarefas=agentes.para_a_pessoa(banco(request), x),
            assuntos=(colunas.ASSUNTOS if "dados" in x.pode and not x.assento else {})
            | (entrada.NOMES if (x.sistema or x.assento) and "tribunal" in x.pode else {}),
            assento=x.assento,
            leva="levar" in x.pode,
            aceitos=",".join(planilha.EXTENSOES),
            sistema=x.sistema,
            escritorio=cfg.escritorio,
            base_acoes=f"/agente/{token}",
            estatico="/estatico",
            demo=False,
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/agente/{token}")
    def nada_se_envia_aqui(request: Request, token: str) -> None:
        x = entrar(request, token)
        raise Invalido(
            "Este endereço é só de leitura.",
            f"Dados vão em {x.base}/dados, consulta em {x.base}/sql e entrega em "
            f"{x.base}/tarefas/ID. GET neste endereço explica cada um.",
        )

    @r.get("/agente/{token}/tarefas/{tarefa_id}")
    def ver_tarefa(request: Request, token: str, tarefa_id: str) -> Response:
        x = entrar(request, token, "tarefas")
        return texto(agentes.tarefa(banco(request), x, tarefa_id))

    @r.post("/agente/{token}/tarefas/{tarefa_id}")
    def entregar(request: Request, token: str, tarefa_id: str, corpo: DaTarefa) -> dict[str, Any]:
        x = entrar(request, token, "tarefas")
        return agentes.entregar(
            banco(request), x, tarefa_id, corpo.texto, corpo.recado, cfg.modelo_peca
        )

    @r.post("/agente/{token}/tarefas/{tarefa_id}/pergunta")
    def perguntar(request: Request, token: str, tarefa_id: str, corpo: Pergunta) -> dict[str, Any]:
        x = entrar(request, token, "tarefas")
        return agentes.perguntar(banco(request), x, tarefa_id, corpo.texto)

    @r.get("/agente/{token}/acompanhar")
    def ver_o_que_acompanhar(request: Request, token: str) -> JSONResponse:
        x = entrar(request, token, "tribunal")
        return JSONResponse(agentes.a_acompanhar(banco(request), x), headers=SEM_CACHE)

    @r.post("/agente/{token}/sql")
    def consultar(request: Request, token: str, corpo: Consulta) -> Response:
        x = entrar(request, token, "levar")
        d = agentes.consultar(banco(request), x, corpo.sql)
        if corpo.formato == "json":
            return JSONResponse(d, headers=SEM_CACHE)
        nome = {**SEM_CACHE, "Content-Disposition": 'attachment; filename="prumo.csv"'}
        return Response(
            leitura_sql.em_csv(d, corpo.separador),
            media_type="text/csv; charset=utf-8",
            headers=nome,
        )

    @r.get("/agente/{token}/copia")
    def baixar_copia(request: Request, token: str) -> Response:
        x = entrar(request, token, "copia")
        if cfg.demo:
            raise SemPermissao("Isto não funciona na demonstração aberta.", regra="R-150")
        return zip_da_copia(agentes.baixar_copia(banco(request), x, cfg.escritorio))

    @r.post("/agente/{token}/visita")
    def terminar_visita(request: Request, token: str, corpo: Visita) -> dict[str, Any]:
        x = entrar(request, token)
        if x.assento:
            return assentos.visitou(
                banco(request), x, corpo.situacao, corpo.recado, corpo.processos
            )
        return agentes.visitou(banco(request), x, corpo.situacao, corpo.recado)

    @r.post("/agente/{token}/cadastro")
    def sugerir_cadastro(request: Request, token: str, corpo: Lote) -> dict[str, Any]:
        entrada.recusar_segredo(corpo.linhas)
        return assentos.sugerir(banco(request), entrar(request, token), corpo.linhas)

    @r.post("/agente/{token}/ajuste")
    def propor_ajuste(request: Request, token: str, corpo: Ajuste) -> dict[str, Any]:
        x = entrar(request, token)
        return assentos.propor(banco(request), x, corpo.texto, corpo.motivo, corpo.processo)

    @r.get("/agente/{token}/dados")
    def ver_envios(request: Request, token: str) -> dict[str, Any]:
        return agentes.enviados(banco(request), entrar(request, token, "dados"))

    @r.post("/agente/{token}/dados")
    async def enviar_dados(request: Request, token: str) -> dict[str, Any]:
        x = await anyio.to_thread.run_sync(entrar, request, token)
        arquivo = None
        if request.headers.get("content-type", "").startswith("multipart/form-data"):
            form = await request.form(max_files=1, max_part_size=planilha.MAX_ARQUIVO)
            f = form.get("arquivo")
            if not isinstance(f, UploadFile) or not f.filename:
                raise Invalido("Faltou o `arquivo`.", "Mande com -F arquivo=@planilha.csv.")
            arquivo = planilha.Planilha(f.filename, f.file)
            d: dict[str, Any] = {k: v for k, v in form.items() if isinstance(v, str)}
        else:
            d = await _json(request)
        d["assunto"] = subtipos.assunto(str(d.get("assunto") or ""))
        agentes.exigir_assunto(x, d["assunto"])
        entrada.recusar_segredo({k: v for k, v in d.items() if k != "linhas"})
        linhas = d.get("linhas")
        if not arquivo and not (
            isinstance(linhas, list) and all(isinstance(y, dict) for y in linhas)
        ):
            raise Invalido("Falta `linhas`: uma lista com um objeto por item.")
        return await anyio.to_thread.run_sync(
            partial(
                agentes.enviar,
                banco(request),
                x,
                str(d.get("sistema") or ""),
                str(d.get("assunto") or ""),
                linhas,
                arquivo,
                str(d.get("no_lugar_de") or ""),
                d.get("ensaio") is True,
            )
        )

    @r.get("/agente/{token}/dados/{importacao_id}")
    def ver_envio(request: Request, token: str, importacao_id: str) -> dict[str, Any]:
        return agentes.ver(banco(request), entrar(request, token, "dados"), importacao_id)

    @r.post("/agente/{token}/dados/{importacao_id}")
    def corrigir(
        request: Request, token: str, importacao_id: str, corpo: Correcao
    ) -> dict[str, Any]:
        x = entrar(request, token, "dados")
        return agentes.corrigir(banco(request), x, importacao_id, corpo.mapa, corpo.ajustes)

    # ---- o sócio

    @r.get("/equipe/{token}/agentes", response_class=HTMLResponse)
    def ver_agentes(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, "equipe")
            html = renderizar_agentes(
                banco(request),
                ator,
                cfg.escritorio,
                f"/equipe/{token}/agentes",
                voltar=f"/equipe/{token}",
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/equipe/{token}/agentes")
    def criar(request: Request, token: str, corpo: Novo) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        convites.exigir_socio(ator)
        d = agentes.criar(
            banco(request),
            ator,
            {"nome": corpo.nome, "responsavel": corpo.responsavel},
            pode=corpo.pode,
            nomes=corpo.nomes,
            por_dia=corpo.por_dia,
            dias=corpo.dias,
            escritorio=cfg.escritorio,
            url_publica=cfg.url_publica,
        )
        return JSONResponse(d, headers=SEM_CACHE)

    @r.post("/equipe/{token}/agentes/caderninho")
    def anotar(request: Request, token: str, corpo: NoCaderninho) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        return assentos.responder(banco(request), ator, corpo.id, corpo.resposta)

    @r.post("/equipe/{token}/agentes/assento/{assento}")
    def ocupar(request: Request, token: str, assento: str, corpo: Ocupar) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        onde = {"escritorio": cfg.escritorio, "url_publica": cfg.url_publica}
        d = assentos.ocupar(banco(request), ator, assento, corpo.qual, **onde)
        return JSONResponse(d, headers=SEM_CACHE)

    @r.post("/equipe/{token}/agentes/{ia_id}/{acao}")
    def decidir(
        request: Request,
        token: str,
        ia_id: str,
        acao: Literal["mudar", "renovar", "cortar", "ligar"],
        corpo: Escolhas,
    ) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        b = banco(request)
        if acao == "renovar":
            d = agentes.renovar(b, ator, ia_id)
        elif acao == "cortar":
            d = agentes.revogar(b, ator, ia_id)
        elif acao == "mudar":
            d = agentes.mudar(b, ator, ia_id, corpo.pode, corpo.nomes, corpo.por_dia)
        else:
            d = agentes.ligar(
                b,
                ator,
                ia_id,
                corpo.pode,
                corpo.nomes,
                corpo.por_dia,
                escritorio=cfg.escritorio,
                url_publica=cfg.url_publica,
            )
        return JSONResponse(d, headers=SEM_CACHE)

    @r.get("/equipe/{token}/agentes/{ia_id}/ver/{tarefa_id}")
    def previa(request: Request, token: str, ia_id: str, tarefa_id: str) -> Response:
        try:
            ator, _ = views.abrir(banco(request), token, "equipe")
            return texto(agentes.previa(banco(request), ator, ia_id, tarefa_id))
        except ErroPrumo as erro:
            return erro_html(erro)

    return r
