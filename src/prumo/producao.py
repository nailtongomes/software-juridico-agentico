"""O que dá para saber da produção sem ver nada de ninguém (R-471 a R-473).

Daqui só saem números. Nome de pessoa, de escritório, número de processo e texto de publicação não
saem, nem para quem tem a chave. Cada escritório é um número, na ordem em que nasceu.
"""

import json
import sqlite3
from collections import Counter
from datetime import timedelta
from pathlib import Path
from typing import Any

from prumo import __version__, db, escritorios, esteira, laboratorio, minimo, uso
from prumo.config import Config
from prumo.relogio import agora, hoje

MAX_DIAS = 90


def _medidas(con: sqlite3.Connection, desde: str) -> dict[str, dict[str, int]]:
    grupos: dict[str, dict[str, Any]] = {}
    for x in con.execute(
        "SELECT nome, sum(vezes) AS vezes, sum(soma) AS soma, max(pior) AS pior FROM medida "
        "WHERE dia >= ? GROUP BY nome ORDER BY vezes DESC, nome",
        (desde,),
    ):
        grupo, _, nome = x["nome"].partition(": ")
        dele: Any = x["vezes"]
        if x["pior"]:
            dele = {
                "vezes": x["vezes"],
                "em_media": round(x["soma"] / x["vezes"]),
                "pior": x["pior"],
            }
        grupos.setdefault(grupo, {})[nome or grupo] = dele
    return grupos


PRIMEIROS = {
    "ligou_a_ia": "SELECT min(quando) FROM evento WHERE acao = 'conectou a IA'",
    "leu_o_diario": "SELECT min(criada_em) FROM nota WHERE tipo = 'publicacao'",
    "cadastrou_processo": "SELECT min(criada_em) FROM nota WHERE tipo = 'processo'",
    "pos_prazo_na_agenda": "SELECT min(criada_em) FROM nota WHERE tipo = 'prazo'",
    "validou_o_primeiro": "SELECT min(quando) FROM evento WHERE acao = 'validou'",
}


def _primeira_vez(con: sqlite3.Connection) -> dict[str, Any]:
    """Minutos desde que o escritório nasceu até cada passo. null: ainda não chegou lá."""
    comeco = con.execute("SELECT min(criada_em) FROM pessoa").fetchone()[0]
    return {
        k: con.execute(
            "SELECT CAST((julianday(?) - julianday(?)) * 1440 AS INTEGER)",
            (con.execute(sql).fetchone()[0], comeco),
        ).fetchone()[0]
        for k, sql in PRIMEIROS.items()
    }


def _paradas(con: sqlite3.Connection) -> dict[str, Any]:
    """O que ninguém tratou: esquecer publicação é o que não pode acontecer."""
    ontem, semana = (str(hoje() - timedelta(days=n)) for n in (1, 7))
    x = con.execute(
        "SELECT count(*) AS todas, "
        "coalesce(sum(json_extract(campos_json, '$.data') < ?), 0) AS ha_mais_de_um_dia, "
        "coalesce(sum(json_extract(campos_json, '$.data') < ?), 0) AS ha_mais_de_uma_semana "
        "FROM nota WHERE tipo = 'publicacao' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.destino') = 'nova'",
        (ontem, semana),
    ).fetchone()
    a_validar = con.execute(
        "SELECT count(*) FROM nota WHERE tipo = 'prazo' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.a_validar') IS NOT NULL "
        "AND json_extract(campos_json, '$.situacao') = 'cadastrado'"
    ).fetchone()[0]
    return {**dict(x), "prazos_a_validar": a_validar}


def _dito_faltas(con: sqlite3.Connection) -> dict[str, int]:
    presos = len(minimo.a_identificar(con))
    r = {"casos com o cliente a identificar": presos}
    for tipo, campos, dito, _ in minimo.FALTAS:
        falta = " AND ".join(f"json_extract(campos_json, '$.{c}') IS NULL" for c in campos)
        r[f"{tipo} {dito}"] = con.execute(
            f"SELECT count(*) FROM nota WHERE tipo = ? AND arquivada = 0 AND {falta}", (tipo,)
        ).fetchone()[0]
    return {k: v for k, v in r.items() if v}


def _leitura(con: sqlite3.Connection) -> dict[str, int]:
    x = con.execute(
        "SELECT count(*) AS fontes, coalesce(sum(erro IS NOT NULL), 0) AS com_erro, "
        "coalesce(sum(coberta_ate < ?), 0) AS atrasadas FROM diario_fonte",
        (str(hoje() - timedelta(days=4)),),
    ).fetchone()
    return dict(x)


CONHECIDAS = ("claude", "chatgpt", "codex", "grok", "gemini", "muse", "hermes", "copilot", "cursor")


def _por_ia(programas: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """O nome da conexão é a pessoa quem dá: daqui só sai o do aplicativo, se for um conhecido."""
    r: dict[str, dict[str, int]] = {}
    for x in programas:
        nome = next((c for c in CONHECIDAS if c in x["nome"].lower()), "outra")
        dela = r.setdefault(nome, {"chamadas": 0, "erros": 0})
        dela["chamadas"] += x["chamadas"]
        dela["erros"] += x["erros"]
    return r


def de_um(banco: Path, dias: int = 30) -> dict[str, Any]:
    dias = max(1, min(int(dias), MAX_DIAS))
    desde = str(hoje() - timedelta(days=dias - 1))
    usos = uso.resumo(banco, dias)
    with db.leitura(banco) as con:
        de_cada = Counter()
        for d in esteira.conta(con, desde):
            de_cada.update({k: v for k, v in d.items() if k != "dia"})
        return {
            "laboratorio": bool(laboratorio.equipe(banco)),
            "pessoas": con.execute("SELECT count(*) FROM pessoa WHERE ativo = 1").fetchone()[0],
            "primeira_vez_em_minutos": _primeira_vez(con),
            "publicacoes": {**de_cada, "sem_destino": _paradas(con)},
            "falta_no_cadastro": _dito_faltas(con),
            "leitura_do_diario": _leitura(con),
            "medidas": _medidas(con, desde),
            "ias": {
                "geral": usos["geral"],
                "ferramentas": usos["ferramentas"],
                "programas": _por_ia(usos["programas"]),
                "paginas": dict(usos["paginas"]),
            },
            "tipos_de_nota": usos["serve"]["tipos"],
        }


def de_todos(cfg: Config, dias: int = 30) -> dict[str, Any]:
    """O servidor inteiro. O escritório que não abriu aparece como defeito, e não some da conta."""
    if cfg.escritorios:
        bancos = [cfg.escritorios / c / escritorios.BANCO for c in escritorios.codigos(cfg)]
    else:
        bancos = [Path(cfg.banco)]
    lidos = []
    for banco in bancos:
        try:
            with db.leitura(banco) as con:
                nasceu = con.execute("SELECT min(criada_em) FROM pessoa").fetchone()[0]
            lidos.append((nasceu or "", de_um(banco, dias)))
        except Exception as erro:  # um banco com defeito não esconde os outros
            lidos.append(("", {"nao_abriu": type(erro).__name__}))
    lidos.sort(key=lambda x: x[0])
    return {
        "versao": __version__,
        "lido_em": agora(),
        "dias": dias,
        "escritorios": [{"n": n, **d} for n, (_, d) in enumerate(lidos, 1)],
        "defeitos": _defeitos(cfg.mestre, dias),
    }


def _defeitos(caminho: Path | None, dias: int) -> list[dict[str, Any]]:
    if not caminho or not caminho.exists():
        return []
    with db.leitura(caminho) as con:
        return [
            dict(x)
            for x in con.execute(
                "SELECT versao, lugar, tipo, pedido, max(codigo) AS codigo, sum(vezes) AS vezes, "
                "max(dia) AS ultimo FROM defeito WHERE dia >= ? "
                "GROUP BY versao, lugar, tipo, pedido ORDER BY vezes DESC LIMIT 100",
                (str(hoje() - timedelta(days=dias - 1)),),
            )
        ]


def como_texto(d: dict[str, Any]) -> str:
    return json.dumps(d, ensure_ascii=False, indent=1)
