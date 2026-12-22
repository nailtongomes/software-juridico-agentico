"""Telas de link: agenda no celular e envio de documentos pelo cliente.

Sem login: o link é a chave (views.abrir). As ações chamam os serviços (agenda, documentos),
nunca regras próprias. `renderizar_*` também gera as versões de demonstração estáticas usadas
nas capturas de tela e no GitHub Pages (demo=True: nada é gravado).
"""

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, PackageLoader, select_autoescape
from pydantic import BaseModel
from starlette.datastructures import UploadFile

from pauta import agenda, documentos, views
from pauta.acesso import Ator
from pauta.config import Config
from pauta.erros import ErroPauta

telas = Environment(
    loader=PackageLoader("pauta", "telas"),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)
CODIGO_FONTE = "https://github.com/nailtongomes/software-juridico-agentico"
# AGPL §13: quem usa pela rede deve achar o código-fonte. Quem modificar, aponte para o seu.
telas.globals["codigo_fonte"] = CODIGO_FONTE
PASTA_ESTATICA = Path(__file__).parent / "estatico"
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _periodo(ini: str, fim: str) -> str:
    a, b = date.fromisoformat(ini), date.fromisoformat(fim)
    if a == b:
        return f"{a.day} {MESES[a.month - 1]}"
    return f"{a.day} {MESES[a.month - 1]} – {b.day} {MESES[b.month - 1]}"


def renderizar_agenda(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    pessoa: str | None = None,
    inicio: str | None = None,
    estatico: str = "/estatico",
    demo: bool = False,
    links: dict[str, str] | None = None,
) -> str:
    semana = inicio or agenda.inicio_da_semana().isoformat()  # a view mostra seg–dom
    dados = agenda.listar(banco, ator, pessoa=pessoa, inicio=semana, dias=7)
    ini = date.fromisoformat(dados["inicio"])

    def link(**q: str | None) -> str:
        if links is not None:  # demonstração estática: links fixos
            return links.get(q.get("pessoa") or "", "#")
        partes = {"pessoa": pessoa, "inicio": inicio, **q}
        query = "&".join(f"{k}={v}" for k, v in partes.items() if v)
        return f"{base}?{query}" if query else base

    filtros = []
    if ator.papel in ("socio", "controladoria", "secretaria"):
        filtros.append(
            {"rotulo": "Escritório", "link": link(pessoa="escritorio"), "ativo": not dados["dono"]}
        )
        for p in dados["equipe"]:
            filtros.append(
                {
                    "rotulo": p["nome"].split()[0],
                    "link": link(pessoa=p["id"]),
                    "ativo": dados["dono"] == p["id"],
                }
            )
    return telas.get_template("agenda.html").render(
        agenda=dados,
        escritorio=escritorio,
        periodo=_periodo(dados["inicio"], dados["fim"]),
        filtros=filtros,
        link_hoje=link(inicio=None) if links is None else "#",
        link_semana_anterior=link(inicio=(ini - timedelta(days=7)).isoformat())
        if links is None
        else "#",
        link_semana_seguinte=link(inicio=(ini + timedelta(days=7)).isoformat())
        if links is None
        else "#",
        base_acoes=base,
        estatico=estatico,
        demo=demo,
        pode_mover=ator.escopo == "total",
    )


def renderizar_envio(
    parametros: dict[str, Any],
    quem_pediu: str,
    escritorio: str,
    acao: str,
    expira_em: str,
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    expira = datetime.fromisoformat(expira_em)
    return telas.get_template("envio.html").render(
        escritorio=escritorio,
        titulo=parametros.get("titulo", ""),
        pedido=parametros.get("pedido"),
        quem_pediu=quem_pediu,
        acao=acao,
        aceitos=",".join(sorted(documentos.EXTENSOES)),
        max_arquivos=documentos.MAX_ARQUIVOS,
        max_mb=documentos.MAX_ARQUIVO // (1024 * 1024),
        expira=f"{expira.day:02d}/{expira.month:02d}",
        estatico=estatico,
        demo=demo,
    )


def renderizar_envio_ok(escritorio: str, mensagem: str, arquivos: list[str]) -> str:
    return telas.get_template("envio_ok.html").render(
        escritorio=escritorio, mensagem=mensagem, arquivos=arquivos, estatico="/estatico"
    )


def _erro_html(erro: ErroPauta) -> HTMLResponse:
    html = telas.get_template("erro.html").render(
        mensagem=erro.mensagem, proximo_passo=erro.proximo_passo or "", estatico="/estatico"
    )
    return HTMLResponse(html, status_code=erro.status_http)


class Mover(BaseModel):
    id: str
    quando: str | None = None
    dono: str | None = None


class Reorganizar(BaseModel):
    data: str
    ordem: list[str]


SEM_CACHE = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}


def rotas_web(cfg: Config) -> APIRouter:
    r = APIRouter(include_in_schema=False)
    guarda = documentos.GuardaLocal(cfg.pasta_arquivos)

    def banco(request: Request) -> Path:
        return request.app.state.banco

    @r.get("/v/{token}", response_class=HTMLResponse)
    def ver_agenda(
        request: Request, token: str, pessoa: str | None = None, inicio: str | None = None
    ) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "agenda")
            html = renderizar_agenda(
                banco(request),
                ator,
                cfg.escritorio,
                base=f"/v/{token}",
                pessoa=pessoa or params.get("pessoa"),
                inicio=inicio,
            )
        except ErroPauta as erro:
            return _erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/mover")
    def mover(request: Request, token: str, corpo: Mover) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "agenda")
        return agenda.mover(banco(request), ator, corpo.id, quando=corpo.quando, dono=corpo.dono)

    @r.post("/v/{token}/reorganizar")
    def reorganizar(request: Request, token: str, corpo: Reorganizar) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "agenda")
        return agenda.reorganizar(banco(request), ator, corpo.data, corpo.ordem)

    @r.get("/enviar/{token}", response_class=HTMLResponse)
    def ver_envio(request: Request, token: str) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "envio_documentos")
            expira = views.expira_em(banco(request), token)
        except ErroPauta as erro:
            return _erro_html(erro)
        html = renderizar_envio(params, ator.nome, cfg.escritorio, f"/enviar/{token}", expira)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/enviar/{token}", response_class=HTMLResponse)
    async def enviar(request: Request, token: str) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "envio_documentos")
            form = await request.form(
                max_files=documentos.MAX_ARQUIVOS + 1, max_part_size=documentos.MAX_ARQUIVO
            )
            arquivos = [
                documentos.Arquivo(f.filename or "", f.file)
                for f in form.getlist("arquivos")
                if isinstance(f, UploadFile) and f.filename
            ]
            resultado = documentos.receber(
                banco(request),
                guarda,
                ator,
                params,
                arquivos,
                enviado_por=str(form.get("nome") or ""),
                mensagem=str(form.get("recado") or ""),
            )
            views.contar_uso(banco(request), token)
        except ErroPauta as erro:
            return _erro_html(erro)
        html = renderizar_envio_ok(
            cfg.escritorio, resultado["mensagem"], [a.nome for a in arquivos]
        )
        return HTMLResponse(html, headers=SEM_CACHE)

    return r


def montar_estatico(app: Any) -> None:
    app.mount("/estatico", StaticFiles(directory=PASTA_ESTATICA), name="estatico")
