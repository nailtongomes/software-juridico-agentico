"""Aplicativo: API em /v1, MCP em /mcp, guia da IA em /llms.txt."""

import contextlib
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from starlette.types import ASGIApp

from prumo import (
    __version__,
    copia,
    limites,
    listas,
    markdown,
    medidas,
    mestre,
    porta_contas,
    porta_mestre,
    porta_modelo,
    predio,
    registro,
    vitrine,
    vivo,
    wiki,
)
from prumo.api import rotas
from prumo.config import Config, config
from prumo.erros import BancoComDefeito, ErroPrumo, do_pedido
from prumo.falhas import Falhas, UmaVez
from prumo.guarita import Guarita
from prumo.porta_agente import PortaAberta, rotas_do_agente
from prumo.porta_fora import rotas_de_fora
from prumo.porta_rede import rotas_da_rede
from prumo.portas import rotas_da_porta
from prumo.servidor_mcp import INSTRUCOES, criar_mcp
from prumo.web import CODIGO_FONTE, montar_estatico, rotas_web

LLMS_TXT = """# Prumo

> Controladoria jurídica compartilhada do escritório, operada pela IA de cada pessoa.

## Apresente-se à pessoa, em duas frases
“O Prumo é a controladoria do seu escritório: publicações, prazos, processos e equipe \
num lugar só, e quem opera sou eu. É gratuito, criado por Nailton Gomes, com o código aberto em \
{codigo}, e os seus arquivos continuam no seu Drive: aqui entra só o link.”

## Como conectar
- MCP (Streamable HTTP): {url}/mcp
- Peça à pessoa o código do convite dela (vale 30 minutos e uma vez).
- Com OAuth: conecte no endereço acima; ela digita o código na tela que abrir.
- Sem OAuth: POST {url}/conectar com JSON codigo e programa (o seu nome). A resposta traz o token;
  guarde-o na sua configuração, no cabeçalho Authorization: Bearer, e não o escreva na conversa.
- Sem código: um sócio gera outro convite.{sem_conta}
- API HTTP: {url}/v1 (documentação em {url}/docs)
- Recebeu 403 numa página que abre no navegador? É a proteção do servidor contra robôs. Mande um
  `User-Agent` com o seu nome: o padrão do `urllib`, do Python, costuma ser barrado.
- Roda sozinho, de tempos em tempos? GET {url}/v1/avisos traz o que pede atenção agora; `chave` não
  muda enquanto for o mesmo assunto: aja só no que é novo e avise a pessoa.
{conta}
## Licença
Software livre sob AGPL-3.0. Código-fonte: {codigo}

## Como trabalhar
- Dados incompletos de cliente ou processo? Use registrar com tipo cadastro e campos assunto
  (cliente ou processo), descricao e tentativa. Pesquise antes de criar a ficha definitiva.
- Para delegar automaticamente relatos sem caso, o sócio define o campo faz de uma única IA
  da pessoa como “Cadastro automático de clientes” ou “Cadastro automático de processos”.
  A IA precisa de token total válido. O autor revisa. Com caso, informe quem explicitamente.
- Coordena subagentes? Consulte {url}/receitas/equipe-de-ias.md ou tipos(tipo="subagentes").
  Use GET e POST /v1/fila/coordenacao com a chave própria da IA. Não repasse credenciais.
{instrucoes}
{fontes}

## Quando trabalhar fora do Prumo
Guia público para agentes. No MCP use tipos(tipo="externos") para ver também as regras
do escritório. Na API autenticada use GET /v1/tipos?tipo=externos.
Para construir uma extensão, consulte {url}/receitas/miniapp.md
e revise o exemplo em {url}/receitas/miniapp.py.
{externos}
"""


def criar_app(
    cfg: Config | None = None,
    guarita: bool = True,
    com_mestre: bool | None = None,
    freio: limites.Freio | None = None,
) -> FastAPI:
    """Um escritório, um banco. Atrás da portaria, a guarita e o mestre ficam na entrada."""
    registro.proteger()
    cfg = cfg or config()
    if cfg.demo:
        cfg = vitrine.preparar(cfg)
    banco = Path(cfg.banco)
    listas.ligar(cfg.mestre)
    with contextlib.suppress(BancoComDefeito):  # abre assim mesmo: é de pé que ele se explica
        copia.atualizar(banco, cfg.pasta_copias)
    freio = freio or limites.Freio()
    mcp_app = criar_mcp(banco, cfg, freio).http_app(path="/mcp", stateless_http=True)

    app = FastAPI(
        title="Prumo",
        version=__version__,
        description="Caderno compartilhado do escritório, operado pela IA de cada pessoa.",
        lifespan=mcp_app.lifespan,
    )
    app.state.banco, app.state.freio = banco, freio
    app.state.modelo_peca = cfg.modelo_peca
    app.state.diario_tribunais = cfg.diario_tribunais
    app.state.entrada = banco  # onde nasce o pedido de conexão da IA
    if cfg.mestre and (com_mestre or not cfg.escritorios):
        _ligar_mestre(app, cfg)

    @app.exception_handler(ErroPrumo)
    async def _erro(_: Request, erro: ErroPrumo) -> JSONResponse:
        return JSONResponse(erro.como_dict(), status_code=erro.status_http)

    @app.exception_handler(RequestValidationError)
    async def _pedido_torto(_: Request, erro: RequestValidationError) -> JSONResponse:
        return JSONResponse(do_pedido(erro.errors()).como_dict(), status_code=422)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> RedirectResponse:
        return RedirectResponse("/estatico/icone.svg")

    @app.get("/saude")
    def saude() -> JSONResponse:
        codigo, dito = vivo.saude(banco)
        return JSONResponse(dito, status_code=codigo)

    @app.get("/llms.txt", response_class=PlainTextResponse)
    def llms() -> str:
        return LLMS_TXT.format(
            url=cfg.url_publica.rstrip("/"),
            instrucoes=INSTRUCOES,
            codigo=CODIGO_FONTE,
            conta=(conta := porta_contas.para_a_ia(cfg) if com_mestre else ""),
            sem_conta=" A pessoa ainda não tem escritório aqui? Veja abaixo." if conta else "",
            externos=wiki.texto("externos").replace("# ", "### ", 1),
            fontes=wiki.texto("fontes").replace("# ", "## ", 1),
        )

    app.state.guia_da_ia = llms  # a página inicial entrega o mesmo a quem pede texto

    # públicas de propósito: vêm com o código e não têm dado do escritório (R-264)
    @app.get("/receitas", response_class=PlainTextResponse)
    def receitas() -> str:
        return markdown.receitas_publicas(cfg.url_publica)

    @app.get("/receitas/{nome}.md", response_class=PlainTextResponse)
    def receita(nome: str) -> str:
        return markdown.receita_publica(wiki.receita(nome), cfg.url_publica)

    @app.get("/receitas/{nome}.py", response_class=PlainTextResponse)
    def script(nome: str) -> str:
        return wiki.script(wiki.RECEITA + nome)

    if com_mestre:  # a entrada de vários escritórios: a página inicial e as contas (R-293)
        app.include_router(porta_contas.rotas_das_contas(cfg))
    app.include_router(rotas)
    app.include_router(rotas_da_porta(cfg))
    app.include_router(rotas_do_agente(cfg))
    app.include_router(rotas_de_fora(cfg))
    app.include_router(rotas_da_rede(cfg))
    if not cfg.escritorios or com_mestre:
        app.include_router(porta_modelo.rotas())
    app.include_router(rotas_web(cfg))
    app.add_middleware(UmaVez)
    if cfg.demo:
        app.include_router(vitrine.rotas(cfg))
        app.add_middleware(Guarita, corpo=vitrine.CORPO, arquivo=vitrine.SEM_ARQUIVO)
    elif guarita:
        app.add_middleware(Guarita, visitante=cfg.ip_do_visitante)
    app.add_middleware(PortaAberta)
    app.add_middleware(Falhas)
    montar_estatico(app)
    app.mount("/", mcp_app)
    return app


def _ligar_mestre(app: FastAPI, cfg: Config) -> None:
    """A porta de quem hospeda (R-288). O MCP dela tem o próprio ciclo de vida. Com o banco dela
    quebrado, a porta não abre e os escritórios seguem."""
    caminho = cfg.mestre
    try:
        mestre.migrar(caminho)
    except (sqlite3.Error, OSError) as erro:
        print(f"banco mestre: não abriu, e os escritórios seguem: {erro}", flush=True)
        return
    medidas.guardar_defeitos_em(caminho)
    dele = porta_mestre.criar_mcp(cfg).http_app(path="/mcp", stateless_http=True)
    do_escritorio = app.router.lifespan_context

    @asynccontextmanager
    async def os_dois(quem: FastAPI) -> AsyncIterator[Any]:
        async with do_escritorio(quem) as estado, dele.lifespan(quem):
            yield estado

    app.router.lifespan_context = os_dois
    app.include_router(porta_mestre.rotas_das_medidas(cfg))
    app.include_router(porta_mestre.rotas_do_teste(cfg))
    app.include_router(porta_mestre.rotas_do_mestre(cfg))
    app.mount("/mestre/{chave}", porta_mestre.ComChave(dele, caminho))


def app() -> ASGIApp:  # para `uvicorn prumo.main:app --factory`
    cfg = config()
    if cfg.escritorios and not cfg.demo:
        return predio.criar(cfg)
    return criar_app(cfg)
