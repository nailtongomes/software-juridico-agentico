"""Telas públicas do modelo. A visita só conhece as duas cópias da própria sessão."""

import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from prumo import (
    __version__,
    central_prazos,
    chaves,
    db,
    estacao,
    mesa,
    meu_painel,
    modelo,
    plano_prazo,
    trabalho,
    web,
)
from prumo.acesso import Ator
from prumo.modelo import NOME
from prumo.relogio import hoje

COOKIE = "prumo_modelo"
DURACAO = 86400
BASE = "/demonstracao"
PERFIS = {**modelo.PERFIS, "solo": ("Nailton", "socio", "Advogado solo")}


class Visita:
    def __init__(self) -> None:
        self.pasta = TemporaryDirectory(prefix="prumo-visita-")
        self.fim = time.monotonic() + DURACAO
        self.equipes: dict[bool, dict[str, Ator]] = {}

    def banco(self, solo: bool) -> Path:
        return Path(self.pasta.name) / ("solo.db" if solo else "equipe.db")


class Visitas:
    def __init__(self) -> None:
        self.trava = Lock()
        self.ativas: dict[str, Visita] = {}
        self.original = Visita()
        self.dia = hoje()

    def abrir(self, chave: str, perfil: str) -> tuple[Path, Ator, Visita]:
        with self.trava:
            visita = self.ativas.get(chave)
            if not visita or visita.fim <= time.monotonic() or perfil not in PERFIS:
                raise HTTPException(404, "Abra novamente a demonstração.")
            solo = perfil == "solo"
            banco = visita.banco(solo)
            if solo not in visita.equipes:
                if self.dia != hoje():
                    self.original, self.dia = Visita(), hoje()
                fonte = self.original.banco(solo)
                if solo not in self.original.equipes:
                    self.original.equipes[solo] = modelo.popular(fonte, solo)
                with db.leitura(fonte) as con, closing(sqlite3.connect(banco)) as dest:
                    con.backup(dest)
                visita.equipes[solo] = self.original.equipes[solo]
            return banco, visita.equipes[solo]["nailton" if solo else perfil], visita

    def iniciar(self, chave: str) -> str:
        with self.trava:
            self.ativas = {k: v for k, v in self.ativas.items() if v.fim > time.monotonic()}
            if chave not in self.ativas:
                if len(self.ativas) >= 64:
                    self.ativas.pop(next(iter(self.ativas)))
                chave = chaves.avulsa()
                self.ativas[chave] = Visita()
            return chave


def rotas() -> APIRouter:
    r = APIRouter(include_in_schema=False)
    visitas = Visitas()

    @r.get("/escritorio-modelo")
    @r.get(BASE)
    def inicio(request: Request, perfil: str = "nailton") -> HTMLResponse:
        if perfil not in PERFIS:
            raise HTTPException(404)
        anterior = request.cookies.get(COOKIE, "")
        chave = visitas.iniciar(anterior)
        html = web.telas.get_template("modelo.html").render(
            nome=NOME, perfis=PERFIS, perfil=perfil, versao=__version__
        )
        resposta = HTMLResponse(html, headers=web.DE_ACESSO)
        if chave != anterior:
            resposta.set_cookie(
                COOKIE,
                chave,
                max_age=DURACAO,
                httponly=True,
                samesite="lax",
                secure=request.url.scheme == "https",
            )
        return resposta

    @r.post(BASE + "/reiniciar")
    def reiniciar(request: Request) -> RedirectResponse:
        with visitas.trava:
            visitas.ativas.pop(request.cookies.get(COOKIE, ""), None)
        return RedirectResponse(BASE, 303)

    def abrir(request: Request, perfil: str) -> tuple[Path, Ator, Visita]:
        return visitas.abrir(request.cookies.get(COOKIE, ""), perfil)

    @r.get(BASE + "/{perfil}/item/{nota}")
    def item(
        nota: str, sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]
    ) -> dict[str, Any]:
        b, a, _ = sessao
        return mesa.ao_lado(b, a, nota)

    @r.get(BASE + "/{perfil}/trabalho/{nota}")
    def ficha(
        perfil: str, nota: str, sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]
    ) -> HTMLResponse:
        b, a, _ = sessao
        base = f"{BASE}/{perfil}"
        return HTMLResponse(
            web.renderizar_trabalho(
                trabalho.ficha(b, a, nota), a, NOME, f"{base}/trabalho/{nota}", "#", base + "/caixa"
            ),
            headers=web.SEM_CACHE,
        )

    @r.get(BASE + "/{perfil}/estacao")
    def indice(sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]) -> JSONResponse:
        b, a, _ = sessao
        return JSONResponse(estacao.ler(b, a), headers=web.SEM_CACHE)

    @r.get(BASE + "/{perfil}/estacao/{nota}/leitores")
    def leitores(
        nota: str, sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]
    ) -> JSONResponse:
        b, a, _ = sessao
        return JSONResponse(estacao.leitores(b, a, nota), headers=web.SEM_CACHE)

    @r.post(BASE + "/{perfil}/estacao")
    def agir(
        corpo: estacao.Acao, sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]
    ) -> dict[str, Any]:
        b, a, _ = sessao
        return estacao.agir(b, a, corpo)

    @r.get(BASE + "/{perfil}/prazos")
    def prazos(
        request: Request, perfil: str, sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]
    ) -> HTMLResponse:
        b, a, _ = sessao
        return web.pagina_prazos(b, a, f"{BASE}/{perfil}", NOME, request)

    @r.post(BASE + "/{perfil}/prazos")
    def organizar(
        corpo: central_prazos.Pedido, sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]
    ) -> dict[str, Any]:
        b, a, _ = sessao
        return central_prazos.executar(b, a, corpo)

    @r.get(BASE + "/{perfil}")
    @r.get(BASE + "/{perfil}/{tela}")
    def ver(
        request: Request,
        perfil: str,
        sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)],
        tela: str = "agenda",
    ) -> HTMLResponse:
        b, a, _ = sessao
        base = f"{BASE}/{perfil}"
        abas = {k: f"{base}/{k}" for k in ("caixa", "chegou", "pendencias", "mais")}
        abas["agenda"] = base
        abas["modelo"] = "sim"
        q = dict(request.query_params)
        args = (b, a, NOME, base)
        paginas = {
            "caixa": lambda: web.renderizar_caixa(*args, abas),
            "painel": lambda: web.renderizar_mesa(*args, q.get("ver", "")),
            "agenda": lambda: web.renderizar_agenda(
                *args, q.get("pessoa"), q.get("inicio"), abas=abas
            ),
            "chegou": lambda: web.renderizar_chegou(*args, abas),
            "mais": lambda: web.renderizar_mais(*args, abas),
            "lista": lambda: web.renderizar_lista(*args, q, abas),
            "relatorio": lambda: web.renderizar_relatorio(*args, q, abas),
            "comandos": lambda: web.renderizar_comandos(a, NOME, base, abas),
            "pendencias": lambda: web.renderizar_pendencias(
                *args, abas, {"repo": "", "escritorio": NOME, "destino": ""}
            ),
        }
        html = (
            paginas[tela]()
            if tela in paginas
            else f'<p>Fora da demonstração. <a href="{base}/caixa">Voltar ao dia</a></p>'
        )
        for lugar in ("diario", "arrumar"):
            html = html.replace(f"/{lugar}/{perfil}", f"{base}/{lugar}")
        return HTMLResponse(html, headers=web.SEM_CACHE)

    @r.post(BASE + "/{perfil}/painel")
    def ajustar(
        corpo: web.MudancaDoPainel, sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]
    ) -> dict[str, Any]:
        b, a, _ = sessao
        if set(corpo.mudar) != {"dias_revisao"}:
            raise HTTPException(403, "Na demonstração, ajuste apenas o tempo para revisar.")
        return meu_painel.mudar(b, a, corpo.mudar)

    @r.post(BASE + "/{perfil}/conferir")
    def conferir(
        corpo: web.Conferencia, sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]
    ) -> dict[str, Any]:
        b, a, _ = sessao
        return trabalho.conferir(b, a, corpo.id, corpo.certo, corpo.motivo)

    @r.post(BASE + "/{perfil}/trabalho/{nota}/planejar")
    def planejar(
        nota: str,
        corpo: web.PlanoPessoal,
        sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)],
    ) -> dict[str, Any]:
        b, a, _ = sessao
        return plano_prazo.pessoal(b, a, nota, corpo.etapas, corpo.confirmar)

    @r.get(BASE + "/{perfil}/arquivo/{nota}")
    def documento(
        nota: str, sessao: Annotated[tuple[Path, Ator, Visita], Depends(abrir)]
    ) -> Response:
        b, a, _ = sessao
        conteudo, _nome = trabalho.word(b, a, nota)
        return Response(
            conteudo.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={**web.SEM_CACHE, "Content-Disposition": "attachment; filename=exemplo.docx"},
        )

    @r.post(BASE + "/{perfil}/{caminho:path}")
    def indisponivel() -> JSONResponse:
        return JSONResponse({"mensagem": "Esta ação fica fora da demonstração."}, 403)

    return r
