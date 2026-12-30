"""O painel da conversa e a tela "Mais": números, o que parou e as listas fixas (R-222).

A lista do dia (`dia.py`) é igual para todos e não se arruma. O que muda de pessoa para pessoa é
só o que ela pediu para deixar à mão: listas fixas, que são filtros conferidos. A IA escolhe entre
filtros; nunca escreve código de tela.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any

from prumo import consultas, db, mesa, painel, revisao
from prumo.acesso import Ator, exigir_decisao
from prumo.consultas import EU, VENCIDOS
from prumo.erros import ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.pessoas import normalizar
from prumo.relogio import agora

NO_BLOCO = 5  # a lista fixa mostra o começo e diz quantos são; a inteira abre à parte
MAX_FIXADAS = 8
PESSOAS = ("socio", "controladoria", "advogado", "secretaria", "estagiario")
_DO_ESCRITORIO = [
    ("Prazos até 7 dias, com os vencidos", {"tipo": "prazo", "quando": 7}),
    ("Prazos vencidos", {"tipo": "prazo", "quando": VENCIDOS}),
    ("Publicações sem destino", {"tipo": "publicacao"}),
]
NUMEROS: dict[str, list[tuple[str, dict[str, Any]]]] = {
    "socio": [
        *_DO_ESCRITORIO,
    ],
    "controladoria": [
        *_DO_ESCRITORIO,
        ("Prazos internos atrasados", {"tipo": "tarefa", "quando": VENCIDOS}),
    ],
    "advogado": [
        ("Seus prazos em aberto", {"tipo": "prazo", "quem": EU}),
        ("Seus prazos internos em aberto", {"tipo": "tarefa", "quem": EU}),
        ("Seus casos ativos", {"tipo": "caso", "quem": EU}),
    ],
    "secretaria": [
        ("Compromissos até 7 dias", {"tipo": "compromisso", "quando": 7}),
        ("Seus prazos internos em aberto", {"tipo": "tarefa", "quem": EU}),
    ],
}
MUDANCAS = ("fixar", "tirar", "ajustar", "padrao")


def _exigir_pessoa(ator: Ator) -> None:
    if ator.papel not in PESSOAS:
        raise SemPermissao("O painel é de pessoa.", "O seu trabalho está em `onde_estamos`.")


def _guardado(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    """As listas fixas da pessoa: {chave: {titulo, filtro}}."""
    x = con.execute("SELECT ajuste FROM painel WHERE pessoa_id = ?", (ator.pessoa_id,)).fetchone()
    return (json.loads(x["ajuste"]) if x else {}).get("consultas") or {}


def _lista(con: sqlite3.Connection, ator: Ator, filtro: dict[str, Any]) -> dict[str, Any]:
    """Os primeiros itens, ou o motivo de não dar mais para mostrar: nunca some calado."""
    try:
        f = consultas.conferir(con, ator, filtro)
    except ErroPrumo as erro:
        return {"erro": erro.mensagem, "itens": [], "total": 0, "filtro": filtro, "dito": ""}
    r = consultas.rodar(con, ator, f, por_pagina=NO_BLOCO)
    dito = consultas.dizer(con, ator, f)
    return {"itens": r["itens"], "total": r["total"], "filtro": f, "dito": dito, "erro": ""}


def fixadas(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """As que um sócio fixou para o perfil inteiro (R-526) e, depois, as da pessoa."""
    da_casa = mesa.listas_do_perfil(con, mesa.perfil_de(ator))
    return [
        {"nome": c["titulo"], "lista": _lista(con, ator, c["filtro"]), "da_casa": casa}
        for listas, casa in ((da_casa, True), (_guardado(con, ator).values(), False))
        for c in listas
    ]


def ver(banco: Path, ator: Ator) -> dict[str, Any]:
    """O que não é do dia: os números, as listas fixas e, para quem cuida, o escritório."""
    _exigir_pessoa(ator)
    with db.leitura(banco) as con:
        return {
            "dias_revisao": revisao.dias(con, ator) if ator.papel in revisao.PAPEIS else None,
            "numeros": [
                {"nome": nome, "filtro": f, "valor": consultas.contar(con, ator, f)}
                for nome, f in NUMEROS.get(ator.papel, NUMEROS["advogado"])
            ],
            "fixadas": fixadas(con, ator),
            "escritorio": painel.ver(banco, ator) if ator.papel in painel.PAPEIS else None,
            "telas": mesa.dizer_ajustes(con) if ator.papel == "socio" else [],
        }


# ---------------------------------------------------------------- mudar


def _achar(g: dict[str, Any], dito: Any) -> str:
    """A lista pelo título que a pessoa usa, ou um pedaço dele."""
    alvo = normalizar(str(dito))
    nomes = {k: normalizar(c["titulo"]) for k, c in g.items()}
    certos = [k for k, n in nomes.items() if alvo == n]
    achados = certos or [k for k, n in nomes.items() if alvo and alvo in n]
    if len(achados) != 1:
        ha = "; ".join(c["titulo"] for c in g.values()) or "nenhuma ainda"
        raise NaoEncontrado(
            f"{'Mais de uma lista' if achados else 'Nenhuma lista'} fixa se chama "
            f"'{str(dito)[:60]}'.",
            f"Listas fixas desta pessoa: {ha}. A lista do dia é igual para todos: ela não se "
            "arruma, e nada sai dela.",
            regra="R-224",
        )
    return achados[0]


def _varios(valor: Any) -> list[Any]:
    return valor if isinstance(valor, list) else [valor]


def _fixar(con: sqlite3.Connection, ator: Ator, g: dict[str, Any], pedido: Any) -> str:
    if not isinstance(pedido, dict):
        raise Invalido(
            "Para fixar, diga o que procurar.",
            'Ex.: {"titulo": "Internos parados", "tipo": "prazo interno", "parado_ha": 7}.',
            regra="R-223",
        )
    filtro = consultas.conferir(con, ator, {k: v for k, v in pedido.items() if k != "titulo"})
    titulo = " ".join(str(pedido.get("titulo") or "").split())[:80]
    if not titulo:
        nome = consultas.LISTAS[filtro["tipo"]].nome
        titulo = f"{nome}: {consultas.dizer(con, ator, filtro)}"[:80]
    iguais = [k for k, c in g.items() if normalizar(c["titulo"]) == normalizar(titulo)]
    if not iguais and len(g) >= MAX_FIXADAS:
        raise Invalido(
            f"Já há {MAX_FIXADAS} listas fixas.",
            "Pergunte qual sai e use `tirar` antes.",
            regra="R-223",
        )
    # o mesmo título troca a consulta, em vez de criar duas iguais
    usadas = [int(k[1:]) for k in g]
    chave = iguais[0] if iguais else f"c{max(usadas, default=0) + 1}"
    g[chave] = {"titulo": titulo, "filtro": filtro}
    return f"“{titulo}” ficou fixa, embaixo da lista do dia"


def _ajustar(con: sqlite3.Connection, ator: Ator, g: dict[str, Any], pedido: Any) -> list[str]:
    if not isinstance(pedido, dict) or not all(isinstance(f, dict) for f in pedido.values()):
        raise Invalido(
            "Diga a lista e o que muda nela.", 'Ex.: {"Propostas sem retorno": {"parado_ha": 15}}.'
        )
    ditos = []
    for nome, filtro in pedido.items():
        c = g[_achar(g, nome)]
        c["filtro"] = consultas.conferir(con, ator, c["filtro"] | filtro)
        ditos.append(f"“{c['titulo']}” mostra: {consultas.dizer(con, ator, c['filtro'])}")
    return ditos


def mudar(banco: Path, ator: Ator, pedido: dict[str, Any]) -> dict[str, Any]:
    """Aplica tudo ou nada, e devolve o que mudou em português, para a IA repetir à pessoa."""
    _exigir_pessoa(ator)
    exigir_decisao(ator)
    if isinstance(pedido, dict) and "dias_revisao" in pedido:
        if len(pedido) != 1:
            raise Invalido("Ajuste os dias de revisão separadamente das demais mudanças.")
        return revisao.guardar(banco, ator, pedido["dias_revisao"])
    if isinstance(pedido, dict) and "para" in pedido:
        with db.transacao(banco) as con:
            ditos = mesa.mudar_em(con, ator, pedido)
            return {"mensagem": ". ".join(ditos) + ".", "telas": mesa.dizer_ajustes(con)}
    if not pedido or (estranhos := sorted(set(pedido) - set(MUDANCAS))):
        raise Invalido(
            f"Não conheço: {', '.join(estranhos)[:80]}." if pedido else "Não disse o que mudar.",
            f"`mudar` aceita: {', '.join(MUDANCAS)}, e só nas listas fixas. A lista do dia é igual "
            "para todos. `tipos` painel traz exemplos; com `para`, muda a tela de um perfil.",
            regra="R-222",
        )
    ditos: list[str] = []
    with db.transacao(banco) as con:
        g = _guardado(con, ator)
        if pedido.get("padrao"):
            g = {}
            ditos.append("As listas fixas saíram")
        for x in _varios(pedido.get("fixar") or []):
            ditos.append(_fixar(con, ator, g, x))
        if "ajustar" in pedido:
            ditos += _ajustar(con, ator, g, pedido["ajustar"])
        for x in _varios(pedido.get("tirar") or []):
            ditos.append(f"“{g.pop(_achar(g, x))['titulo']}” saiu")
        if g:
            con.execute(
                "INSERT INTO painel (pessoa_id, ajuste, mudado_em) VALUES (?, ?, ?) "
                "ON CONFLICT (pessoa_id) DO UPDATE SET ajuste = excluded.ajuste, "
                "mudado_em = excluded.mudado_em",
                (ator.pessoa_id, json.dumps({"consultas": g}, ensure_ascii=False), agora()),
            )
        else:
            con.execute("DELETE FROM painel WHERE pessoa_id = ?", (ator.pessoa_id,))
    return {
        "mensagem": "; ".join(ditos) + "." if ditos else "Nada mudou.",
        "fixas": [c["titulo"] for c in g.values()],
    }
