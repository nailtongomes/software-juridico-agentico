"""Plantão de publicações. A designação não altera o papel nem a equipe dos casos."""

import sqlite3

from prumo import recados
from prumo.acesso import Ator, exigir_decisao
from prumo.erros import Conflito, SemPermissao


def equipe(con: sqlite3.Connection) -> dict[str, sqlite3.Row]:
    return {
        p["id"]: p
        for p in con.execute(
            "SELECT id,triagem_humana,versao_triagem FROM pessoa WHERE ativo=1 AND papel='advogado'"
        )
    }


def ativos(con: sqlite3.Connection) -> set[str]:
    return {i for i, p in equipe(con).items() if p["triagem_humana"]}


def configurar(con: sqlite3.Connection, ator: Ator, pessoa: str, versao: int, ativa: bool):
    exigir_decisao(ator)
    if ator.papel != "socio" or pessoa not in equipe(con):
        raise SemPermissao("Só um sócio pode designar advogados ativos para a triagem.")
    if not con.execute(
        "UPDATE pessoa SET triagem_humana=?, versao_triagem=versao_triagem+1 "
        "WHERE id=? AND versao_triagem=?",
        (ativa, pessoa, versao),
    ).rowcount:
        raise Conflito("A escala mudou. Atualize a mesa antes de tentar novamente.")
    recados.anotar(con, ator, "triagem_humana", {"pessoa": pessoa, "ativa": ativa})
    texto = (
        "Você entrou na triagem de publicações."
        if ativa
        else "Você saiu da triagem de publicações."
    )
    recados.avisar(con, ator, pessoa, texto)
    return {"mensagem": texto}
