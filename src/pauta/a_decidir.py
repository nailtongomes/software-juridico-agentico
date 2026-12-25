"""Tudo o que espera decisão, numa lista só (R-284, R-286).

As perguntas que alguém registrou, o que o próprio sistema marcou como duvidoso ou falhou, e os
pedidos a quem faz o Pauta. O que o sistema marca não é copiado: some quando se resolve na origem.
"""

from pathlib import Path
from typing import Any

from pauta import chamados, chegou, db, painel, pendencias
from pauta.acesso import Ator


def ver(banco: Path, ator: Ator, **casa: Any) -> dict[str, Any]:
    """`casa`: para onde vão os pedidos. Com ele, o rascunho vem com o texto exato que sairia."""
    with db.leitura(banco) as con:
        abertas = pendencias.abertas(con, ator)
        duvidas = [
            {"id": x["id"], "caso": x["caso"], "texto": x["texto"], "duvida": d}
            for x in chegou.pendentes(con, ator)
            if x["meu"] and (d := _duvida(x))
        ]
        falhas = painel.alertas(con, ator) if ator.papel in painel.PAPEIS else []
        decididas = pendencias.decididas(con, ator)
    return {
        "minhas": [x for x in abertas if x["minha"]],
        "de_outros": [x for x in abertas if not x["minha"]],
        "duvidas": duvidas,
        "falhas": falhas,
        "decididas": decididas,
        "ao_pauta": [
            {
                **x,
                "no_que_deu": chamados.situacao(x),
                "rascunho": _rascunho(ator, x, casa) if casa else None,
            }
            for x in chamados.listar(banco, ator)
        ],
        "so_prepara": ator.sozinha,
    }


def _rascunho(ator: Ator, x: dict[str, Any], casa: dict[str, Any]) -> dict[str, str] | None:
    if x["enviado_em"] or x["pessoa_id"] != ator.pessoa_id:
        return None
    return chamados.como_sai(ator, x["tipo"], x["titulo"], x["texto"], **casa)


def _duvida(x: dict[str, Any]) -> str:
    if x["outras"]:
        return f"serve a {len(x['outras'])} publicações iguais: de qual é?"
    if x["possivel_igual"]:
        return "parece repetida: é a mesma?"
    if x["conferir"]:
        return str(x["conferir"])
    if x["tipo"] == "publicacao" and not x["caso_id"]:
        return "não sei de que caso é"
    return ""


def responder(banco: Path, ator: Ator, ident: str, resposta: str, **casa: Any) -> dict[str, Any]:
    """A pendência e o pedido ao Pauta se respondem do mesmo jeito."""
    if ident.startswith("cha"):
        return chamados.responder(banco, ator, ident, resposta, **casa)
    return pendencias.resolver(banco, ator, ident, resposta)
