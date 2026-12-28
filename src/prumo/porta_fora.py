"""O endereço do trabalho levado para fora: a IA lê e devolve, ou a pessoa faz a ponte (R-423)."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from prumo import fora, views
from prumo.config import Config
from prumo.erros import ErroPrumo
from prumo.web import DE_ACESSO, SEM_CACHE, erro_html, telas


class Volta(BaseModel):
    texto: str = Field("", max_length=400_000)
    link: str = Field("", max_length=2000)
    pronto: str = Field("", max_length=2000)
    recado: str = Field("", max_length=1500)
    ia: str = Field("", max_length=200)  # como ela se chama: vai para o histórico (R-425)


def rotas_de_fora(cfg: Config) -> APIRouter:
    r = APIRouter(include_in_schema=False)

    def banco(request: Request) -> Path:
        return request.app.state.banco

    def base(token: str) -> str:
        return cfg.url_publica.rstrip("/") + views.MODELOS["fora"].format(token=token)

    @r.get("/fora/{token}")
    def ver(request: Request, token: str) -> Response:
        navegador = "text/html" in request.headers.get("accept", "")
        try:
            ator, p = views.abrir(banco(request), token, "fora")
            guia = fora.guia(banco(request), ator, p["itens"], base(token))
            if not navegador:
                return PlainTextResponse(guia, headers=SEM_CACHE)
            itens = fora.lista(banco(request), ator, p["itens"])
        except ErroPrumo as erro:
            if navegador:
                return erro_html(erro)
            raise
        html = telas.get_template("fora.html").render(
            itens=itens,
            guia=guia,
            escritorio=cfg.escritorio,
            base_acoes=f"/fora/{token}",
            estatico="/estatico",
            demo=False,
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.get("/fora/{token}/{nota_id}")
    def ver_um(request: Request, token: str, nota_id: str) -> Response:
        ator, p = views.abrir(banco(request), token, "fora")
        return PlainTextResponse(
            fora.ler(banco(request), ator, p["itens"], nota_id, base(token)), headers=SEM_CACHE
        )

    @r.post("/fora/{token}/{nota_id}")
    def devolver(request: Request, token: str, nota_id: str, corpo: Volta) -> dict[str, Any]:
        ator, p = views.abrir(banco(request), token, "fora")
        feito = fora.devolver(
            banco(request),
            ator,
            p["itens"],
            nota_id,
            **corpo.model_dump(),
            modelo_peca=cfg.modelo_peca,
        )
        views.contar_uso(banco(request), token)
        return feito

    return r
