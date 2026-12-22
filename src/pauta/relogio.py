"""Hora num lugar só. `agora()` em UTC para registros; `hoje()` no fuso do escritório.

PAUTA_HOJE (AAAA-MM-DD) fixa o dia, para demonstrações e capturas de tela reproduzíveis.
"""

import os
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo


def agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def local(quando: str, fuso: str = "America/Sao_Paulo") -> str:
    """Registro em UTC → 'AAAA-MM-DDTHH:MM' no fuso do escritório, para mostrar a pessoas."""
    return datetime.fromisoformat(quando).astimezone(ZoneInfo(fuso)).strftime("%Y-%m-%dT%H:%M")


def hoje(fuso: str = "America/Sao_Paulo") -> date:
    fixo = os.environ.get("PAUTA_HOJE")
    if fixo:
        return date.fromisoformat(fixo)
    return datetime.now(ZoneInfo(fuso)).date()


def uteis_antes(data: date, n: int) -> date:
    """`n` dias úteis antes (sem feriados: a tabela entra com a contagem de prazo, R-07)."""
    while n:
        data -= timedelta(days=1)
        n -= data.weekday() < 5
    return data


DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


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
