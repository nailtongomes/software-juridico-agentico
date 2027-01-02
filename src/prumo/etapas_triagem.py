"""Etapas vinculadas ao prazo judicial, na confirmação e na retomada."""

import json
import sqlite3
from typing import Any

from prumo import pessoas
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Conflito
from prumo.relogio import hoje


def conferir_providencia(con: sqlite3.Connection, publicacao: str, descricao: str) -> None:
    """Uma publicação pode exigir mais de uma providência, mesmo no mesmo dia."""
    existentes = con.execute(
        """SELECT json_extract(n.campos_json,'$.descricao') FROM vinculo v
        JOIN nota n ON n.id=v.origem_id WHERE v.destino_id=? AND v.rotulo='publicacao'
        AND v.automatico=1 AND n.tipo='prazo' AND n.arquivada=0""",
        (publicacao,),
    )
    chave = " ".join(descricao.casefold().split())
    if any(" ".join(r[0].casefold().split()) == chave for r in existentes):
        raise Conflito(
            "Esta providência já tem prazo. Confira o histórico da publicação. "
            "Para outra obrigação, diferencie a descrição."
        )


def listar(con: sqlite3.Connection, ator: Ator, prazo: str, fatal: str) -> list[dict[str, Any]]:
    visivel, params = clausula_visivel(ator)
    linhas = con.execute(
        f"""SELECT n.id,n.versao,n.campos_json,f.nome,f.revisor_id
        FROM vinculo v JOIN nota n ON n.id=v.origem_id
        JOIN fluxo_item i ON i.nota_id=n.id JOIN fluxo f ON f.id=i.fluxo_id
        WHERE v.destino_id=:prazo AND v.rotulo='origem' AND v.automatico=1
        AND n.tipo='tarefa' AND {visivel} ORDER BY n.rowid""",
        {**params, "prazo": prazo},
    ).fetchall()
    if not linhas:
        return []
    nomes = pessoas.nomes(con)
    etapas = {}
    for linha in linhas:
        c = json.loads(linha["campos_json"])
        ate = c.get("ate_quando") or ""
        etapas[linha["id"]] = {
            "id": linha["id"],
            "versao": linha["versao"],
            "fluxo": linha["nome"],
            "descricao": c["o_que"],
            "responsavel": nomes.get(c.get("quem")),
            "revisor": nomes.get(c.get("revisor_padrao") or linha["revisor_id"]),
            "ate": ate,
            "situacao": c["situacao"],
            "ajustar": c["situacao"] != "feito" and (ate < str(hoje()) or ate > fatal),
        }
    return list(etapas.values())


def simular(resultado: dict[str, Any]) -> None:
    for etapa in resultado.get("etapas_fluxo", []):
        etapa.pop("id", None)
        etapa.pop("versao", None)
