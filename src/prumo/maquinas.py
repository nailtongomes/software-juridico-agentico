"""As consultas ao DJEN saem pelas máquinas de quem hospeda, e este servidor fica leve (R-474).

Cada máquina responde no mesmo caminho do CNJ (`maquina.py`). Aqui fica só o revezamento: quem
falhou descansa, a seguinte atende, e por último o servidor tenta por conta própria.
"""

import itertools
import sqlite3
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from prumo import db
from prumo.relogio import hoje

RECUSADA, CAIU = 3600.0, 300.0  # segundos de descanso: o CNJ a recusou, ou ela não respondeu
CHAVE_ERRADA = 401
DIRETO = "este servidor"
SERVIU = "serviu"


class Revezar(httpx.BaseTransport):
    """Entre o Prumo e o CNJ: quem pede não sabe por onde saiu."""

    _descanso: dict[str, float] = {}  # do processo inteiro: um escritório avisa os outros
    _trava = threading.Lock()
    _proxima = itertools.count()

    def __init__(
        self,
        cnj: str,
        maquinas: tuple[str, ...],
        chave: str,
        anotar_em: Path | None = None,
        rede: httpx.BaseTransport | None = None,
    ) -> None:
        self.cnj, self.maquinas, self.chave = urlsplit(cnj).hostname, maquinas, chave
        self.anotar_em, self.rede = anotar_em, rede or httpx.HTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.host != self.cnj:  # o arquivo do caderno mora em outro lugar, sem recusa
            return self.rede.handle_request(request)
        for url in self._na_vez():
            r = self._pela(url, request)
            if r is not None:
                return r
        return self._direto(request)

    def close(self) -> None:
        self.rede.close()

    def _na_vez(self) -> list[str]:
        """Começa por uma diferente a cada consulta: nenhuma chega sozinha ao limite do CNJ."""
        n, agora = next(self._proxima), time.monotonic()
        de = [*self.maquinas[n % len(self.maquinas) :], *self.maquinas[: n % len(self.maquinas)]]
        return [x for x in de if self._descanso.get(x, 0) <= agora]

    def _pela(self, url: str, request: httpx.Request) -> httpx.Response | None:
        nome, comecou = f"máquina {self.maquinas.index(url) + 1}", time.perf_counter()
        busca = f"?{request.url.query.decode()}" if request.url.query else ""
        dela = httpx.Request(
            "GET",
            f"{url}{request.url.path}{busca}",
            headers={"Authorization": f"Bearer {self.chave}", "Accept": "application/json"},
            extensions=request.extensions,
        )
        try:
            r = self.rede.handle_request(dela)
            r.read()
        except httpx.HTTPError:
            r = None
        codigo = r.status_code if r is not None else 0
        serviu = codigo in (200, 404, 422)
        self._anotar(nome, SERVIU if serviu else _porque(codigo), comecou)
        if serviu:
            return r
        with self._trava:
            espera = RECUSADA if codigo in (CHAVE_ERRADA, 403) else CAIU
            self._descanso[url] = time.monotonic() + espera
        return None

    def _direto(self, request: httpx.Request) -> httpx.Response:
        comecou = time.perf_counter()
        try:
            r = self.rede.handle_request(request)
        except httpx.HTTPError:
            self._anotar(DIRETO, _porque(0), comecou)
            raise
        dito = SERVIU if r.status_code in (200, 404, 422) else _porque(r.status_code)
        self._anotar(DIRETO, dito, comecou)
        return r

    def _anotar(self, quem: str, resultado: str, comecou: float) -> None:
        """Só o número da máquina: o endereço dela é de quem hospeda, e fica no .env."""
        if not self.anotar_em:
            return
        ms = round((time.perf_counter() - comecou) * 1000)
        try:
            with db.transacao(self.anotar_em, espera=db.ANOTACAO, sem_teto=True) as con:
                con.execute(
                    "INSERT INTO consulta (dia, quem, resultado, vezes, ms) VALUES (?, ?, ?, 1, ?) "
                    "ON CONFLICT (dia, quem, resultado) DO UPDATE SET vezes = vezes + 1, "
                    "ms = ms + excluded.ms",
                    (hoje().isoformat(), quem, resultado, ms),
                )
        except Exception:  # a conta não pode custar a leitura do diário
            return


def _porque(codigo: int) -> str:
    return {
        0: "não respondeu",
        CHAVE_ERRADA: "chave errada",
        403: "o CNJ recusou",
        429: "consultas demais",
    }.get(codigo, "falhou")


def contas(caminho: Path | None, desde: str) -> list[dict]:
    if not caminho or not caminho.exists():
        return []
    try:
        with db.leitura(caminho) as con:
            return [
                dict(x)
                for x in con.execute(
                    "SELECT quem, resultado, sum(vezes) AS vezes, sum(ms) / sum(vezes) AS em_media "
                    "FROM consulta WHERE dia >= ? GROUP BY quem, resultado ORDER BY 1, 2",
                    (desde,),
                )
            ]
    except sqlite3.Error:
        return []


def conferir(url: str, chave: str, rede: httpx.BaseTransport | None = None) -> str:
    """Uma consulta de verdade por esta máquina. Vazio: está servindo."""
    dia = hoje().isoformat()
    busca = {
        "numeroOab": "1",
        "ufOab": "DF",
        "dataDisponibilizacaoInicio": dia,
        "dataDisponibilizacaoFim": dia,
        "itensPorPagina": 5,
        "pagina": 1,
    }
    try:
        with httpx.Client(transport=rede, timeout=httpx.Timeout(70, connect=10)) as http:
            r = http.get(
                f"{url}/api/v1/comunicacao",
                params=busca,
                headers={"Authorization": f"Bearer {chave}"},
            )
    except httpx.HTTPError:
        return _porque(0)
    return "" if r.status_code == 200 else _porque(r.status_code)
