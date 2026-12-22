"""Demonstração pública (R-150): escritório inventado, num banco que some a cada início.

Nunca abre o banco configurado: `PAUTA_DEMO=1` ligada por engano num servidor de verdade mostra
dados inventados, sem tocar nos reais.
"""

import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from pauta import convites, db, demonstracao, pessoas, views
from pauta.acesso import Ator
from pauta.config import Config
from pauta.erros import NaoEncontrado

NOME = "Escritório Exemplo · demonstração"
CORPO_MAXIMO = 200_000  # bytes: ninguém hospeda arquivo numa demonstração aberta
SEM_ARQUIVO = "Na demonstração não dá para enviar arquivos."


def preparar(cfg: Config) -> Config:
    pasta = Path(tempfile.mkdtemp(prefix="pauta-demo-"))
    novo = cfg.model_copy(
        update={
            "banco": pasta / "demo.db",
            "arquivos": None,
            "copias": None,
            "escritorio": NOME,
            "djen_url": "",  # não consulta o CNJ em nome de visitantes
        }
    )
    db.migrar(novo.banco)
    gente, _ = demonstracao.criar_equipe(novo.banco)
    demonstracao.popular(novo.banco, gente)
    with db.transacao(novo.banco) as con:  # os tokens da equipe fictícia não servem a ninguém
        con.execute("DELETE FROM token")
    return novo


def equipe() -> list[dict[str, str]]:
    return [
        {"chave": chave, "nome": nome, "papel": papel}
        for chave, nome, papel, *_ in demonstracao.EQUIPE
    ]


def _quem(banco: Path, chave: str) -> Ator:
    email = next((e for c, _, _, e, _ in demonstracao.EQUIPE if c == chave), None)
    if not email:
        raise NaoEncontrado("Essa pessoa não está na demonstração.")
    with db.leitura(banco) as con:
        x = next(p for p in pessoas.listar(con) if p["email"] == email)
    return Ator(x["id"], x["nome"], x["papel"], "total", "link")


def rotas(cfg: Config) -> APIRouter:
    r = APIRouter(include_in_schema=False)

    @r.post("/demo/{chave}/tela")
    def tela(chave: str) -> RedirectResponse:
        banco = Path(cfg.banco)
        link = views.gerar(banco, _quem(banco, chave), "caixa")
        return RedirectResponse(link["caminho"], status_code=303)

    @r.post("/demo/{chave}/ia")
    def ia(chave: str) -> RedirectResponse:
        banco = Path(cfg.banco)
        url = convites.convidar(banco, None, _quem(banco, chave).pessoa_id)["url"]
        return RedirectResponse(url, status_code=303)

    return r


def _recusa(request: Request) -> tuple[int, str] | None:
    if request.method not in ("POST", "PUT", "PATCH"):
        return None
    if "multipart/" in request.headers.get("content-type", "").lower():
        return 403, SEM_ARQUIVO
    tamanho = request.headers.get("content-length", "")
    if "transfer-encoding" in request.headers or (tamanho and not tamanho.isdigit()):
        return 411, "Mande o tamanho do conteúdo."
    if tamanho and int(tamanho) > CORPO_MAXIMO:
        return 413, "Texto grande demais para a demonstração."
    return None


class Limites:
    """Recusa arquivos e textos enormes antes de lê-los. ASGI puro: não segura o fluxo do MCP."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http" and (nao := _recusa(request := Request(scope))):
            codigo, mensagem = nao
            resposta: Any = JSONResponse({"mensagem": mensagem}, status_code=codigo)
            if "text/html" in request.headers.get("accept", ""):
                resposta = HTMLResponse(f"<p>{mensagem}</p>", status_code=codigo)
            await resposta(scope, receive, send)
            return
        await self.app(scope, receive, send)


def montar(app: FastAPI, cfg: Config) -> None:
    app.include_router(rotas(cfg))
    app.add_middleware(Limites)
