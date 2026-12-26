"""Os nomes de cliente que o radar procura no diário (R-330)."""

import json
import re
import sqlite3
from collections import defaultdict
from typing import Any

from pauta import pessoas
from pauta.erros import Invalido

CHAVE = "radar "  # em `diario_fonte`, ao lado de "OAB RN 1234" e "caderno TJRN"
MINIMO = 6  # letras de um nome que se procura
MAX_NOMES = 100  # cada um é ao menos uma consulta por dia, com um segundo entre elas
DIAS_POR_VEZ = 7
MAX_ITENS = 1_000  # publicações por nome, por leitura: mais que isso, o nome é comum demais
_FIRMA = {"ltda", "sa", "me", "epp", "eireli", "cia", "slu"}


def palavras(nome: str) -> list[str]:
    return re.findall(r"\w+", re.sub(r"\bs\W{0,2}a\b\.?", "sa", pessoas.normalizar(nome)))


def nome_de_busca(nome: str) -> str:
    """Sem acento e sem "LTDA", "S.A.", "ME": o tribunal escreve cada vez de um jeito."""
    p = palavras(nome)
    while p and p[-1] in _FIRMA:
        p.pop()
    return " ".join(p).upper()


def aparece(busca: str, nome_da_parte: str) -> bool:
    return f" {busca.lower()} " in f" {' '.join(palavras(nome_da_parte))} "


def conferir(
    con: sqlite3.Connection, campos: dict[str, Any], antigos: dict[str, Any] | None
) -> None:
    nomes = campos.get("radar") or []
    novos = [n for n in nomes if n not in ((antigos or {}).get("radar") or [])]
    for nome in novos:
        if len(nome_de_busca(nome).replace(" ", "")) < MINIMO:
            raise Invalido(
                f"“{nome}” é curto demais para procurar no diário.",
                "Use a razão social ou o nome completo: nome curto acha processo dos outros.",
                regra="R-330",
            )
    ja = todos(con)
    if novos and len({*ja, *map(nome_de_busca, novos)}) > MAX_NOMES:
        raise Invalido(
            f"O radar procura até {MAX_NOMES} nomes, e já há {len(ja)}.",
            "Tire do `radar` os clientes que raramente são processados.",
            regra="R-330",
        )


def todos(con: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    """Cada nome procurado e de que cliente ele é. Dois clientes podem ter o mesmo nome."""
    r: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for x in con.execute(
        "SELECT id, campos_json FROM nota WHERE tipo = 'cliente' AND arquivada = 0 "
        "AND visibilidade = 'escritorio' AND json_array_length(campos_json, '$.radar') > 0 "
        "ORDER BY rowid"
    ):
        c = json.loads(x["campos_json"])
        for nome in dict.fromkeys(map(nome_de_busca, c["radar"])):
            r[nome].append({"id": x["id"], "nome": c["nome"]})
    return dict(r)
