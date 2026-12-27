"""As telas da rede: a da pessoa e a do link, que abre sem conta (R-428, R-432)."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from temis import markdown, rede, views
from temis.caderno import nota_visivel
from temis.config import Config
from temis.db import leitura
from temis.erros import ErroTemis, NaoEncontrado
from temis.web import DE_ACESSO, PESSOAL, SEM_CACHE, erro_html, telas


class Campos(BaseModel):
    campos: dict[str, Any] = {}


class DeFora(BaseModel):
    nome: str = Field("", max_length=200)
    contato: str = Field("", max_length=300)
    texto: str = Field("", max_length=5000)
    site: str = Field("", max_length=300)  # ninguém vê este campo: quem preenche é robô


def rotas_da_rede(cfg: Config) -> APIRouter:
    r = APIRouter(include_in_schema=False)
    na_rede = {"central": cfg.mestre, "url": cfg.url_publica}
    casa = {"central": cfg.mestre, "escritorio": cfg.escritorio}

    def banco(request: Request) -> Path:
        return request.app.state.banco

    @r.get("/v/{token}/rede", response_class=HTMLResponse)
    def ver(
        request: Request,
        token: str,
        cidade: str = "",
        servico: str = "",
        virtual: bool = False,
        pagina: int = 1,
        responder: str = "",
    ) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            filtros = {"cidade": cidade, "servico": servico, "virtual": virtual}
            tipos = [x for x in rede.TIPOS if x != "equipe"] if ator.papel == "socio" else []
            meus = {
                t: rede.perfil(
                    banco(request), ator, {"tipo": t}, escritorio=cfg.escritorio, **na_rede
                )
                for t in (tipos or (["advogado"] if ator.papel in rede.PUBLICAM else []))
            }
            chegada = None
            if responder:
                with leitura(banco(request)) as con:
                    chegada = rede.o_que_chegou(nota_visivel(con, ator, responder))
            html = telas.get_template("rede.html").render(
                escritorio=cfg.escritorio,
                voltar=f"/v/{token}/caixa",
                aqui=f"/v/{token}/rede",
                base_acoes=f"/v/{token}/rede",
                estatico="/estatico",
                pode=ator.escopo == "total" and ator.papel in rede.FALAM,
                meus=meus,
                chegada=chegada,
                f=filtros,
                achados=rede.procurar(banco(request), ator, "", filtros, pagina, **na_rede),
                servicos=rede.SERVICOS,
                dia=lambda d: f"{d[8:10]}/{d[5:7]}/{d[:4]}",
            )
        except ErroTemis as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/rede/perfil")
    def publicar(request: Request, token: str, corpo: Campos) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        campos = {**corpo.campos, "confirmar": True}
        d = rede.perfil(banco(request), ator, campos, escritorio=cfg.escritorio, **na_rede)
        dito = {
            "publicado": "Publicado.",
            "retirado": "Seu perfil saiu do ar.",
            "link_novo": "Link novo criado. O antigo parou de funcionar.",
        }
        return {"mensagem": dito[d["estado"]]}

    @r.post("/v/{token}/rede/mensagem")
    def escrever(request: Request, token: str, corpo: Campos) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        d = rede.mensagem(banco(request), ator, {**corpo.campos, "confirmar": True}, **casa)
        if d["estado"] == "bloqueada":
            return {"mensagem": f"{d['de']} não consegue mais escrever a este escritório."}
        depois = (
            "Agora diga, em “Chegou”, o que fazer com a mensagem."
            if d["resposta"]
            else "A resposta aparece em “Chegou”."
        )
        return {"mensagem": f"Enviada a {d['para']}. {depois}"}

    # `perfil` é público e não é chave de escritório nenhum: a portaria o deixa na entrada
    @r.get("/rede/{perfil}")
    def pelo_link(request: Request, perfil: str) -> Response:
        navegador = "text/html" in request.headers.get("accept", "")
        try:
            d = rede.pelo_link(cfg.mestre, perfil, cfg.url_publica)
        except ErroTemis as erro:
            if navegador:
                return erro_html(erro)
            raise
        if not navegador:
            return PlainTextResponse(markdown.perfil_para_ia(d), headers=SEM_CACHE)
        html = telas.get_template("perfil.html").render(
            d=d, estatico="/estatico", base_acoes=f"/rede/{perfil}"
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/rede/{perfil}")
    def de_fora(perfil: str, corpo: DeFora) -> dict[str, str]:
        if corpo.site:
            raise NaoEncontrado("Não deu para enviar.", "Use o contato que está no perfil.")
        return rede.mensagem_de_fora(cfg.mestre, perfil, corpo.nome, corpo.contato, corpo.texto)

    return r
