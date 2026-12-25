"""Em quais ferramentas as IAs erram: a medida que decide o que juntar ou separar (R-240).

Guarda só contagem, por dia, aplicativo e ferramenta. O que foi pedido e quem pediu ficam de fora.
"""

import re
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

from pauta import db, pendencias, pessoas
from pauta.acesso import Ator
from pauta.relogio import hoje

CERTA = "certa"
PARAMETRO = "parametro"  # faltou, sobrou ou veio em formato errado
DESCONHECIDA = "desconhecida"  # chamou uma ferramenta que não existe
FALHOU = "falhou"  # erro do próprio Pauta
# recusas que a IA poderia ter evitado; as outras são regra do escritório fazendo o seu papel
ERRO_DA_IA = (PARAMETRO, DESCONHECIDA, "invalido", "estado_protegido")
DIZER = {
    PARAMETRO: "parâmetro errado",
    DESCONHECIDA: "ferramenta que não existe",
    FALHOU: "falha do Pauta",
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


def _programa(con: sqlite3.Connection, ator: Ator) -> str:
    """O nome da conexão pode ter o da pessoa ("Claude da Ana"): esse pedaço não entra."""
    nome = ator.agente or "sem nome"
    for pessoa in pessoas.nomes(con).values():
        for parte in {pessoa, *pessoa.split()}:
            if len(parte) > 2:
                nome = re.sub(
                    rf"(\s+(d[aeo]s?|-|·))?\s*\b{re.escape(parte)}\b", "", nome, flags=re.I
                )
    return " ".join(nome.split())[:40] or "sem nome"


def contar(banco: Path, ator: Ator, ferramenta: str, resultado: str) -> None:
    if resultado == DESCONHECIDA:
        ferramenta = "(outra)"  # o nome veio de fora: não se guarda
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO uso_mcp (dia, programa, ferramenta, resultado, vezes) "
            "VALUES (?, ?, ?, ?, 1) "
            "ON CONFLICT (dia, programa, ferramenta, resultado) DO UPDATE SET vezes = vezes + 1",
            (hoje().isoformat(), _programa(con, ator), ferramenta, resultado),
        )


def resumo(banco: Path, dias: int = 30) -> dict[str, Any]:
    desde = (hoje() - timedelta(days=max(dias, 1) - 1)).isoformat()
    with db.leitura(banco) as con:
        linhas = con.execute(
            "SELECT programa, ferramenta, resultado, sum(vezes) AS vezes FROM uso_mcp "
            "WHERE dia >= ? GROUP BY programa, ferramenta, resultado",
            (desde,),
        ).fetchall()
        perguntas = pendencias.medir(con, desde)
    return {
        "perguntas": perguntas,
        "desde": desde,
        "geral": _somar("tudo", linhas),
        "ferramentas": _por(linhas, "ferramenta"),
        "programas": _por(linhas, "programa"),
    }


def _por(linhas: list[sqlite3.Row], coluna: str) -> list[dict[str, Any]]:
    grupos: dict[str, list[sqlite3.Row]] = {}
    for x in linhas:
        grupos.setdefault(x[coluna], []).append(x)
    itens = [_somar(nome, g) for nome, g in grupos.items()]
    return sorted(itens, key=lambda i: (-i["erros"], -i["chamadas"], i["nome"]))


def _somar(nome: str, linhas: list[sqlite3.Row]) -> dict[str, Any]:
    por: dict[str, int] = {}
    for x in linhas:
        por[x["resultado"]] = por.get(x["resultado"], 0) + x["vezes"]
    total, erros = sum(por.values()), sum(por.get(e, 0) for e in ERRO_DA_IA)
    return {
        "nome": nome,
        "chamadas": total,
        "erros": erros,
        "taxa": round(100 * erros / total, 1) if total else 0.0,
        "motivos": {k: v for k, v in sorted(por.items(), key=lambda i: -i[1]) if k != CERTA},
    }


def como_texto(d: dict[str, Any]) -> str:
    g = d["geral"]
    if not g["chamadas"]:
        return f"Nenhuma IA usou o Pauta desde {d['desde']}."
    linhas = [
        f"Desde {d['desde']}: {g['chamadas']} chamadas, {_taxa(g)} com erro da IA "
        f"(meta: até {META}%)."
    ]
    for titulo, itens in (("Por ferramenta", d["ferramentas"]), ("Por aplicativo", d["programas"])):
        linhas += ["", f"{titulo:28}{'chamadas':>9}{'erro':>8}   por quê"]
        for i in itens:
            motivos = ", ".join(f"{DIZER.get(m, m)}: {n}" for m, n in i["motivos"].items())
            linhas.append(f"{i['nome']:28}{i['chamadas']:>9}{_taxa(i):>8}   {motivos}".rstrip())
    linhas += _das_perguntas(d["perguntas"])
    linhas += [
        "",
        "Erro da IA: parâmetro, ferramenta que não existe ou pedido inválido. Falta de permissão, "
        "item não encontrado, já registrado e conflito aparecem no porquê, mas não contam.",
    ]
    return "\n".join(linhas)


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
