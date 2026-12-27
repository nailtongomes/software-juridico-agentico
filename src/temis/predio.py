"""A portaria de um endereço com vários escritórios (R-289 a R-291).

Cada escritório é um aplicativo inteiro, com o próprio banco, ligado no primeiro uso. A portaria só
lê o código que vem na frente da chave e entrega o pedido ao aplicativo certo; quem confere a chave
é o banco de lá. O que não traz código vai para a entrada: um Têmis sem ninguém dentro, onde ficam
a página inicial, os guias, o começo do login da IA e a porta de quem hospeda.
"""

import asyncio
import contextvars
import json
import sqlite3
import time
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from temis import chaves, db, escritorios, limites, views
from temis.config import Config
from temis.erros import BancoComDefeito, ErroTemis
from temis.falhas import escrever
from temis.guarita import Guarita, dizer
from temis.web import ENTRADA as COOKIE

# /v/{token}…: todo link do Têmis traz a chave no segundo pedaço
DE_LINK = {x.split("/")[1] for x in views.MODELOS.values()} | {"avisos"}
# aqui a chave vem no corpo: o login da IA e o código digitado
NO_CORPO = {"token": ("code", "refresh_token"), "revoke": ("token",), "conectar": (), "entrar": ()}
CORPO = 64_000
DE_NOVO = 30  # segundos até tentar abrir outra vez o que falhou
FORA = "Este escritório está fora do ar por um defeito. Avise quem cuida do servidor."


@dataclass
class Aberto:
    app: ASGIApp
    parar: asyncio.Event
    tarefa: asyncio.Task
    uso: float = 0.0
    em_curso: int = 0


class ForaDoAr(Exception):
    def __init__(self, mensagem: str = FORA, status: int = 503) -> None:
        self.mensagem, self.status = mensagem, status


class Portaria:
    def __init__(self, cfg: Config, entrada: FastAPI) -> None:
        self.cfg, self.entrada = cfg, entrada
        self.abertos: dict[str, Aberto] = {}
        self.falhou: dict[str, float] = {}
        # sair da memória não devolve as tentativas que alguém já gastou
        self.freios: defaultdict[str, limites.Freio] = defaultdict(limites.Freio)
        self.travas: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.entrada(scope, receive, send)
            return
        request = Request(scope, receive)
        codigo, receive = await self._de_quem(request)
        try:
            aberto = await self.abrir(codigo) if codigo else None
        except ForaDoAr as fora:
            await dizer(request, fora.status, fora.mensagem)(scope, receive, send)
            return
        except BancoComDefeito as erro:  # o conserto leva segundos: não guarda a recusa
            await escrever(request, erro)(scope, receive, send)
            return
        # código que não existe recebe a mesma resposta de chave que não vale
        if not aberto:
            await self.entrada(scope, receive, send)
            return
        aberto.em_curso += 1
        try:
            await aberto.app(scope, receive, send)
        finally:
            aberto.em_curso -= 1
            aberto.uso = time.monotonic()

    # ---- de quem é

    async def _de_quem(self, request: Request) -> tuple[str, Receive]:
        partes = [*request.url.path.split("/"), ""]
        if len(partes) > 2 and partes[1] in DE_LINK:
            return chaves.escritorio(partes[2]), request.receive
        if request.method == "POST" and partes[1] in NO_CORPO:
            corpo, receive = await _espiar(request.receive)
            return _do_corpo(partes[1], corpo), receive
        if request.url.path == "/":
            return chaves.escritorio(request.cookies.get(COOKIE, "")), request.receive
        tipo, _, token = request.headers.get("authorization", "").partition(" ")
        return chaves.escritorio(token.strip()) if tipo.lower() == "bearer" else "", request.receive

    # ---- ligar e desligar

    async def abrir(self, codigo: str) -> Aberto | None:
        if not escritorios.existe(self.cfg, codigo):
            if x := self.abertos.pop(codigo, None):  # tiraram a pasta com o servidor no ar
                x.parar.set()
            return None
        if motivo := escritorios.suspenso(self.cfg, codigo):
            if x := self.abertos.pop(codigo, None):
                x.parar.set()
            contato = f" Fale com {self.cfg.contato}." if self.cfg.contato else ""
            raise ForaDoAr(f"Este escritório está suspenso: {motivo}.{contato}", 403)
        if x := self.abertos.get(codigo):
            return x
        async with self.travas[codigo]:
            if x := self.abertos.get(codigo):
                return x
            if time.monotonic() - self.falhou.get(codigo, -DE_NOVO) < DE_NOVO:
                raise ForaDoAr
            try:
                self.abertos[codigo] = await self._ligar(codigo)
            except BancoComDefeito:
                raise
            except (sqlite3.Error, OSError, ErroTemis) as erro:
                self.falhou[codigo] = time.monotonic()
                print(f"{codigo}: não abriu: {erro}", flush=True)
                raise ForaDoAr from None
            self._dar_lugar(codigo)
            return self.abertos[codigo]

    def _dar_lugar(self, chegou: str) -> None:
        """Passou do teto, sai da memória quem está parado há mais tempo, nunca quem está sendo
        atendido. Volta sozinho na próxima visita, sem ninguém ligar a IA de novo (R-412)."""
        sobra = len(self.abertos) - self.cfg.abertos
        if sobra <= 0:
            return
        parados = [c for c, x in self.abertos.items() if not x.em_curso and c != chegou]
        for c in sorted(parados, key=lambda c: self.abertos[c].uso)[:sobra]:
            self.abertos.pop(c).parar.set()

    async def _ligar(self, codigo: str) -> Aberto:
        from temis.main import criar_app

        def montar() -> FastAPI:
            dele = escritorios.config_de(self.cfg, codigo)
            app = criar_app(dele, guarita=False, freio=self.freios[codigo])
            app.state.entrada = self.entrada.state.banco
            return app

        app = await asyncio.to_thread(montar)
        pronto, parar = asyncio.Event(), asyncio.Event()

        async def viver() -> None:  # o MCP exige abrir e fechar na mesma tarefa
            async with app.router.lifespan_context(app):
                pronto.set()
                await parar.wait()

        tarefa = asyncio.create_task(viver(), context=contextvars.Context())
        espera = asyncio.create_task(pronto.wait())
        await asyncio.wait({tarefa, espera}, return_when=asyncio.FIRST_COMPLETED)
        espera.cancel()
        if tarefa.done():
            tarefa.result()
        return Aberto(app, parar, tarefa, time.monotonic())

    async def fechar(self) -> None:
        todos, self.abertos = list(self.abertos.values()), {}
        for x in todos:
            x.parar.set()
        await asyncio.gather(*(x.tarefa for x in todos), return_exceptions=True)


async def _espiar(receive: Receive) -> tuple[bytes, Receive]:
    """Lê o corpo pequeno do login e o devolve inteiro a quem vai atender."""
    vieram: list[Message] = []
    corpo = b""
    while len(corpo) <= CORPO:
        m = await receive()
        vieram.append(m)
        corpo += m.get("body", b"")
        if m["type"] != "http.request" or not m.get("more_body"):
            break

    async def de_novo() -> Message:
        return vieram.pop(0) if vieram else await receive()

    return corpo[: CORPO + 1], de_novo


def _do_corpo(onde: str, corpo: bytes) -> str:
    if len(corpo) > CORPO:
        return ""
    texto = corpo.decode("utf-8", "replace")
    if onde == "conectar":
        try:
            codigo = json.loads(texto)["codigo"]
        except (ValueError, KeyError, TypeError):
            return ""
        return chaves.escritorio_do_codigo(codigo) if isinstance(codigo, str) else ""
    campos = parse_qs(texto)
    if onde == "entrar":
        return chaves.escritorio_do_codigo(campos.get("codigo", [""])[0])
    return next((c for n in NO_CORPO[onde] if (c := chaves.escritorio(campos.get(n, [""])[0]))), "")


def criar(cfg: Config) -> ASGIApp:
    from temis.main import criar_app

    # cada um se atualiza na primeira visita ou volta das rotinas: ninguém espera por milhares
    for codigo in escritorios.estragados(cfg):
        print(f"{codigo}: não abriu, e os outros seguem: não é um banco", flush=True)
        db.suspeitar(cfg.escritorios / codigo / escritorios.BANCO, "o arquivo não é um banco")
    da_entrada = cfg.model_copy(
        update={
            "banco": escritorios.preparar_entrada(cfg),
            "escritorio": "Escritórios de advocacia",
            "primeiro_socio": "",
        }
    )
    entrada = criar_app(da_entrada, guarita=False, com_mestre=True)
    portaria = Portaria(cfg, entrada)
    dela = entrada.router.lifespan_context

    @asynccontextmanager
    async def com_os_escritorios(quem: FastAPI) -> AsyncIterator[Any]:
        async with dela(quem) as estado:
            try:
                yield estado
            finally:
                await portaria.fechar()

    entrada.router.lifespan_context = com_os_escritorios
    return Guarita(portaria, visitante=cfg.ip_do_visitante)
