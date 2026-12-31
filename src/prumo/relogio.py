"""Hora num lugar só. `agora()` em UTC para registros; `hoje()` no fuso do escritório.

PRUMO_HOJE (AAAA-MM-DD) fixa o dia, para demonstrações e capturas de tela reproduzíveis.
"""

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")


_OUTRO_DIA: ContextVar[date | None] = ContextVar("outro_dia", default=None)


@contextmanager
def registrando_em(dia: date) -> Iterator[None]:
    """Só para a demonstração e os testes: o que se grava aqui dentro sai com a data de `dia`."""
    antes = _OUTRO_DIA.set(dia)
    try:
        yield
    finally:
        _OUTRO_DIA.reset(antes)


def agora() -> str:
    momento = datetime.now(UTC)
    if outro := _OUTRO_DIA.get():
        return datetime.combine(outro, time(15), FUSO).astimezone(UTC).isoformat(timespec="seconds")
    if fixo := os.environ.get("PRUMO_HOJE"):  # mesmo dia fixo, com a hora de verdade
        aqui = datetime.now(ZoneInfo("America/Sao_Paulo"))
        momento = datetime.combine(date.fromisoformat(fixo), aqui.timetz()).astimezone(UTC)
    return momento.isoformat(timespec="seconds")


def local(quando: str, fuso: str = "America/Sao_Paulo") -> str:
    """Registro em UTC → 'AAAA-MM-DDTHH:MM' no fuso do escritório, para mostrar a pessoas."""
    return datetime.fromisoformat(quando).astimezone(ZoneInfo(fuso)).strftime("%Y-%m-%dT%H:%M")


def comeco_do_dia(dia: date) -> str:
    """O começo do dia do escritório, como os registros guardam."""
    return datetime.combine(dia, time(), FUSO).astimezone(UTC).isoformat(timespec="seconds")


_BR = re.compile(r"(\d\d?)/(\d\d?)/(\d{4})(?:\D{1,5}(\d\d?)(?::|h)(\d\d)?(?::\d\d)?)?")


def do_brasil(texto: str) -> str:
    """'10/02/2027' e '10/02/2027 às 15h' no formato do sistema. O resto volta como veio."""
    m = _BR.fullmatch(texto.strip())
    if not m:
        return texto
    dia, mes, ano, hora, minuto = m.groups()
    return f"{ano}-{mes:0>2}-{dia:0>2}" + (f"T{hora:0>2}:{minuto or '00'}" if hora else "")


def data_hora(texto: str) -> str:
    """Do jeito que vier (com espaço, segundos, fuso ou DD/MM/AAAA) para AAAA-MM-DDTHH:MM, na hora
    daqui: a agenda inteira lê este formato. Só o dia continua só o dia."""
    texto = do_brasil(texto.strip())
    d = datetime.fromisoformat(texto)
    if len(texto) <= 10 and not (d.hour or d.minute):
        return d.date().isoformat()
    if d.tzinfo:
        d = d.astimezone(FUSO).replace(tzinfo=None)
    return d.isoformat(timespec="minutes")


def hoje(fuso: str = "America/Sao_Paulo") -> date:
    fixo = os.environ.get("PRUMO_HOJE")
    if fixo:
        return date.fromisoformat(fixo)
    return datetime.now(ZoneInfo(fuso)).date()


MESES = (
    *("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro"),
    *("outubro", "novembro", "dezembro"),
)
DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


def dizer_passado(data: str) -> str:
    """O dia em que algo aconteceu: 'hoje', 'ontem', 'em 12/03'."""
    d = date.fromisoformat(data[:10])
    return {0: "hoje", 1: "ontem"}.get((hoje() - d).days, f"em {d.day:02d}/{d.month:02d}")


def dizer_dia(data: str | None) -> str:
    """Data como se fala: 'hoje', 'amanhã', 'venceu ontem', 'quinta, 12/03'."""
    if not data:
        return "sem data"
    d = date.fromisoformat(data[:10])
    falta = (d - hoje()).days
    if falta == 0:
        return "hoje"
    if falta == 1:
        return "amanhã"
    if falta == -1:
        return "venceu ontem"
    if falta < 0:
        return f"venceu há {-falta} dias"
    return f"{DIAS[d.weekday()]}, {d.day:02d}/{d.month:02d}"


def minutos_decorridos(inicio: str, fim: str) -> int:
    """Tempo corrido entre dois registros UTC, em minutos completos."""
    intervalo = datetime.fromisoformat(fim) - datetime.fromisoformat(inicio)
    return max(0, int(intervalo.total_seconds() // 60))
