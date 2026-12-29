"""O escritório do teste cego lê um diário inventado, e nunca o de verdade (R-479).

A marca fica na pasta do escritório, escrita só na criação dele. Com ela, toda consulta ao CNJ
responde aqui mesmo, no formato do CNJ: o primeiro dia inteiro se testa em produção, sem procurar
a OAB de ninguém.
"""

import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from prumo import db, sorteio

FICHA = "ensaio.json"


def marcar(banco: Path, codigo: str, n: int, semente: str, desde: date) -> None:
    ficha = {"codigo": codigo, "n": n, "semente": semente, "desde": desde.isoformat()}
    (banco.parent / FICHA).write_text(json.dumps(ficha), "utf-8")


def ficha(banco: Path) -> dict[str, Any]:
    """Vazio: é um escritório de verdade. O código tem de ser o do banco: trocaram a pasta, a marca
    não vale."""
    try:
        dela = json.loads((Path(banco).parent / FICHA).read_text("utf-8"))
        n, codigo = int(dela["n"]), dela["codigo"]
        dela["desde"] = date.fromisoformat(dela["desde"])
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    with db.leitura(banco) as con:
        x = con.execute("SELECT codigo FROM casa").fetchone()
    return {**dela, "n": n} if x and x["codigo"] == codigo else {}


def de(banco: Path) -> httpx.BaseTransport | None:
    if not (dela := ficha(banco)):
        return None
    return httpx.MockTransport(lambda pedido: _responder(dela, pedido))


def _responder(dela: dict[str, Any], pedido: httpx.Request) -> httpx.Response:
    if "/caderno/" in pedido.url.path:
        return httpx.Response(404, json={"message": "não há"})
    q = pedido.url.params
    oab = (q.get("numeroOab"), q.get("ufOab"))
    de_, ate = q.get("dataDisponibilizacaoInicio", ""), q.get("dataDisponibilizacaoFim", "9999")
    achados = [
        {k: v for k, v in x.items() if not k.startswith("_")}
        for x in sorteio.publicacoes(dela["semente"], dela["desde"])
        if de_ <= x["data_disponibilizacao"] <= ate
        and oab
        in {
            (a["advogado"]["numero_oab"], a["advogado"]["uf_oab"])
            for a in x["destinatarioadvogados"]
        }
    ]
    pular = (int(q.get("pagina", 1)) - 1) * int(q.get("itensPorPagina", 100))
    return httpx.Response(
        200, json={"status": "success", "count": len(achados), "items": achados[pular:]}
    )
