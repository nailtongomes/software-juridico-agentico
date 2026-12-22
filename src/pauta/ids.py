"""Ids curtos e legíveis, com prefixo por tipo (ex.: caso_7f3a9c21)."""

import secrets


def novo_id(prefixo: str) -> str:
    return f"{prefixo}_{secrets.token_hex(4)}"
