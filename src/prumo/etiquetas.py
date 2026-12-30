"""As etiquetas do caso: de que lado está o cliente, de onde veio o dado e o que falta (R-489).

Tudo sai do que já está gravado: nada de campo novo, e nenhuma nota em porcentagem (D-322). O mesmo
critério serve à lista, ao filtro e à IA.
"""

import json
import sqlite3
from typing import Any

from prumo import visitas
from prumo.acesso import Ator, clausula_visivel
from prumo.minimo import A_IDENTIFICAR

LADO = {"ativo": "autor", "passivo": "réu", "terceiro": "terceiro"}
FALTA = {
    "cliente": "quem é o cliente",
    "polo": "o lado do cliente",
    "parte_contraria": "a parte contrária",
}
ORIGEM = {"djen": "do DJEN", "sistema": "de outro sistema", "equipe": "da equipe"}

_c = "json_extract(n.campos_json, '$.{}')".format
_SEM_CLIENTE = (
    f"EXISTS (SELECT 1 FROM nota k WHERE k.id = {_c('cliente')} AND k.titulo = '{A_IDENTIFICAR}')"
)
# caso sem processo (consulta, contrato) não tem lado nem parte contrária, e isso não é falta
_COM_PROCESSO = (
    "EXISTS (SELECT 1 FROM nota p WHERE p.tipo = 'processo' AND p.caso_id = n.id "
    "AND p.arquivada = 0)"
)
_SEM = {
    "cliente": _SEM_CLIENTE,
    # quem não tem cliente não tem lado: a pergunta é uma só
    "polo": f"({_c('polo')} IS NULL AND {_COM_PROCESSO} AND NOT {_SEM_CLIENTE})",
    "parte_contraria": (
        f"({_c('parte_contraria')} IS NULL AND {_COM_PROCESSO} AND NOT {_SEM_CLIENTE})"
    ),
}
ALGO = "algo"
_SQL_ORIGEM = (
    "CASE WHEN n.origem = 'DJEN' OR n.origem LIKE 'importação %(DJEN)' THEN 'djen' "
    "WHEN n.origem LIKE 'importação %' THEN 'sistema' ELSE 'equipe' END"
)


def onde(filtro: dict[str, Any], p: dict[str, Any]) -> list[str]:
    """As condições de `polo`, `falta` e `origem`, já conferidos, sobre a nota `n` do caso."""
    r = []
    if polo := filtro.get("polo"):
        p["polo"] = polo
        r.append(f"{_c('polo')} = :polo")
    if falta := filtro.get("falta"):
        r.append(f"({' OR '.join(_SEM.values())})" if falta == ALGO else _SEM[falta])
    if origem := filtro.get("origem"):
        p["origem"] = origem
        r.append(f"{_SQL_ORIGEM} = :origem")
    return r


def dos_casos(con: sqlite3.Connection, ator: Ator, ids: list[str]) -> dict[str, dict[str, Any]]:
    """Por caso: a linha dos lados e as etiquetas. Só do que a pessoa vê."""
    clausula, p = clausula_visivel(ator)
    colunas = ", ".join(f"{sql} AS sem_{k}" for k, sql in _SEM.items())
    visiveis = {
        x["id"]: x["titulo"]
        for x in con.execute(
            f"SELECT n.id, n.titulo FROM nota n WHERE n.tipo = 'cliente' AND {clausula}", p
        )
    }
    olhados, r = visitas.por_caso(con, ator, ids), {}
    for x in con.execute(
        f"SELECT n.id, n.campos_json, {_SQL_ORIGEM} AS origem, {colunas} "
        "FROM nota n WHERE n.tipo = 'caso' AND n.id IN (SELECT value FROM json_each(:ids)) "
        f"AND {clausula}",
        {**p, "ids": json.dumps(ids)},
    ):
        c = json.loads(x["campos_json"])
        polo = c.get("polo")
        chips = []
        if polo:
            chips.append({"texto": f"cliente é {LADO[polo]}", "filtro": {"polo": polo}})
        if x["origem"] != "equipe":  # o que a equipe cadastrou é o comum: dizer só enche a tela
            chips.append({"texto": ORIGEM[x["origem"]], "filtro": {"origem": x["origem"]}})
        chips += [
            {"texto": f"falta {dito}", "filtro": {"falta": k}, "falta": True}
            for k, dito in FALTA.items()
            if x[f"sem_{k}"]
        ]
        olhado = olhados.get(x["id"])
        if olhado and (olhado["avisar"] or olhado["conferido_em"]):
            chips.append(
                {
                    "texto": visitas.dizer(olhado),
                    "filtro": {"conferencia": "atrasada"} if olhado["avisar"] else {},
                    "falta": olhado["avisar"],
                }
            )
        r[x["id"]] = {
            "cliente": "" if x["sem_cliente"] else visiveis.get(c["cliente"], ""),
            "lado": LADO.get(polo, ""),
            "contra": c.get("parte_contraria") or "",
            "chips": chips,
        }
    return r


def acervo(con: sqlite3.Connection, ator: Ator) -> dict[str, int]:
    """Quantos casos em aberto a pessoa vê, e quantos ainda têm algo por dizer."""
    clausula, p = clausula_visivel(ator)
    base = (
        f"SELECT count(*) AS n FROM nota n WHERE n.tipo = 'caso' AND {_c('situacao')} = 'ativo' "
        f"AND {clausula}"
    )
    falta = onde({"falta": ALGO}, p)[0]
    return {
        "casos": con.execute(base, p).fetchone()["n"],
        "incompletos": con.execute(f"{base} AND {falta}", p).fetchone()["n"],
        **visitas.resumo(con, ator),
    }
