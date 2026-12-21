"""Hora em UTC, num lugar só (os testes podem trocar)."""

from datetime import UTC, datetime


def agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
