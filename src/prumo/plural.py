"""Contagem com concordância: "1 processo", "2 processos" (R-487)."""


def conta(n: int, um: str, varios: str = "") -> str:
    return f"{n} {um if n == 1 else varios or f'{um}s'}"
