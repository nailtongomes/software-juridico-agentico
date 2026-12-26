"""Hora num lugar só. `agora()` em UTC para registros; `hoje()` no fuso do escritório.

PAUTA_HOJE (AAAA-MM-DD) fixa o dia, para demonstrações e capturas de tela reproduzíveis.
"""

import os
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")


def agora() -> str:
    momento = datetime.now(UTC)
    if fixo := os.environ.get("PAUTA_HOJE"):  # mesmo dia fixo, com a hora de verdade
        aqui = datetime.now(ZoneInfo("America/Sao_Paulo"))
        momento = datetime.combine(date.fromisoformat(fixo), aqui.timetz()).astimezone(UTC)
    return momento.isoformat(timespec="seconds")


def local(quando: str, fuso: str = "America/Sao_Paulo") -> str:
    """Registro em UTC → 'AAAA-MM-DDTHH:MM' no fuso do escritório, para mostrar a pessoas."""
    return datetime.fromisoformat(quando).astimezone(ZoneInfo(fuso)).strftime("%Y-%m-%dT%H:%M")


def data_hora(texto: str) -> str:
    """Do jeito que vier (com espaço, segundos ou fuso) para AAAA-MM-DDTHH:MM, na hora daqui: a
    agenda inteira lê este formato. Só o dia continua só o dia."""
    d = datetime.fromisoformat(texto.strip())
    if len(texto.strip()) <= 10 and not (d.hour or d.minute):
        return d.date().isoformat()
    if d.tzinfo:
        d = d.astimezone(FUSO).replace(tzinfo=None)
    return d.isoformat(timespec="minutes")


def hoje(fuso: str = "America/Sao_Paulo") -> date:
    fixo = os.environ.get("PAUTA_HOJE")
    if fixo:
        return date.fromisoformat(fixo)
    return datetime.now(ZoneInfo(fuso)).date()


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
