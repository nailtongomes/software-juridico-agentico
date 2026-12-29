"""Em quais ferramentas as IAs erram: a medida que decide o que juntar ou separar (R-240).

Guarda só contagem, por dia, aplicativo e ferramenta. O que foi pedido e quem pediu ficam de fora.
"""

import re
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

from prumo import catalogo, db, medidas, pendencias, pessoas
from prumo.acesso import Ator
from prumo.relogio import hoje

CERTA = "certa"
PARAMETRO = "parametro"  # faltou, sobrou ou veio em formato errado
DESCONHECIDA = "desconhecida"  # chamou uma ferramenta que não existe
FALHOU = "falhou"  # erro do próprio Prumo
# recusas que a IA poderia ter evitado; as outras são regra do escritório fazendo o seu papel
ERRO_DA_IA = (PARAMETRO, DESCONHECIDA, "invalido", "estado_protegido")
DIZER = {
    PARAMETRO: "parâmetro errado",
    DESCONHECIDA: "ferramenta que não existe",
    FALHOU: "falha do Prumo",
    "invalido": "pedido incompleto ou inválido",
    "estado_protegido": "tentou contornar uma regra",
    "sem_permissao": "sem permissão",
    "nao_encontrado": "não encontrado",
    "conflito": "mudou nesse meio tempo, ou já resolvido",
    "ja_existe": "já registrado",
    "devagar": "chamadas ou mudanças demais",
    "sem_espaco": "acabou o espaço do plano",
}
META = 5  # por cento
POUCAS = 20  # abaixo disto, um erro só já passaria da meta
WIKI = "tipos"


def _programa(con: sqlite3.Connection, ator: Ator) -> str:
    """O nome da conexão pode ter o da pessoa ("Claude da Ana"): esse pedaço não entra."""
    nome = ator.agente or "sem nome"
    if nome.startswith("conexão "):  # traz o começo da chave, que assusta em texto a colar por aí
        return "sem nome"
    for pessoa in pessoas.nomes(con).values():
        for parte in {pessoa, *pessoa.split()}:
            if len(parte) > 2:
                nome = re.sub(
                    rf"(\s+(d[aeo]s?|-|·))?\s*\b{re.escape(parte)}\b", "", nome, flags=re.I
                )
    return " ".join(nome.split())[:40] or "sem nome"


def contar(
    banco: Path, ator: Ator, ferramenta: str, resultado: str, pagina: str = "", ms: int = 0
) -> None:
    """`pagina`: a que se leu na wiki. É nome do Prumo, nunca o que a pessoa escreveu."""
    if resultado == DESCONHECIDA:
        ferramenta = "(outra)"  # o nome veio de fora: não se guarda
    tempo = f"milissegundos: {ferramenta}"
    if pagina:
        ferramenta = f"{ferramenta} {pagina}"
    with db.transacao(banco, espera=db.ANOTACAO) as con:
        con.execute(
            "INSERT INTO uso_mcp (dia, programa, ferramenta, resultado, vezes) "
            "VALUES (?, ?, ?, ?, 1) "
            "ON CONFLICT (dia, programa, ferramenta, resultado) DO UPDATE SET vezes = vezes + 1",
            (hoje().isoformat(), _programa(con, ator), ferramenta, resultado),
        )
        if ms:
            medidas.contar(con, tempo, ms)


def resumo(banco: Path, dias: int = 30) -> dict[str, Any]:
    desde = (hoje() - timedelta(days=max(dias, 1) - 1)).isoformat()
    with db.leitura(banco) as con:
        linhas = con.execute(
            "SELECT programa, ferramenta, resultado, sum(vezes) AS vezes FROM uso_mcp "
            "WHERE dia >= ? GROUP BY programa, ferramenta, resultado",
            (desde,),
        ).fetchall()
        linhas = [dict(x) for x in linhas]
        paginas: dict[str, int] = {}
        for x in linhas:
            x["ferramenta"], _, pagina = x["ferramenta"].partition(" ")
            if pagina:
                paginas[pagina] = paginas.get(pagina, 0) + x["vezes"]
        perguntas = pendencias.medir(con, desde)
        serve = _o_que_serve(con, desde)
    return {
        "serve": serve,
        "perguntas": perguntas,
        "desde": desde,
        "geral": _somar("tudo", linhas),
        "ferramentas": _por(linhas, "ferramenta"),
        "programas": _por(linhas, "programa"),
        "paginas": sorted(paginas.items(), key=lambda i: (-i[1], i[0])),
    }


def _o_que_serve(con: sqlite3.Connection, desde: str) -> dict[str, Any]:
    """Só quantidades: é o que decide o que fica e o que sai do Prumo (R-422)."""
    um = "SELECT count(*) AS n FROM "
    ha = {
        x["tipo"]: x["n"]
        for x in con.execute(
            "SELECT tipo, count(*) AS n FROM nota WHERE criada_em >= ? GROUP BY tipo", (desde,)
        )
    }
    return {
        "tipos": dict(sorted(ha.items(), key=lambda i: (-i[1], i[0]))),
        "sem_uso": sorted(set(catalogo.tipos()) - set(ha)),
        **{
            k: con.execute(um + sql, (desde,)).fetchone()["n"]
            for k, sql in {
                "planilhas": "importacao WHERE ia_id IS NULL AND criada_em >= ?",
                "levados": "link WHERE modelo = 'fora' AND criado_em >= ?",
                "voltaram": "evento WHERE acao = 'voltou' AND quando >= ?",
            }.items()
        },
    }


def _por(linhas: list[dict[str, Any]], coluna: str) -> list[dict[str, Any]]:
    grupos: dict[str, list[dict[str, Any]]] = {}
    for x in linhas:
        grupos.setdefault(x[coluna], []).append(x)
    itens = [_somar(nome, g) for nome, g in grupos.items()]
    return sorted(itens, key=lambda i: (-i["erros"], -i["chamadas"], i["nome"]))


def _somar(nome: str, linhas: list[dict[str, Any]]) -> dict[str, Any]:
    por: dict[str, int] = {}
    onde: dict[str, int] = {}
    for x in linhas:
        por[x["resultado"]] = por.get(x["resultado"], 0) + x["vezes"]
        if x["resultado"] in ERRO_DA_IA:
            onde[x["ferramenta"]] = onde.get(x["ferramenta"], 0) + x["vezes"]
    total, erros = sum(por.values()), sum(por.get(e, 0) for e in ERRO_DA_IA)
    return {
        "nome": nome,
        "chamadas": total,
        "erros": erros,
        "taxa": round(100 * erros / total, 1) if total else 0.0,
        "onde": sorted(onde.items(), key=lambda i: (-i[1], i[0])),
        "motivos": {k: v for k, v in sorted(por.items(), key=lambda i: -i[1]) if k != CERTA},
    }


def como_texto(d: dict[str, Any]) -> str:
    g = d["geral"]
    if not g["chamadas"]:
        return f"Nenhuma IA usou o Prumo desde {d['desde']}."
    linhas = [
        f"Desde {d['desde']}: {g['chamadas']} chamadas, {_taxa(g)} com erro da IA "
        f"(meta: até {META}%)."
    ]
    for titulo, itens in (("Por ferramenta", d["ferramentas"]), ("Por aplicativo", d["programas"])):
        linhas += ["", f"{titulo:28}{'chamadas':>9}{'erro':>8}   por quê"]
        for i in itens:
            motivos = ", ".join(f"{DIZER.get(m, m)}: {n}" for m, n in i["motivos"].items())
            linhas.append(f"{i['nome']:28}{i['chamadas']:>9}{_taxa(i):>8}   {motivos}".rstrip())
    linhas += _acima_da_meta(d["programas"])
    if d["paginas"]:
        lidas = ", ".join(f"{p} {n}" for p, n in d["paginas"][:12])
        linhas += ["", f"Páginas da wiki mais lidas: {lidas}."]
    linhas += _das_perguntas(d["perguntas"])
    linhas += _do_que_serve(d["serve"])
    linhas += [
        "",
        "Erro da IA: parâmetro, ferramenta que não existe ou pedido inválido. Falta de permissão, "
        "item não encontrado, já registrado e conflito aparecem no porquê, mas não contam.",
    ]
    return "\n".join(linhas)


def _do_que_serve(s: dict[str, Any]) -> list[str]:
    registros = ", ".join(f"{t} {n}" for t, n in s["tipos"].items()) or "nenhum"
    return [
        "",
        f"Registros novos: {registros}.",
        f"Ninguém registrou: {', '.join(s['sem_uso']) or 'nada, todos em uso'}.",
        f"Planilhas de outro sistema: {s['planilhas']}. Trabalho levado a outra IA: "
        f"{s['levados']} link(s), {s['voltaram']} aviso(s) de pronto.",
        "O que fica sem uso é candidato a sair: docs/principios.md, “O que entra e o que fica de "
        "fora”.",
    ]


def _acima_da_meta(programas: list[dict[str, Any]]) -> list[str]:
    r = [
        f"ATENÇÃO: {i['nome']} erra {_taxa(i)} das chamadas, acima da meta. Mais em: "
        + ", ".join(f"{f} ({n})" for f, n in i["onde"][:3])
        + "."
        for i in programas
        if i["chamadas"] >= POUCAS and i["taxa"] > META
    ]
    return ["", *r] if r else []


def _das_perguntas(p: dict[str, Any]) -> list[str]:
    if not p["sobre"]:
        return []
    demora = {None: "", 0: ", quase sempre no mesmo dia"}.get(
        p["dias"], f", em {p['dias']} dia(s) na maioria"
    )
    return [
        "",
        f"Perguntas (pendências): {p['decididas']} decididas{demora}, {p['como_sugerido']} como a "
        f"IA sugeriu; {p['abertas']} em aberto.",
        "Sobre: " + ", ".join(f"{t} {n}" for t, n in p["sobre"].items()) + ".",
    ]


def _taxa(i: dict[str, Any]) -> str:
    return f"{i['taxa']:.1f}%".replace(".", ",")
