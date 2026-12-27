"""Está de pé e atendendo? (R-416)

`/saude` olha o que importa, em vez de só responder. E o servidor que travou se reinicia: o Docker
marca o contêiner como doente, mas não faz nada por ele. Para isso ele precisa morrer.
"""

import faulthandler
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from temis import __version__, db
from temis.erros import ErroTemis

PARADA = 3 * 3600  # segundos sem uma rotina terminar um passo: não é demora, é defeito
A_CADA, SEGUIDAS, PACIENCIA = 30, 4, 20  # quatro perguntas de 20 s sem resposta, em dois minutos
POUCO = 500 * db.MB

_batidas: dict[str, float] = {}


def bater(rotina: str) -> None:
    """A rotina diz que terminou um passo."""
    _batidas[rotina] = time.monotonic()


def paradas() -> list[str]:
    agora = time.monotonic()
    return sorted(r for r, quando in list(_batidas.items()) if agora - quando > PARADA)


def pouco_disco(banco: Path) -> bool:
    """Ainda grava, e está na hora de alguém abrir espaço."""
    tamanho = banco.stat().st_size if banco.is_file() else 0
    return db.livre(banco) < max(POUCO, 5 * tamanho)


def saude(banco: Path) -> tuple[int, dict[str, Any]]:
    """200: atende. 503: não atende, e diz a parte. É público: sem nome, código nem número."""
    parou, atencao = [], []
    try:
        with db.leitura(banco) as con:
            con.execute("SELECT 1 FROM pessoa LIMIT 1").fetchone()
    except (sqlite3.Error, OSError, ErroTemis):
        parou.append("banco")
    if db.falta_disco(banco):
        parou.append("disco")
    elif pouco_disco(banco):
        atencao.append("disco")
    if paradas():
        parou.append("rotinas")
    if any(x != banco for x in db.com_defeito()):  # o de um escritório não derruba os outros
        atencao.append("escritorio")
    r: dict[str, Any] = {"situacao": "ok", "versao": __version__}
    if parou or atencao:
        r = {**r, "situacao": "parado" if parou else "atencao", "partes": [*parou, *atencao]}
    return (503 if parou else 200), r


def _responde(porta: int) -> bool:
    """Qualquer resposta serve, até recusa: só o silêncio é travamento."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/saude", timeout=PACIENCIA):
            return True
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False


class Sentinela:
    """Só onde alguém reinicia o processo (`TEMIS_REINICIAR`, que a imagem já liga)."""

    def __init__(
        self,
        responde: Callable[[], bool],
        morrer: Callable[[], None],
        dizer: Callable[[str], None] = print,
    ) -> None:
        self.responde, self.morrer, self.dizer = responde, morrer, dizer
        self.subiu, self.caladas = False, 0

    def passo(self) -> None:
        if self.responde():
            self.subiu, self.caladas = True, 0
        elif self.subiu:  # ainda subindo não é travado: atualizar um banco grande demora
            self.caladas += 1
        motivo = ""
        if self.caladas >= SEGUIDAS:
            motivo = "o servidor parou de responder"
        elif quais := paradas():
            motivo = f"a rotina parou ({', '.join(quais)})"
        if motivo:
            self.dizer(f"{motivo}: reiniciando. Onde cada parte estava:")
            faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
            self.morrer()


def vigiar(porta: int, dizer: Callable[[str], None]) -> None:
    def olhar() -> None:
        s = Sentinela(lambda: _responde(porta), lambda: os._exit(70), dizer)
        while True:
            time.sleep(A_CADA)
            s.passo()

    threading.Thread(target=olhar, daemon=True, name="sentinela").start()
