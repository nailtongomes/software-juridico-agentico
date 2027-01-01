"""Um coordenador externo divide a própria fila sem repassar credenciais."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from prumo import caderno, db, ias, progresso, trabalho
from prumo.acesso import Ator, clausula_visivel, exigir_escrita
from prumo.erros import Conflito, Invalido, SemPermissao


class Escolha(BaseModel, extra="forbid"):
    id: str = Field(min_length=1, max_length=128)
    versao: int = Field(strict=True, ge=1)


class Lote(BaseModel, extra="forbid"):
    itens: list[Escolha] = Field(min_length=1, max_length=5)


def _autorizar(con: sqlite3.Connection, ator: Ator) -> None:
    if ator.papel != "agente" or not ias.ficha(con, ator.pessoa_id):
        raise SemPermissao("Use uma IA da equipe com responsável ativo.")


def _resumo(con, ator, linha):
    campos = json.loads(linha["campos_json"])
    nota = {"id": linha["id"], "tipo": "tarefa", "campos": campos}
    passo = trabalho.passo(con, ator, nota)
    return {
        "id": linha["id"],
        "versao": linha["versao"],
        "titulo": linha["titulo"],
        "ate": trabalho.ate(campos),
        "situacao": campos["situacao"],
        "acao": passo["acao"],
        "passo": passo["passo"],
        "ultima_entrega": passo["ultima_entrega"],
        "progresso": progresso.ultimo(con, linha["id"]),
    }


def listar(banco: Path, ator: Ator, em_andamento: bool, inicio: int) -> dict[str, Any]:
    with db.leitura(banco) as con:
        _autorizar(con, ator)
        visivel, params = clausula_visivel(ator)
        linhas = con.execute(
            f"""SELECT n.id,n.versao,n.titulo,n.campos_json FROM nota n
            WHERE {visivel} AND {ias.NA_FILA}
            AND json_extract(n.campos_json,'$.quem')=:eu
            AND json_extract(n.campos_json,'$.situacao')=:estado
            AND json_extract(n.campos_json,'$.fora') IS NULL
            AND nullif(json_extract(n.campos_json,'$.travou'),'') IS NULL
            ORDER BY coalesce(json_extract(n.campos_json,'$.ate_quando'),'9999'), n.id
            LIMIT 11 OFFSET :inicio""",
            {**params, "estado": "fazendo" if em_andamento else "a_fazer", "inicio": inicio},
        ).fetchall()
        return {
            "itens": [_resumo(con, ator, n) for n in linhas[:10]],
            "proximo": inicio + 10 if len(linhas) > 10 else None,
        }


def iniciar(banco: Path, ator: Ator, lote: Lote) -> dict[str, Any]:
    if len({x.id for x in lote.itens}) != len(lote.itens):
        raise Invalido("Escolha cada etapa uma vez.")
    with db.transacao(banco) as con:
        _autorizar(con, ator)
        exigir_escrita(ator, "documento")
        itens = []
        for pedido in lote.itens:
            trabalho._exigir_fila(con, ator, pedido.id)
            linha, campos = trabalho.abrir_trabalho(con, ator, pedido.id)
            caderno.conferir_versao(linha, pedido.versao)
            if campos["situacao"] != "a_fazer" or campos.get("fora") or campos.get("travou"):
                raise Conflito("Etapa indisponível. Consulte a fila antes de redistribuir.")
            trabalho.iniciar_execucao(con, ator, linha, campos, "")
            itens.append(_resumo(con, ator, caderno.nota_visivel(con, ator, pedido.id)))
        return {"itens": itens}
