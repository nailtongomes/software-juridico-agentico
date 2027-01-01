"""Passagem de trabalho antes da entrega. Só ler após verificar a visibilidade da ficha."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from prumo import caderno, db
from prumo.acesso import Ator, exigir_escrita
from prumo.erros import Conflito, SemPermissao
from prumo.relogio import agora, local

ACAO = "salvou progresso"


class Parcial(BaseModel, extra="forbid", str_strip_whitespace=True):
    versao: int = Field(strict=True, ge=1)
    feito: str = Field(min_length=1, max_length=1200)
    proximo: str = Field(min_length=1, max_length=500)
    pendencia: str = Field(default="", max_length=500)


def ultimo(con: sqlite3.Connection, item: str) -> dict[str, Any] | None:
    e = con.execute(
        """SELECT e.acao,e.depois_json,e.quando,p.nome FROM evento e
        JOIN pessoa p ON p.id=e.pessoa_id WHERE e.nota_id=?
        AND (e.acao IN (?, 'entregou','cumpriu','reabriu') OR e.acao LIKE 'marcou como %')
        ORDER BY e.id DESC LIMIT 1""",
        (item, ACAO),
    ).fetchone()
    if not e or e["acao"] != ACAO:
        return None
    return {**json.loads(e["depois_json"]), "autor": e["nome"], "quando": local(e["quando"])}


def salvar(banco: Path, ator: Ator, item: str, parcial: Parcial) -> dict[str, Any]:
    from prumo import trabalho

    with db.transacao(banco) as con:
        trabalho._exigir_fila(con, ator, item)
        linha, campos = trabalho.abrir_trabalho(con, ator, item)
        exigir_escrita(ator, "documento")
        if campos.get(trabalho.EXECUTOR[linha["tipo"]]) != ator.pessoa_id:
            raise SemPermissao("Só quem está executando pode salvar o progresso.")
        if campos["situacao"] not in ("fazendo", "em_elaboracao") or campos.get("fora"):
            raise Conflito("Assuma o trabalho antes de salvar o progresso.")
        caderno.conferir_versao(linha, parcial.versao)
        dados = parcial.model_dump(exclude={"versao"})
        con.execute("UPDATE nota SET versao=versao+1, atualizada_em=? WHERE id=?", (agora(), item))
        caderno.evento(con, ator, ACAO, item, depois=dados)
        return {"id": item, "versao": parcial.versao + 1, "progresso": ultimo(con, item)}
