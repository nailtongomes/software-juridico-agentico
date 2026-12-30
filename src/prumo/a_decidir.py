"""Tudo o que espera decisão, numa lista só (R-284, R-286).

As perguntas que alguém registrou, o que o próprio sistema marcou como duvidoso ou falhou, e os
pedidos a quem faz o Prumo. O que o sistema marca não é copiado: some quando se resolve na origem.
"""

from pathlib import Path
from typing import Any

from prumo import (
    assentos,
    chamados,
    chegou,
    convites,
    db,
    distribuicao,
    espera,
    painel,
    pendencias,
    recados,
)
from prumo.acesso import Ator, exigir_decisao
from prumo.erros import Invalido
from prumo.pessoas import normalizar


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
        propostos = (
            [x for x in assentos.ajustes(con) if x["situacao"] == "proposto"]
            if ator.papel == "socio"
            else []
        )
        sem_dono, advogados = distribuicao.fila(con, ator), distribuicao.advogados(con)
        esperas, novos = espera.abertas(con, ator), recados.novos(con, ator)
    return {
        "esperas": esperas,
        "recados": novos,
        "minhas": [x for x in abertas if x["minha"]],
        "de_outros": [x for x in abertas if not x["minha"]],
        "duvidas": duvidas,
        "distribuir": sem_dono,
        "advogados": advogados,
        "ajustes": propostos,
        "falhas": falhas,
        "decididas": decididas,
        "ao_prumo": [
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


def responder(
    banco: Path, ator: Ator, ident: str, resposta: str, por_onde: str = "", **casa: Any
) -> dict[str, Any]:
    """A pendência, o pedido ao Prumo e a mudança que está contando se respondem do mesmo jeito.
    `por_onde`: o link da tela em que a pessoa está."""
    if ident.startswith("cha"):
        return chamados.responder(banco, ator, ident, resposta, **casa)
    if ident.startswith("esp"):
        return espera.responder(banco, ator, ident, resposta)
    if ident.startswith("rec"):
        return _do_recado(banco, ator, ident, resposta, por_onde)
    if ident.startswith("aju") or ident in assentos.ASSENTOS:
        return assentos.responder(banco, ator, ident, resposta)
    if ident.startswith(("cli_", "caso_")):
        return distribuicao.distribuir(banco, ator, ident, resposta)
    return pendencias.resolver(banco, ator, ident, resposta)


def _do_recado(banco: Path, ator: Ator, ident: str, resposta: str, por_onde: str) -> dict[str, Any]:
    exigir_decisao(ator)
    dito = normalizar(resposta or "")
    if dito.startswith("nao"):
        return convites.nao_fui_eu(banco, ator, ident, por_onde)
    if not dito.startswith(("sim", "fui", "ok", "vi", "certo", "visto")):
        raise Invalido("Responda “sim” ou “não fui eu”.", "Pergunte à pessoa.", regra="R-390")
    with db.transacao(banco) as con:
        recados.vistos(con, ator, ident)
    return {"id": ident, "mensagem": "Certo: anotado que você viu."}
