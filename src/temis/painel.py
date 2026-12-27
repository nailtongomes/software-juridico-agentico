"""Painel do sócio: o que precisa de alguém, a carga de cada um e como vai a semana (R-148).

Sai do que aconteceu, não do que alguém declarou. Carga é só indicador (R-80), e as contagens
respeitam o que a pessoa pode ver (R-95). Não mede ninguém por horas nem por uso.
"""

import json
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from temis import (
    agentes,
    arrumacao,
    conexao,
    contagem,
    contratos,
    copia,
    cuidados,
    db,
    diario,
    fechamento,
    fluxos,
    ias,
    limites,
    noticias,
    pendencias,
    pessoas,
    protocolos,
    socorro,
    trabalho,
    triagem,
    vigia,
    vivo,
)
from temis.acesso import Ator, clausula_visivel
from temis.erros import SemPermissao
from temis.relogio import agora, dizer_dia, hoje, local

PAPEIS = diario.PAPEIS
MESMO_DIA = 3  # prazos fatais da mesma pessoa no mesmo dia


def exigir_papel(ator: Ator) -> None:
    if ator.papel not in PAPEIS:
        raise SemPermissao(
            "O painel é dos sócios e da controladoria.",
            "O seu trabalho está em `onde_estamos`.",
            regra="R-148",
        )


def ver(banco: Path, ator: Ator) -> dict[str, Any]:
    exigir_papel(ator)
    with db.leitura(banco) as con:
        return {
            "alertas": alertas(con, ator),
            "diario_parado": bool(diario.alertas(con)),
            "atencao": _atencao(con, ator),
            "carga": carga(con, ator),
            "semana": _semana(con, ator),
        }


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """O que falhou ou precisa de alguém no escritório."""
    r = [
        *socorro.alertas(con),
        *limites.alertas(con, ator),
        *copia.alertas_da_casa(con),
        *diario.alertas(con),
        *vigia.alertas(con),
    ]
    r += protocolos.alertas(con, ator)
    r += [
        *fluxos.alertas(con, ator),
        *triagem.alertas(con, ator),
        *ias.alertas(con, ator, todas=True),
    ]
    r += agentes.alertas(con, ator)
    r += arrumacao.alertas(con, ator)
    r += noticias.alertas(con, ator, todas=True)
    if ator.papel == "socio" and not limites.hospedado(con):
        r += copia.alerta_fora(con)
        if vivo.pouco_disco(db.arquivo(con)):
            r.append(vigia.FRASES["disco"])
    return r


def _ha_7_dias() -> str:
    return (datetime.fromisoformat(agora()) - timedelta(days=7)).isoformat(timespec="seconds")


def _uteis_adiante(n: int) -> str:
    d = hoje()
    while n:
        d += timedelta(days=1)
        n -= not contagem.nao_util(d, [])
    return d.isoformat()


def _atencao(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Grupos de itens parados, do mais caro ao mais barato. Grupo vazio não aparece."""
    quem = pessoas.nomes(con)
    dia, perto = hoje().isoformat(), _uteis_adiante(3)
    campo = conexao.campo
    fatal = campo("data_fatal")

    def item(n: dict[str, Any], pessoa: str, quando: str | None, falta: str = "") -> dict:
        return {
            "id": n["id"],
            "titulo": n["titulo"].removeprefix("Prazo: "),
            "caso": n["caso"],
            "quem": quem.get(n["campos"].get(pessoa), ""),
            "quando": dizer_dia(quando),
            "falta": falta,
        }

    abertos = conexao.notas(
        con,
        ator,
        f"n.tipo = 'prazo' AND {conexao.PRAZO_ABERTO} AND {fatal} <= :perto",
        {"perto": perto},
        fatal,
        200,
    )
    vencidos = [n for n in abertos if n["campos"]["data_fatal"] < dia]
    perto_de_vencer = []
    for n in abertos:
        if n["campos"]["data_fatal"] >= dia:
            entregas = trabalho.entregas_de(con, ator, n["id"], "entrega")
            pronta = entregas and entregas[0]["campos"]["situacao"] != "recusado"
            falta = "falta protocolar" if pronta else "sem peça pronta"
            if n["campos"]["situacao"] == "cadastrado":
                falta = "data sem conferência; " + falta
            perto_de_vencer.append((n, falta))
    ontem = (datetime.fromisoformat(agora()) - timedelta(days=1)).isoformat(timespec="seconds")
    chegou = conexao.notas(
        con,
        ator,
        f"n.tipo = 'publicacao' AND {campo('destino')} = 'nova' AND n.criada_em < :ontem",
        {"ontem": ontem},
        "n.criada_em",
        200,
    )
    chegadas = conexao.notas(
        con,
        ator,
        f"n.tipo = 'chegada' AND {campo('situacao')} = 'nova' AND n.criada_em < :ontem",
        {"ontem": ontem},
        "n.criada_em",
        200,
    )
    ja = {n["id"] for n in abertos}
    parados = [x for x in fechamento.parados(con, ator) if x["travou"] or x["id"] not in ja]
    pedidos = conexao.notas(
        con,
        ator,
        f"n.tipo = 'pedido' AND {campo('situacao')} IN ('aberto', 'aceito') "
        f"AND {campo('ate_quando')} < :dia",
        {"dia": dia},
        campo("ate_quando"),
        200,
    )

    def grupo(notas: list, pessoa: str, data: str) -> list[dict]:
        return [item(n, pessoa, n["campos"][data]) for n in notas]

    grupos = [
        ("Prazo vencido sem encerrar", grupo(vencidos, "responsavel", "data_fatal")),
        ("Mexido depois de vencer, nos últimos 7 dias", cuidados.mexidos(con, ator, _ha_7_dias())),
        (
            "Vence em até 3 dias úteis",
            [item(n, "responsavel", n["campos"]["data_fatal"], f) for n, f in perto_de_vencer],
        ),
        ("Travado, precisa de ajuda", [x for x in parados if x["travou"]]),
        ("Tarefa parada", [x for x in parados if not x["travou"]]),
        ("Publicação há mais de um dia sem destino", [_publicacao(n) for n in chegou]),
        ("Outros itens há mais de um dia sem destino", [_chegada(n) for n in chegadas]),
        ("Pedido sem resposta", grupo(pedidos, "para", "ate_quando")),
        ("Dúvida esperando decisão", _duvidas(con, ator)),
        ("Contrato de honorários pendente", _contratos(con, ator)),
    ]
    return [{"titulo": t, "itens": i} for t, i in grupos if i]


def _duvidas(con: sqlite3.Connection, ator: Ator) -> list[dict[str, str]]:
    return [
        {
            "id": x["id"],
            "titulo": x["o_que"],
            "caso": x["caso"],
            "quem": x["para"],
            "quando": x["quando"],
            "falta": "",
        }
        for x in pendencias.abertas(con, ator)
        if x["atrasada"]
    ]


def _contratos(con: sqlite3.Connection, ator: Ator) -> list[dict[str, str]]:
    return [
        {**{c: x[c] for c in ("id", "titulo", "quem", "quando")}, "caso": x["cliente"]}
        | {"falta": x["frase"]}
        for x in contratos.situacao(con, ator)["pendentes"]
    ]


def _chegada(n: dict[str, Any]) -> dict[str, str]:
    return {
        "id": n["id"],
        "titulo": n["titulo"],
        "caso": n["caso"],
        "quem": "",
        "quando": f"chegou {_data_curta(n['criada_em'])}",
        "falta": "",
    }


def _data_curta(quando: str) -> str:
    dias = _dias(local(quando)[:10], hoje().isoformat())
    return "ontem" if dias == 1 else f"há {dias} dias"


def _publicacao(n: dict[str, Any]) -> dict[str, str]:
    teor = " ".join(n["campos"]["teor"].split())
    dias = _dias(local(n["criada_em"])[:10], hoje().isoformat())
    return {
        "id": n["id"],
        "titulo": teor if len(teor) <= 90 else teor[:90].rsplit(" ", 1)[0] + "…",
        "caso": n["caso"],
        "quem": "",
        "quando": f"chegou há {dias} dias" if dias > 1 else "chegou ontem",
        "falta": "",
    }


def carga(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Os próximos 7 dias de cada pessoa. É indicador: ninguém é impedido de nada."""
    dia, fim = hoje().isoformat(), (hoje() + timedelta(days=6)).isoformat()
    clausula, p = clausula_visivel(ator)
    contas: dict[str, Counter] = {}
    fatais: dict[str, Counter] = {}
    for x in con.execute(
        f"SELECT n.tipo, n.campos_json FROM nota n WHERE {clausula} AND ("
        f"(n.tipo = 'prazo' AND {conexao.PRAZO_ABERTO} "
        " AND json_extract(n.campos_json, '$.data_fatal') <= :fim) "
        "OR (n.tipo = 'tarefa' AND json_extract(n.campos_json, '$.situacao') != 'feito' "
        " AND json_extract(n.campos_json, '$.ate_quando') <= :fim) "
        "OR (n.tipo = 'compromisso' "
        " AND substr(json_extract(n.campos_json, '$.quando'), 1, 10) BETWEEN :dia AND :fim))",
        {**p, "dia": dia, "fim": fim},
    ):
        c = json.loads(x["campos_json"])
        pessoa = c.get({"prazo": "responsavel", "tarefa": "quem", "compromisso": "dono"}[x["tipo"]])
        contas.setdefault(pessoa, Counter())[x["tipo"]] += 1
        if x["tipo"] == "prazo":
            fatais.setdefault(pessoa, Counter())[c["data_fatal"]] += 1
    r = []
    for q in pessoas.listar(con):
        n = contas.get(q["id"], Counter())
        if q["papel"] == "agente" or not (n or q["papel"] in ("socio", "advogado")):
            continue
        cheios = [d for d, v in fatais.get(q["id"], Counter()).items() if v >= MESMO_DIA]
        r.append(
            {
                "nome": q["nome"],
                "prazos": n["prazo"],
                "tarefas": n["tarefa"],
                "compromissos": n["compromisso"],
                "aviso": f"{fatais[q['id']][min(cheios)]} prazos para {dizer_dia(min(cheios))}"
                if cheios
                else "",
            }
        )
    return sorted(r, key=lambda x: (-x["prazos"], -x["tarefas"], x["nome"]))


def _semana(con: sqlite3.Connection, ator: Ator) -> list[dict[str, str]]:
    """Os números do piloto, dos últimos 7 dias. Sempre quantidade; sem dado, diz que não há."""
    desde = _ha_7_dias()
    clausula, p = clausula_visivel(ator)
    p["desde"] = desde
    pubs = con.execute(
        "SELECT n.criada_em, (SELECT min(e.quando) FROM evento e WHERE e.nota_id = n.id "
        f"AND e.acao = 'deu destino') AS destino FROM nota n WHERE n.tipo = 'publicacao' "
        f"AND n.criada_em > :desde AND {clausula}",
        p,
    ).fetchall()
    horas = [_horas(x["criada_em"], x["destino"]) for x in pubs if x["destino"]]
    fechados = con.execute(
        "SELECT json_extract(n.campos_json, '$.situacao') AS situacao, "
        "json_extract(n.campos_json, '$.data_fatal') AS fatal, "
        "(SELECT max(json_extract(d.campos_json, '$.protocolado_em')) FROM nota d "
        " WHERE d.tipo = 'documento' AND json_extract(d.campos_json, '$.trabalho') = n.id "
        " AND json_extract(d.campos_json, '$.situacao') != 'recusado') AS protocolo, "
        # comprovante que só veio depois de vencer não prova folga (R-348)
        "EXISTS (SELECT 1 FROM evento t WHERE t.nota_id = n.id AND t.acao = 'cumpriu' "
        " AND json_extract(t.antes_json, '$._venceu') IS NOT NULL) AS tarde "
        f"FROM nota n WHERE n.tipo = 'prazo' AND {clausula} AND n.id IN ("
        " SELECT e.nota_id FROM evento e WHERE e.quando > :desde "
        " AND e.acao IN ('cumpriu', 'marcou como perdido'))",
        p,
    ).fetchall()
    cumpridos = [x for x in fechados if x["situacao"] == "cumprido"]
    na_hora = [x for x in cumpridos if x["protocolo"] and not x["tarde"]]
    folga = [x for x in na_hora if _dias(x["protocolo"], x["fatal"]) >= 1]
    no_dia = [x for x in na_hora if _dias(x["protocolo"], x["fatal"]) == 0]
    perdidos = sum(x["situacao"] == "perdido" for x in fechados)
    das_ias = con.execute(
        "SELECT json_extract(n.campos_json, '$.situacao') AS situacao, "
        "json_extract(n.campos_json, '$.rodada') AS rodada FROM nota n "
        "JOIN pessoa i ON i.id = n.dono_id AND i.papel = 'agente' "
        "WHERE n.tipo = 'documento' AND json_extract(n.campos_json, '$.papel') = 'entrega' "
        "AND json_extract(n.campos_json, '$.rodada') = 1 "
        "AND json_extract(n.campos_json, '$.situacao') != 'recebido' "
        f"AND n.criada_em > :desde AND {clausula}",
        p,
    ).fetchall()
    de_primeira = sum(x["situacao"] == "conferido" for x in das_ias)
    return [
        {
            "nome": "Publicações com destino",
            "valor": f"{len(horas)} de {len(pubs)}",
            "nota": f"metade em até {_tempo(median(horas))}" if horas else "",
        },
        {
            "nome": "Prazos cumpridos",
            "valor": str(len(cumpridos)),
            "nota": f"{len(folga)} antes do último dia" if cumpridos else "",
        },
        {
            "nome": "Prazos quase perdidos",
            "valor": str(len(no_dia)),
            "nota": "protocolados só no último dia" if no_dia else "",
        },
        {
            "nome": "Prazos perdidos",
            "valor": str(perdidos),
            "nota": cuidados.contar_mexidos(con, ator, desde),
        },
        {
            "nome": "Entregas de IA aprovadas de primeira",
            "valor": f"{de_primeira} de {len(das_ias)}",
            "nota": "",
        },
        _noticias(con, ator),
        _aberturas(con, desde),
    ]


def _noticias(con: sqlite3.Connection, ator: Ator) -> dict[str, str]:
    s = noticias.situacao(con, ator)
    sem = s["sem_ritmo"]
    return {
        "nome": "Clientes com a notícia em dia",
        "valor": f"{s['em_dia']} de {s['total']}",
        "nota": f"{sem} com caso ativo e sem combinar de quanto em quanto tempo" if sem else "",
    }


def _aberturas(con: sqlite3.Connection, desde: str) -> dict[str, str]:
    """Só quantas pessoas, nunca quais (R-226)."""
    x = con.execute(
        "SELECT count(*) AS todos, count(a.pessoa_id) AS abriram, count(m.pessoa_id) AS mudaram "
        "FROM pessoa p LEFT JOIN (SELECT DISTINCT pessoa_id FROM link WHERE aberto_em > ?) a "
        "ON a.pessoa_id = p.id LEFT JOIN painel m ON m.pessoa_id = p.id "
        "WHERE p.ativo = 1 AND p.papel != 'agente'",
        (desde,),
    ).fetchone()
    n = x["mudaram"]
    return {
        "nome": "Pessoas que abriram o painel",
        "valor": f"{x['abriram']} de {x['todos']}",
        "nota": f"{n} {'mudou' if n == 1 else 'mudaram'} o seu" if n else "",
    }


def _horas(a: str, b: str) -> float:
    return (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 3600


def _dias(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _tempo(horas: float) -> str:
    if horas < 1:
        return "1 hora"
    if horas < 48:
        return f"{round(horas)} horas"
    return f"{round(horas / 24)} dias"
