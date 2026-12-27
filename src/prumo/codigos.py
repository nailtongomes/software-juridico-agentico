"""Código curto de caso e de possível cliente (CASO-104, LEAD-22), para o assunto do e-mail.

O id da nota é da máquina. Este é para gente: cabe no assunto, se dita por telefone e nunca muda
de dono, nem quando dois casos repetidos viram um (R-216).
"""

import json
import re
import sqlite3

TIPOS = ("caso", "lead")
_CODIGO = re.compile(r"(?<![a-z0-9])(caso|lead)\s?[-–—_#]?\s?0*(\d{1,7})(?![\d])", re.I)
_INTEIRO = re.compile(r"(caso|lead)[-–— ]?0*(\d{1,7})", re.I)


def criar(con: sqlite3.Connection, tipo: str, nota_id: str) -> None:
    if tipo in TIPOS:
        con.execute(
            "INSERT INTO codigo_curto (tipo, numero, nota_id) SELECT :tipo, "
            "coalesce(max(numero), 0) + 1, :id FROM codigo_curto WHERE tipo = :tipo",
            {"tipo": tipo, "id": nota_id},
        )


def de(con: sqlite3.Connection, nota_id: str) -> str | None:
    x = con.execute(
        "SELECT tipo, numero FROM codigo_curto WHERE nota_id = ?", (nota_id,)
    ).fetchone()
    return f"{x['tipo'].upper()}-{x['numero']}" if x else None


def _nota(con: sqlite3.Connection, tipo: str, numero: int) -> str | None:
    """A nota do código. O caso que foi juntado a outro responde pelo que ficou."""
    x = con.execute(
        "SELECT n.id, n.arquivada FROM codigo_curto c JOIN nota n ON n.id = c.nota_id "
        "WHERE c.tipo = ? AND c.numero = ?",
        (tipo, numero),
    ).fetchone()
    vistos: set[str] = set()
    while x and x["arquivada"] and x["id"] not in vistos:
        vistos.add(x["id"])
        fim = con.execute(
            "SELECT depois_json FROM evento WHERE nota_id = ? AND acao = 'arquivou' "
            "ORDER BY id DESC LIMIT 1",
            (x["id"],),
        ).fetchone()
        outro = json.loads(fim["depois_json"] or "{}").get("junto_com") if fim else None
        x = con.execute("SELECT id, arquivada FROM nota WHERE id = ?", (outro,)).fetchone()
    return x["id"] if x and not x["arquivada"] else None


def nota_de(con: sqlite3.Connection, codigo: str) -> str | None:
    """Só o código, inteiro: "CASO-104", "caso 104"."""
    m = _INTEIRO.fullmatch(codigo.strip())
    return _nota(con, m[1].lower(), int(m[2])) if m else None


def no_texto(con: sqlite3.Connection, texto: str) -> tuple[list[str], list[str]]:
    """(notas dos códigos citados, códigos citados que não existem)."""
    notas, perdidos = [], []
    for m in _CODIGO.finditer(texto or ""):
        achada = _nota(con, m[1].lower(), int(m[2]))
        if achada:
            notas.append(achada)
        else:
            perdidos.append(f"{m[1].upper()}-{int(m[2])}")
    return list(dict.fromkeys(notas)), list(dict.fromkeys(perdidos))
