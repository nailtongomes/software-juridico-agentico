"""Texto antigo guardado comprimido (R-459).

Publicação já tratada, de mais de seis meses e comprida, fica na nota só com o começo; o inteiro vai
comprimido para uma tabela ao lado, e volta sozinho para quem abre, exporta ou muda a nota. Nada se
perde e a busca continua achando pelo texto todo.
"""

import json
import sqlite3
import zlib
from datetime import timedelta
from pathlib import Path
from typing import Any

from prumo import db
from prumo.relogio import hoje

DIAS, LETRAS, FICA = 180, 2_000, 600
POR_NOITE = 2_000
AVISO = "\n[… o texto inteiro aparece ao abrir a publicação]"


def comprimir(banco: Path) -> int:
    """Uma leva por noite. Devolve quantas."""
    antes = (hoje() - timedelta(days=DIAS)).isoformat()
    with db.transacao(banco) as con:
        velhas = con.execute(
            "SELECT id, campos_json FROM nota WHERE tipo = 'publicacao' "
            "AND json_extract(campos_json, '$.destino') != 'nova' "
            "AND json_extract(campos_json, '$.data') < ? "
            "AND length(json_extract(campos_json, '$.teor')) > ? "
            "AND id NOT IN (SELECT nota_id FROM texto_guardado) LIMIT ?",
            (antes, LETRAS, POR_NOITE),
        ).fetchall()
        for x in velhas:
            c = json.loads(x["campos_json"])
            con.execute(
                "INSERT INTO texto_guardado VALUES (?, ?)",
                (x["id"], zlib.compress(c["teor"].encode(), 9)),
            )
            c["teor"] = c["teor"][:FICA] + AVISO
            con.execute(
                "UPDATE nota SET campos_json = ? WHERE id = ?",
                (json.dumps(c, ensure_ascii=False), x["id"]),
            )
    return len(velhas)


def inteiro(con: sqlite3.Connection, nota_id: str, campos: dict[str, Any]) -> dict[str, Any]:
    """Os campos com o texto todo, se ele estava comprimido."""
    if not str(campos.get("teor") or "").endswith(AVISO):
        return campos
    x = con.execute("SELECT inteiro FROM texto_guardado WHERE nota_id = ?", (nota_id,)).fetchone()
    return {**campos, "teor": zlib.decompress(x["inteiro"]).decode()} if x else campos


def devolver(con: sqlite3.Connection, nota_id: str = "") -> None:
    """De volta para a nota: de uma só, ao mudá-la, ou de todas, no pacote que a pessoa leva."""
    for x in con.execute(
        "SELECT n.id, n.campos_json FROM texto_guardado t JOIN nota n ON n.id = t.nota_id "
        "WHERE :id IN ('', n.id)",
        {"id": nota_id},
    ).fetchall():
        campos = inteiro(con, x["id"], json.loads(x["campos_json"]))
        con.execute(
            "UPDATE nota SET campos_json = ? WHERE id = ?",
            (json.dumps(campos, ensure_ascii=False), x["id"]),
        )
        con.execute("DELETE FROM texto_guardado WHERE nota_id = ?", (x["id"],))
