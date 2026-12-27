"""Toda chave de acesso nasce aqui: link, token, convite e código (R-289).

Num endereço de vários escritórios, a chave leva na frente o código de um deles, só para o servidor
saber qual banco abrir. O código não dá acesso a nada: quem confere a chave é o banco.
"""

import re
import secrets
import sqlite3

LETRAS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O e 1/I: a pessoa vai digitar
TAMANHO, SORTEADAS = 4, 10
CODIGO = re.compile(rf"[a-hj-np-z2-9]{{{TAMANHO}}}")
NA_FRENTE = re.compile(rf"(?:temis_|porta_)?({CODIGO.pattern})\.")


def _sortear(quantas: int) -> str:
    return "".join(secrets.choice(LETRAS) for _ in range(quantas))


def novo_escritorio() -> str:
    """Sorteado, e não tirado do nome: o link de um cliente não conta quem é o escritório."""
    return _sortear(TAMANHO).lower()


def para_assinar() -> bytes:
    """Segredo só deste processo: some quando o servidor reinicia."""
    return secrets.token_bytes(32)


def do_banco(con: sqlite3.Connection) -> str:
    """O código deste escritório; vazio, quando o servidor é só dele."""
    x = con.execute("SELECT codigo FROM casa").fetchone()
    return x["codigo"] if x else ""


def nova(con: sqlite3.Connection, antes: str = "", bytes_: int = 24) -> str:
    codigo = do_banco(con)
    return f"{antes}{codigo}{'.' if codigo else ''}{secrets.token_urlsafe(bytes_)}"


def novo_perfil() -> str:
    """O link público de um perfil não leva o código do escritório: não dá acesso a ele, e quem o
    recebe não precisa saber de onde é (R-428)."""
    return secrets.token_urlsafe(9)


def comeco(chave: str) -> str:
    """O pedaço que se guarda e se mostra, para reconhecer a chave sem tê-la."""
    antes = "temis_" if chave.startswith("temis_") else ""
    return antes + chave.removeprefix(antes).split(".")[-1][: 6 if antes else 8]


def novo_codigo(con: sqlite3.Connection) -> str:
    """O que a pessoa digita ao conectar a IA: ABCDE-FGHJK, ou K7PM-ABCDE-FGHJK."""
    casa, sorteio = do_banco(con).upper(), _sortear(SORTEADAS)
    return "-".join(x for x in (casa, sorteio[:5], sorteio[5:]) if x)


def limpar(codigo: str) -> str:
    return "".join(c for c in codigo.upper() if c in LETRAS)


def escritorio(chave: str) -> str:
    """De qual escritório a chave diz ser."""
    x = NA_FRENTE.match(chave)
    return x[1] if x else ""


def escritorio_do_codigo(codigo: str) -> str:
    limpo = limpar(codigo)
    return limpo[:TAMANHO].lower() if len(limpo) == TAMANHO + SORTEADAS else ""
