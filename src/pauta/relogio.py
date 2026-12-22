"""Hora num lugar só. `agora()` em UTC para registros; `hoje()` no fuso do escritório.

PAUTA_HOJE (AAAA-MM-DD) fixa o dia, para demonstrações e capturas de tela reproduzíveis.
"""

import os
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo


def agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def hoje(fuso: str = "America/Sao_Paulo") -> date:
    fixo = os.environ.get("PAUTA_HOJE")
    if fixo:
        return date.fromisoformat(fixo)
    return datetime.now(ZoneInfo(fuso)).date()
