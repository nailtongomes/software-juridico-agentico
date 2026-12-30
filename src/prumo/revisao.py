"""Antecedência pessoal para novos planos de trabalho (R-538)."""

import sqlite3
from pathlib import Path
from typing import Any

from prumo import caderno, db
from prumo.acesso import Ator, exigir_decisao
from prumo.erros import Invalido, SemPermissao

PADRAO = 2
PAPEIS = ("advogado", "socio", "controladoria")
ACAO = "ajustou a antecedência de revisão"


def dias(con: sqlite3.Connection, ator: Ator) -> int:
    linha = con.execute(
        "SELECT depois_json FROM evento WHERE nota_id IS NULL AND pessoa_id = ? "
        "AND acao = ? ORDER BY id DESC LIMIT 1",
        (ator.pessoa_id, ACAO),
    ).fetchone()
    return int(linha["depois_json"]) if linha else PADRAO


def descricao(n: int) -> str:
    return "1 dia útil" if n == 1 else f"{n} dias úteis"


def guardar(banco: Path, ator: Ator, valor: object) -> dict[str, Any]:
    exigir_decisao(ator)
    if ator.papel not in PAPEIS:
        raise SemPermissao("Só quem pode planejar prazos ajusta a antecedência.")
    if valor == "padrao":
        valor = PADRAO
    if type(valor) is not int or not 1 <= valor <= 30:
        raise Invalido("Escolha de 1 a 30 dias úteis ou use 'padrao' para voltar a dois.")
    with db.transacao(banco) as con:
        antes = dias(con, ator)
        if antes != valor:
            caderno.evento(con, ator, ACAO, None, antes, valor)
    return {
        "dias_revisao": valor,
        "descricao": descricao(valor),
        "mensagem": f"Vou sugerir {descricao(valor)} para revisão nos seus próximos planos. "
        "As datas já salvas continuam iguais.",
    }
