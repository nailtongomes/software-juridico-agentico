"""Aplicativo: API em /v1, MCP em /mcp, guia da IA em /llms.txt."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from pauta import __version__, db, limites, markdown, mestre, porta_mestre, vitrine, wiki
from pauta.api import rotas
from pauta.config import Config, config
from pauta.erros import ErroPauta
from pauta.guarita import Guarita
from pauta.porta_agente import rotas_do_agente
from pauta.portas import rotas_da_porta
from pauta.servidor_mcp import INSTRUCOES, criar_mcp
from pauta.web import CODIGO_FONTE, montar_estatico, rotas_web

LLMS_TXT = """# Pauta

> Caderno compartilhado do escritório de advocacia, operado pela IA de cada pessoa.

## Como conectar
- MCP (Streamable HTTP): {url}/mcp
- Peça à pessoa o código do convite dela (vale 30 minutos e uma vez).
- Com OAuth: conecte no endereço acima; ela digita o código na tela que abrir.
- Sem OAuth: POST {url}/conectar com JSON codigo e programa (o seu nome). A resposta traz o token;
  guarde-o na sua configuração, no cabeçalho Authorization: Bearer, e não o escreva na conversa.
- Sem código: um sócio gera outro convite.
- API HTTP: {url}/v1 (documentação em {url}/docs)
- Roda sozinho, de tempos em tempos? GET {url}/v1/avisos traz o que pede atenção agora; `chave` não
  muda enquanto for o mesmo assunto: aja só no que é novo e avise a pessoa.

## Licença
Software livre sob AGPL-3.0. Código-fonte: {codigo}

## Como trabalhar
{instrucoes}
{fontes}
"""


def criar_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or config()
    if cfg.demo:
        cfg = vitrine.preparar(cfg)
    banco = Path(cfg.banco)
    db.migrar(banco)
    if cfg.mestre:
        mestre.migrar(cfg.mestre)
    freio = limites.Freio()
    mcp_app = criar_mcp(banco, cfg, freio).http_app(path="/mcp", stateless_http=True)

    app = FastAPI(
        title="Pauta",
        version=__version__,
        description="Caderno compartilhado do escritório, operado pela IA de cada pessoa.",
        lifespan=mcp_app.lifespan,
    )
    app.state.banco, app.state.freio = banco, freio
    if cfg.mestre:
        _ligar_mestre(app, cfg.mestre)

    @app.exception_handler(ErroPauta)
    async def _erro(_: Request, erro: ErroPauta) -> JSONResponse:
        return JSONResponse(erro.como_dict(), status_code=erro.status_http)

    @app.get("/saude")
    def saude() -> dict[str, str]:
        return {"situacao": "ok", "versao": __version__}

    @app.get("/llms.txt", response_class=PlainTextResponse)
    def llms() -> str:
        return LLMS_TXT.format(
            url=cfg.url_publica.rstrip("/"),
            instrucoes=INSTRUCOES,
            codigo=CODIGO_FONTE,
            fontes=wiki.texto("fontes").replace("# ", "## ", 1),
        )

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

    app.include_router(rotas)
    app.include_router(rotas_da_porta(cfg))
    app.include_router(rotas_do_agente(cfg))
    app.include_router(rotas_web(cfg))
    if cfg.demo:
        app.include_router(vitrine.rotas(cfg))
        app.add_middleware(Guarita, corpo=vitrine.CORPO, arquivo=vitrine.SEM_ARQUIVO)
    else:
        app.add_middleware(Guarita)
    montar_estatico(app)
    app.mount("/", mcp_app)
    return app


def _ligar_mestre(app: FastAPI, caminho: Path) -> None:
    """A porta de quem faz o Pauta (R-288). O MCP dele tem o próprio ciclo de vida."""
    dele = porta_mestre.criar_mcp(caminho).http_app(path="/mcp", stateless_http=True)
    do_escritorio = app.router.lifespan_context

    @asynccontextmanager
    async def os_dois(quem: FastAPI) -> AsyncIterator[Any]:
        async with do_escritorio(quem) as estado, dele.lifespan(quem):
            yield estado

    app.router.lifespan_context = os_dois
    app.include_router(porta_mestre.rotas_do_mestre(caminho))
    app.mount("/mestre/{chave}", porta_mestre.ComChave(dele, caminho))


def app() -> FastAPI:  # para `uvicorn pauta.main:app --factory`
    return criar_app()
