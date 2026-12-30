"""A última porta antes da pessoa: nenhum erro sai em inglês, e resposta perdida não vira dúvida.

`Falhas` troca o "Internal Server Error" por uma frase com próximo passo (R-417). `UmaVez` deixa a
tela repetir um envio cuja resposta se perdeu, sem gravar duas vezes (R-418).
"""

import asyncio
import logging
import os
import re
import sqlite3
import time
from collections import OrderedDict
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

from prumo import medidas
from prumo.erros import ErroPrumo, Inesperado, NaoEncontrado
from prumo.registro import sem_chave

log = logging.getLogger("prumo.falhas")
SEM_PAGINA = "Esta página não existe."
VOLTE = "Confira o endereço, ou peça à sua IA o link da sua tela."
_CRUAS = {404: b"Not Found", 500: b"Internal Server Error"}


def explicar(erro: BaseException, onde: str) -> ErroPrumo:
    """O que se diz à pessoa. O defeito mesmo vai para o registro, com um código que os liga."""
    if isinstance(erro, ErroPrumo):
        return erro
    codigo = os.urandom(3).hex()
    log.error("defeito %s em %s", codigo, onde, exc_info=erro)
    medidas.defeito(erro, onde, codigo)
    falhou = "O banco de dados falhou" if isinstance(erro, sqlite3.Error) else "Algo falhou"
    return Inesperado(
        f"{falhou} no Prumo. O defeito ficou anotado com o código {codigo}.",
        "Confira se o que você fez aparece antes de repetir. Se falhar de novo, mande o código a "
        "quem cuida do servidor.",
        regra="R-417",
    )


def so_le_texto(request: Request) -> bool:
    """Pede texto, e não página: é programa (R-435). `*/*` sozinho não conta: é como as redes
    sociais pedem a página para montar a prévia do link."""
    aceita = request.headers.get("accept", "").lower()
    return "text/html" not in aceita and ("text/plain" in aceita or "text/markdown" in aceita)


class Falhas:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        comecou, crua, erro = False, 0, None

        async def responder(m: Any) -> None:
            nonlocal comecou, crua
            if m["type"] == "http.response.start" and not comecou:
                tipo = dict(m.get("headers", [])).get(b"content-type", b"")
                # a resposta pronta das bibliotecas: segura, e escreve outra no lugar
                if m["status"] in _CRUAS and tipo.startswith(b"text/plain"):
                    crua = m["status"]
                    return
            if crua and not comecou:
                return
            comecou = True
            await send(m)

        try:
            await self.app(scope, receive, responder)
        except Exception as e:
            if comecou:
                raise
            erro = e
        if comecou:
            return
        onde = f"{scope['method']} {sem_chave(scope['path'])}"
        if crua == 404 and erro is None:
            dito: ErroPrumo = NaoEncontrado(SEM_PAGINA, VOLTE)
        else:
            dito = explicar(erro or RuntimeError("resposta 500 sem exceção"), onde)
        await escrever(Request(scope), dito)(scope, receive, send)


def escrever(request: Request, erro: ErroPrumo) -> Any:
    from prumo.web import erro_html

    espera = {"Retry-After": "60"} if erro.status_http == 503 else {}
    if "text/html" in request.headers.get("accept", ""):
        r = erro_html(erro, "Página não encontrada" if erro.status_http == 404 else "Não deu certo")
        r.headers.update(espera)
        return r
    return JSONResponse(erro.como_dict(), status_code=erro.status_http, headers=espera)


class UmaVez:
    """A tela manda um número por envio. O mesmo número, no mesmo endereço, recebe a resposta da
    primeira vez. Fica na memória: depois de reiniciar, vale a proteção de cada serviço."""

    NUMERO = re.compile(r"[A-Za-z0-9-]{16,64}")
    GUARDA, QUANTAS, CORPO = 600.0, 200, 20_000  # segundos, respostas e bytes de cada uma

    def __init__(self, app: Any) -> None:
        self.app = app
        self.feitas: OrderedDict[tuple[str, str], tuple[float, asyncio.Future]] = OrderedDict()

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        numero = ""
        if scope["type"] == "http" and scope["method"] == "POST":
            numero = dict(scope["headers"]).get(b"x-pedido", b"").decode("latin-1")
        if not self.NUMERO.fullmatch(numero) or scope["path"].startswith("/demonstracao/"):
            await self.app(scope, receive, send)
            return
        chave = (scope["path"], numero)
        antes = self.feitas.get(chave)
        if antes and (prontas := await asyncio.shield(antes[1])):
            for m in prontas:
                await send(m)
            return
        self._varrer()
        pronta = asyncio.get_running_loop().create_future()
        self.feitas[chave] = time.monotonic(), pronta
        mensagens, tamanho = [], 0

        async def guardar(m: Any) -> None:
            nonlocal tamanho
            tamanho += len(m.get("body", b""))
            if tamanho <= self.CORPO:
                mensagens.append(m)
            await send(m)

        serve = False
        try:
            await self.app(scope, receive, guardar)
            serve = bool(mensagens) and mensagens[0]["status"] < 500 and tamanho <= self.CORPO
        finally:
            if not serve:  # falhou: o próximo envio tenta de verdade
                self.feitas.pop(chave, None)
            pronta.set_result(mensagens if serve else None)

    def _varrer(self) -> None:
        agora = time.monotonic()
        while self.feitas:
            chave, (quando, pronta) = next(iter(self.feitas.items()))
            velha = agora - quando > self.GUARDA or len(self.feitas) >= self.QUANTAS
            if not velha or not pronta.done():
                return
            del self.feitas[chave]
