"""Evidências das buscas do mesmo ato. Consultar somente depois da autorização da nota."""

import hashlib
import json
import sqlite3

from prumo.relogio import agora


def assinatura(dia: str, tribunal: str, texto: str) -> str:
    return hashlib.sha256(f"{dia}\n{tribunal}\n{texto}".encode()).hexdigest()


def registrar(con: sqlite3.Connection, codigo: str, vias: list[str], conteudo: str | None) -> None:
    con.execute(
        "UPDATE publicacao_externa SET conteudo=? WHERE codigo=? AND conteudo IS NULL",
        (conteudo, codigo),
    )
    con.executemany(
        "INSERT OR IGNORE INTO origem_djen VALUES(?,?,?)", [(codigo, via, agora()) for via in vias]
    )


def da_nota(con: sqlite3.Connection, nota: str) -> list[dict[str, str]]:
    return [
        dict(x)
        for x in con.execute(
            """SELECT o.codigo,o.via,o.quando FROM publicacao_externa e
           JOIN origem_djen o ON o.codigo=e.codigo WHERE e.nota_id=?
           ORDER BY o.quando,o.codigo,o.via""",
            (nota,),
        )
    ]


def conhecida(con: sqlite3.Connection, codigo: str, vias: list[str], conteudo: str) -> bool:
    """A releitura mais comum não precisa de uma transação de escrita."""
    gravadas = con.execute(
        "SELECT o.via FROM publicacao_externa e JOIN origem_djen o ON o.codigo=e.codigo "
        "WHERE e.codigo=? AND e.conteudo=?",
        (codigo, conteudo),
    )
    return set(vias).issubset({x["via"] for x in gravadas})


def preencher(con: sqlite3.Connection, notas: dict) -> None:
    """Uma consulta para toda a mesa, limitada às publicações que a pessoa vê."""
    ids = [i for i, n in notas.items() if n["tipo"] == "publicacao"]
    if not ids:
        return
    for x in con.execute(
        """SELECT e.nota_id,o.codigo,o.via,o.quando FROM publicacao_externa e
           JOIN origem_djen o ON o.codigo=e.codigo
           WHERE e.nota_id IN (SELECT value FROM json_each(?))
           ORDER BY o.quando,o.codigo,o.via""",
        (json.dumps(ids),),
    ):
        notas[x["nota_id"]]["origens_djen"].append(
            dict(codigo=x["codigo"], via=x["via"], quando=x["quando"])
        )
