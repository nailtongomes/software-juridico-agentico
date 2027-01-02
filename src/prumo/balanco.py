"""Fechamento operacional. Conta também o estoque anterior ainda sem solução."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from prumo import db, diario
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import SemPermissao
from prumo.relogio import comeco_do_dia, hoje

GRUPOS = {
    "publicacoes": "Publicações sem destino",
    "sem_responsavel": "Prazos sem advogado ativo",
    "vencendo": "Prazos abertos com data fatal até hoje",
    "ias": "Tarefas abertas com IAs",
    "sem_evidencia": "Cumprimentos sem evidência visível",
    "declarados": "Cumpridos hoje só com declaração",
    "com_recibo": "Cumpridos hoje com recibo",
    "perdidos": "Perdidos hoje",
}
AVISO = "Somente itens visíveis. Confira a cobertura do DJEN e compare com o diário oficial."


def resumir(con: sqlite3.Connection, ator: Ator) -> dict[str, Any] | None:
    if ator.papel not in diario.PAPEIS:
        return None
    dia = str(hoje())
    visivel, p = clausula_visivel(ator)
    provas: dict[str, bool] = {}  # trabalho → tem link do recibo, e não só a frase de alguém
    for x in con.execute(
        f"""SELECT json_extract(n.campos_json,'$.trabalho') AS trabalho,
        trim(coalesce(json_extract(n.campos_json,'$.link'),''))!='' AS recibo
        FROM nota n WHERE n.tipo='documento' AND {visivel}
        AND json_extract(n.campos_json,'$.papel')='comprovante'
        AND json_extract(n.campos_json,'$.situacao') IN ('recebido','conferido')
        AND (trim(coalesce(json_extract(n.campos_json,'$.link'),''))!=''
        OR trim(coalesce(json_extract(n.campos_json,'$.mensagem'),''))!='')""",
        p,
    ):
        provas[x["trabalho"]] = bool(x["recibo"]) or provas.get(x["trabalho"], False)
    hoje_mesmo = {
        x[0]
        for x in con.execute(
            "SELECT nota_id FROM evento WHERE quando >= ? "
            "AND acao IN ('cumpriu', 'marcou como perdido')",
            (comeco_do_dia(hoje()),),
        )
    }
    grupos = {k: {"titulo": v, "total": 0, "itens": []} for k, v in GRUPOS.items()}

    def incluir(chave, n):
        grupo = grupos[chave]
        grupo["total"] += 1
        if len(grupo["itens"]) < 10:
            grupo["itens"].append({"id": n["id"], "titulo": n["titulo"]})

    equipe = {x["id"]: dict(x) for x in con.execute("SELECT id,ativo,papel FROM pessoa")}
    for n in con.execute(
        f"""SELECT n.id,n.tipo,n.titulo,n.campos_json FROM nota n
        WHERE n.tipo IN ('publicacao','prazo','tarefa') AND {visivel}
        AND (n.tipo!='publicacao' OR json_extract(n.campos_json,'$.destino')='nova')
        ORDER BY coalesce(json_extract(n.campos_json,'$.data_fatal'),
        json_extract(n.campos_json,'$.ate_quando'),n.criada_em),n.id""",
        p,
    ):
        c = json.loads(n["campos_json"])
        estado = c.get("situacao")
        if n["tipo"] == "publicacao":
            incluir("publicacoes", n)
        elif n["tipo"] == "tarefa":
            if estado != "feito" and equipe.get(c.get("quem"), {}).get("papel") == "agente":
                incluir("ias", n)
        elif estado == "cumprido":
            if n["id"] not in provas:
                incluir("sem_evidencia", n)
            elif n["id"] in hoje_mesmo:
                incluir("com_recibo" if provas[n["id"]] else "declarados", n)
        elif estado == "perdido":
            if n["id"] in hoje_mesmo:
                incluir("perdidos", n)
        elif estado != "dispensado":
            quem = equipe.get(c.get("responsavel"))
            if not quem or not quem["ativo"] or quem["papel"] not in ("advogado", "socio"):
                incluir("sem_responsavel", n)
            if c["data_fatal"] <= dia:
                incluir("vencendo", n)
    return {"dia": dia, "grupos": grupos, "aviso": AVISO}


def consultar(banco: Path, ator: Ator) -> dict[str, Any]:
    with db.leitura(banco) as con:
        r = resumir(con, ator)
        if not r:
            raise SemPermissao("O fechamento da equipe é para sócios e controladoria.")
        return r


def relatorio(r: dict[str, Any]) -> str:
    linhas = [f"Fechamento · {r['dia']}", r["aviso"]]
    for g in r["grupos"].values():
        linhas.append(f"**{g['titulo']} · {g['total']}**")
        linhas.extend(f"- `{x['id']}` {x['titulo']}" for x in g["itens"])
        if g["total"] > 10:
            linhas.append("Exibindo os primeiros dez. Consulte a fila completa.")
    return "\n".join(linhas)
