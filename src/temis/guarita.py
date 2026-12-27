"""Antes de qualquer rota: tamanho do que chega e ritmo de cada endereço (R-250).

ASGI puro, para não segurar o fluxo do MCP. Quem conta as chamadas da IA é o `limites.Freio`, por
pessoa: as IAs de muita gente chegam pelo mesmo endereço, o do serviço de IA.
"""

import re
from ipaddress import ip_address
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

from temis import planilha
from temis.limites import Freio

CORPO = 4_000_000  # bytes: o maior texto que um serviço aceita, com folga para os acentos
ARQUIVO = planilha.MAX_ARQUIVO + 1_000_000
COM_ARQUIVO = re.compile(r"/(v/[^/]+/importar|agente/[^/]+/dados|diario/[^/]+/(entregar|caderno))")
# onde se entra sem ter entrado: chutar código e encher o cadastro de aplicativos custa caro aqui
DE_ACESSO = re.compile(r"/(register|authorize|token|conectar|contas?|entrar/.*|convite/.*|rede/.*)")
SEM_CONTA = re.compile(r"/(mcp|saude|estatico/.*)")
ACESSO_POR_MINUTO, POR_MINUTO = 60, 600
GRANDE = "É grande demais para mandar de uma vez. Nada foi gravado: divida em partes."
AO_MESMO_TEMPO = 200  # além disso, responde na hora em vez de travar todos
CHEIO = "Há gente demais usando agora. Tente de novo em um minuto."
RAPIDO = "São pedidos demais deste endereço. Espere um minuto e tente de novo."


def da_casa(endereco: str) -> bool:
    """Endereço de rede interna: quem chega por ele é o proxy, e não uma pessoa."""
    try:
        return ip_address(endereco).is_private
    except ValueError:
        return False


def _endereco(scope: Any, cabecalho: bytes) -> str:
    achado = next((v for k, v in scope["headers"] if k == cabecalho), b"").decode("latin-1").strip()
    try:
        return str(ip_address(achado))
    except ValueError:
        return ""


class Guarita:
    def __init__(
        self, app: Any, corpo: int = CORPO, arquivo: str = "", visitante: str = ""
    ) -> None:
        """`arquivo`: por que aqui não se envia arquivo. Vazio: pode. `visitante`: o cabeçalho em
        que o proxy de fora escreve o endereço de quem visita (R-301)."""
        self.visitante = visitante.strip().lower().encode()
        self.app, self.corpo, self.sem_arquivo = app, corpo, arquivo
        self.freio, self.atendendo = Freio(), 0

    def _teto(self, caminho: str) -> int:
        com = not self.sem_arquivo and COM_ARQUIVO.fullmatch(caminho)
        return ARQUIVO if com else self.corpo

    def _recusa(self, request: Request) -> tuple[int, str] | None:
        caminho = request.url.path
        if not SEM_CONTA.fullmatch(caminho):
            de = request.client.host if request.client else ""
            acesso = DE_ACESSO.fullmatch(caminho)
            ritmo = ACESSO_POR_MINUTO if acesso else POR_MINUTO
            if da_casa(de):  # é o proxy, e atrás dele estão todos
                ritmo *= 10
            if not self.freio.cabe(f"{de} {ritmo}", ritmo):
                return 429, RAPIDO
        if self.sem_arquivo and "multipart/" in request.headers.get("content-type", "").lower():
            return 403, self.sem_arquivo
        tamanho = request.headers.get("content-length", "")
        if tamanho.isdigit() and int(tamanho) > self._teto(caminho):
            return 413, GRANDE
        return None

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if self.visitante and (de := _endereco(scope, self.visitante)):
            scope = {**scope, "client": (de, 0)}
        request = Request(scope)
        nao = (503, CHEIO) if self.atendendo >= AO_MESMO_TEMPO else self._recusa(request)
        if nao and request.url.path != "/saude":
            await dizer(request, *nao)(scope, receive, send)
            return
        self.atendendo += 1
        try:
            await self._passar(scope, receive, send, request)
        finally:
            self.atendendo -= 1

    async def _passar(self, scope: Any, receive: Any, send: Any, request: Request) -> None:
        teto, veio, passou, comecou = self._teto(request.url.path), 0, False, False

        async def receber() -> Any:
            """Sem o tamanho declarado, conta o que chega e para de ler no teto."""
            nonlocal veio, passou
            m = await receive()
            veio += len(m.get("body", b""))
            if veio > teto:
                passou = True
                return {"type": "http.disconnect"}
            return m

        async def responder(m: Any) -> None:
            nonlocal comecou
            if not passou or comecou:
                comecou = True
                await send(m)

        try:
            await self.app(scope, receber, responder)
        except Exception:
            if not passou or comecou:
                raise
        if passou and not comecou:
            await dizer(request, 413, GRANDE)(scope, receive, send)


def dizer(request: Request, codigo: int, mensagem: str) -> Any:
    espera = {"Retry-After": "60"} if codigo in (429, 503) else {}
    if "text/html" in request.headers.get("accept", ""):
        return HTMLResponse(f"<p>{mensagem}</p>", status_code=codigo, headers=espera)
    return JSONResponse({"mensagem": mensagem}, status_code=codigo, headers=espera)
