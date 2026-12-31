"""Quanto tempo cada item pede, e quem está mais livre (R-447, R-448).

É previsão, para escolher o que fazer primeiro e com quem dividir. Ninguém marca horas, e nada aqui
mede uma pessoa. Quem não disse a duração usa a do tipo.
"""

import json
import sqlite3
from collections import Counter, defaultdict
from datetime import timedelta
from typing import Any

from prumo import contagem, pessoas
from prumo.acesso import Ator, clausula_visivel
from prumo.relogio import dizer_dia, hoje

PADRAO = {"tarefa": 30, "prazo": 60, "compromisso": 60}  # minutos
DIAS = 7
MESMO_DIA = 3  # prazos fatais no mesmo dia, da mesma pessoa
DE_QUEM = {"prazo": "responsavel", "tarefa": "quem", "compromisso": "dono"}
_c = "json_extract(n.campos_json, '$.{}')".format


def minutos(tipo: str, campos: dict[str, Any]) -> int:
    return int(campos.get("duracao_min") or PADRAO.get(tipo, 0))


def dizer(quanto: int) -> str:
    """90 → '1h30'; 45 → '45 min'."""
    horas, resto = divmod(quanto, 60)
    if not horas:
        return f"{resto} min"
    return f"{horas}h{resto:02d}" if resto else f"{horas}h"


def equipe(
    con: sqlite3.Connection, ator: Ator, *, redistribuindo: set[str] | None = None
) -> list[dict[str, Any]]:
    """Os próximos 7 dias de cada pessoa, da mais livre à mais cheia. Do que `ator` não pode ver
    entra só o tempo, como o horário ocupado da agenda (R-193); privado e sigiloso, nem isso."""
    dia, fim = hoje().isoformat(), (hoje() + timedelta(days=DIAS - 1)).isoformat()
    clausula, p = clausula_visivel(ator)
    tempo: dict[str, Counter] = defaultdict(Counter)
    fatais: dict[str, Counter] = defaultdict(Counter)
    for x in con.execute(
        "SELECT n.id,n.tipo, n.campos_json FROM nota n LEFT JOIN nota c ON c.id = n.caso_id "
        f"WHERE n.arquivada = 0 AND ({clausula} OR (n.visibilidade = 'escritorio' "
        "AND coalesce(c.sigiloso, 0) = 0 "
        "AND coalesce(c.visibilidade, 'escritorio') = 'escritorio')) AND ("
        f"(n.tipo = 'prazo' AND {_c('situacao')} NOT IN ('cumprido', 'dispensado', 'perdido')) "
        f"OR (n.tipo = 'tarefa' AND {_c('situacao')} != 'feito' AND {_c('ate_quando')} <= :fim) "
        f"OR (n.tipo = 'compromisso' AND substr({_c('quando')}, 1, 10) BETWEEN :dia AND :fim))",
        {**p, "dia": dia, "fim": fim},
    ):
        if redistribuindo and x["id"] in redistribuindo:
            continue
        campos = json.loads(x["campos_json"])
        quem, quanto = campos.get(DE_QUEM[x["tipo"]]), minutos(x["tipo"], campos)
        quando = (
            contagem.data_de_trabalho(campos)
            if x["tipo"] == "prazo"
            else campos.get("ate_quando") or campos.get("quando")
        )
        if quando[:10] > fim:
            continue
        tempo[quem][x["tipo"]] += 1
        tempo[quem]["semana"] += quanto
        tempo[quem]["hoje"] += quanto * (quando[:10] <= dia)  # o atrasado também é de hoje
        if x["tipo"] == "prazo" and campos["data_fatal"] <= fim:
            fatais[quem][campos["data_fatal"]] += 1
    fora = _fora(con, dia, fim)
    r = []
    for q in pessoas.listar(con):
        n = tempo.get(q["id"], Counter())
        if q["papel"] == "agente":
            continue
        cheios = [d for d, v in fatais[q["id"]].items() if v >= MESMO_DIA]
        r.append(
            {
                "id": q["id"],
                "nome": q["nome"],
                "prazos": n["prazo"],
                "tarefas": n["tarefa"],
                "compromissos": n["compromisso"],
                "hoje": dizer(n["hoje"]) if n["hoje"] else "nada marcado",
                "semana": dizer(n["semana"]) if n["semana"] else "nada marcado",
                "minutos": n["semana"],
                **({"minutos_hoje": n["hoje"]} if redistribuindo is not None else {}),
                "fora": fora.get(q["id"], ""),
                "aviso": f"{fatais[q['id']][min(cheios)]} prazos para {dizer_dia(min(cheios))}"
                if cheios
                else "",
            }
        )
    return sorted(r, key=lambda x: (bool(x["fora"]), x["minutos"], x["nome"]))


def _fora(con: sqlite3.Connection, dia: str, fim: str) -> dict[str, str]:
    """Quem tem férias ou ausência nestes dias: não está livre, por mais vazia que seja a lista."""
    r = {}
    for x in con.execute(
        "SELECT n.campos_json FROM nota n WHERE n.tipo = 'ausencia' AND n.arquivada = 0 "
        f"AND {_c('inicio')} <= :fim AND {_c('fim')} >= :dia ORDER BY {_c('inicio')} DESC",
        {"dia": dia, "fim": fim},
    ):
        c = json.loads(x["campos_json"])
        de, ate = (f"{d[8:10]}/{d[5:7]}" for d in (c["inicio"], c["fim"]))
        r[c["pessoa"]] = f"fora em {de}" if de == ate else f"fora de {de} a {ate}"
    return r
