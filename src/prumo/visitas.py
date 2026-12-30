"""Olhar cada processo no tribunal, de tempos em tempos (R-491).

O diário não traz tudo: há ato que nunca sai nele. O Prumo não entra em tribunal (D-150); ele sabe
quando alguém olhou pela última vez, mesmo sem novidade, e diz quais estão há mais tempo sem ninguém
olhar. Silêncio não é notícia.
"""

import json
import re
import sqlite3
from datetime import date
from typing import Any

from prumo import pessoas
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Invalido
from prumo.relogio import hoje, local

DIAS = 30
CURTO = 15  # onde o diário mais falha
LOTE = 10
OLHOU = "olhou no tribunal"
_JUIZADO = re.compile(r"juizado|\bjec\b|\bjef\b|turma recursal")

# processo judicial em andamento, com número do CNJ, num caso aberto
ATIVOS = """n.tipo = 'processo' AND json_extract(n.campos_json, '$.situacao') = 'ativo'
    AND json_extract(c.campos_json, '$.situacao') = 'ativo'"""


def conferir(campos: dict[str, Any], antigos: dict[str, Any] | None) -> None:
    """Ninguém olhou amanhã."""
    dia = campos.get("conferido_em")
    if dia and dia != (antigos or {}).get("conferido_em") and dia > hoje().isoformat():
        raise Invalido("`conferido_em` é o dia em que alguém olhou.", "Use hoje ou antes.")


def todos(
    con: sqlite3.Connection, ator: Ator, so_abertos: bool = False, casos: list[str] | None = None
) -> list[dict[str, Any]]:
    """Cada processo que a pessoa vê, do que está há mais tempo sem ninguém olhar ao mais recente.

    `so_abertos`: sem os sigilosos, para o que sai a uma IA de fora."""
    clausula, p = clausula_visivel(ator)
    equipe = {pessoas.normalizar(x["nome"]) for x in pessoas.listar(con)}
    r = []
    for x in con.execute(
        "SELECT n.id, n.caso_id, n.criada_em, n.versao, n.campos_json, c.titulo AS caso, "
        "k.titulo AS cliente, "
        "(SELECT max(substr(a.data, 1, 10)) FROM andamento a WHERE a.processo_id = n.id) "
        "AS andamento, (SELECT max(json_extract(b.campos_json, '$.disponibilizada_em')) "
        "FROM nota b WHERE b.tipo = 'publicacao' AND b.caso_id = n.caso_id AND b.arquivada = 0 "
        "AND json_extract(b.campos_json, '$.processo') = n.id) AS publicacao "
        "FROM nota n JOIN nota c ON c.id = n.caso_id "
        "LEFT JOIN nota k ON k.id = json_extract(c.campos_json, '$.cliente') "
        f"WHERE {ATIVOS} AND {clausula}"
        + (" AND c.sigiloso = 0 AND n.visibilidade = 'escritorio'" if so_abertos else "")
        + (" AND n.caso_id IN (SELECT value FROM json_each(:casos))" if casos is not None else ""),
        {**p, "casos": json.dumps(casos or [])},
    ):
        campos = json.loads(x["campos_json"])
        if len(re.sub(r"\D", "", campos.get("numero") or "")) != 20:
            continue
        onde = pessoas.normalizar(f"{campos.get('orgao') or ''} {campos.get('classe') or ''}")
        porque = (
            "juizado"
            if _JUIZADO.search(onde)
            else "causa própria"
            if pessoas.normalizar(x["cliente"] or "") in equipe
            else "nunca apareceu no diário"
            if not x["publicacao"]
            else ""
        )
        em = campos.get("conferido_em") or ""
        dias = (hoje() - date.fromisoformat(em)).days if em else None
        limite = CURTO if porque else DIAS
        aqui_ha = (hoje() - date.fromisoformat(local(x["criada_em"])[:10])).days
        r.append(
            {
                "id": x["id"],
                "versao": x["versao"],
                "caso_id": x["caso_id"],
                "caso": x["caso"],
                "numero": campos["numero"],
                "orgao": campos.get("orgao") or "",
                "sistema": campos.get("sistema") or "",
                "conferido_em": em,
                "dias": dias,
                "limite": limite,
                "porque": porque,
                "atrasado": dias is None or dias > limite,
                # recém-cadastrado entra na lista, mas ainda não é aviso na tela
                "avisar": (aqui_ha if dias is None else dias) > limite,
                "publicacao": x["publicacao"] or "",
                "andamento": x["andamento"] or "",
            }
        )
    # nunca olhado primeiro; entre iguais, o que está há mais tempo sem dar notícia nenhuma
    return sorted(
        r, key=lambda x: (x["conferido_em"], max(x["publicacao"], x["andamento"]), x["numero"])
    )


def atrasados(
    con: sqlite3.Connection, ator: Ator, so_abertos: bool = False
) -> list[dict[str, Any]]:
    return [x for x in todos(con, ator, so_abertos) if x["atrasado"]]


def dizer(x: dict[str, Any]) -> str:
    if x["dias"] is None:
        return "ninguém olhou no tribunal ainda"
    if not x["dias"]:
        return "olhado no tribunal hoje"
    return f"olhado no tribunal há {x['dias']} {'dia' if x['dias'] == 1 else 'dias'}"


def resumo(con: sqlite3.Connection, ator: Ator) -> dict[str, int]:
    tudo = todos(con, ator)
    return {"processos": len(tudo), "atrasados": sum(x["atrasado"] for x in tudo)}


def por_caso(con: sqlite3.Connection, ator: Ator, casos: list[str]) -> dict[str, dict[str, Any]]:
    """De cada caso, o processo há mais tempo sem ninguém olhar."""
    r: dict[str, dict[str, Any]] = {}
    for x in todos(con, ator, casos=casos):
        if x["avisar"] and not r.get(x["caso_id"], {}).get("avisar"):
            r[x["caso_id"]] = x
        r.setdefault(x["caso_id"], x)
    return r
