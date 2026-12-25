"""O norte da IA: um passo de cada vez, do primeiro acesso ao escritório andando (R-185 a R-187).

O passo sai do que já existe no Pauta, na hora da leitura: não há questionário para manter nem
estado para ficar errado. O texto de cada passo é uma página (`paginas/guia-*.md`), que a IA lê.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any

from pauta import db, escritorio, glossario, wiki
from pauta.acesso import Ator
from pauta.erros import Conflito

NENHUMA = "nenhuma"

# o que só faz sentido quando já existe cliente, caso ou publicação
SO_COM_TRABALHO = {
    "triar",
    "pegar_trabalho",
    "entregar",
    "conferir",
    "encerrar",
    "protocolar",
    "passar",
    "mover_compromisso",
    "contexto_do_caso",
    "arrumar",
    "painel",
}
_DA_CASA = (
    "conhecimento",
    "ferramenta",
    "termo",
    "feriado",
    "ausencia",
    "organizacao",
    "orientacao",
)


def como(passo: str) -> str:
    """Como conduzir um passo: a página `guia-…` dele."""
    return (
        wiki.texto(wiki.GUIA + passo)
        .replace("{glossario}", "\n".join(f"- {a} → {b}" for a, b in glossario.COMUNS))
        .replace("{papeis}", ", ".join(escritorio.PAPEIS))
    )


def passo(
    con: sqlite3.Connection, ator: Ator, etapas: list[dict[str, Any]] | None = None
) -> dict[str, Any] | None:
    """O próximo passo desta pessoa, ou nada. O sócio monta o escritório; os outros, a si mesmos."""
    if ator.papel == "agente" or ator.escopo != "total":
        return None
    if ator.papel != "socio":
        if escritorio.usa(con, ator):
            return None
        titulo = "O que você já usa"
        return {"id": "ferramentas", "titulo": titulo, "detalhe": "", "n": 1, "de": 1} | {
            "pagina": "ferramentas"
        }
    return proximo(etapas or escritorio.etapas(con, ator))


def proximo(etapas: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A primeira etapa que falta. Depois das essenciais, `n` é 0: não há mais o que contar."""
    for n, e in enumerate(etapas, 1):
        if e["pronta"] or e["pulada"]:
            continue
        return {k: e[k] for k in ("id", "detalhe", "pagina")} | {
            "titulo": e["titulo"].split(":")[0],
            "n": n if n <= escritorio.ESSENCIAIS else 0,
            "de": escritorio.ESSENCIAIS,
        }
    return None


def vazio(con: sqlite3.Connection) -> bool:
    """Ainda não entrou nenhum cliente, caso, publicação ou tarefa."""
    return not con.execute(
        "SELECT 1 FROM nota WHERE arquivada = 0 AND tipo NOT IN (SELECT value FROM json_each(?)) "
        "LIMIT 1",
        (json.dumps(_DA_CASA),),
    ).fetchone()


def exigir_fase(banco: Path, ator: Ator, ferramenta: str) -> None:
    """Escritório vazio: ferramenta que não teria sobre o que agir devolve o passo de agora."""
    if ferramenta not in SO_COM_TRABALHO:
        return
    with db.leitura(banco) as con:
        if not vazio(con):
            return
        agora = passo(con, ator)
    fazer = "`onde_estamos` diz como conduzir."
    if agora:
        fazer = f"o passo de agora é “{agora['titulo']}”; {fazer}"
    raise Conflito(
        "O escritório ainda está vazio: não há cliente, caso nem publicação para isto.",
        fazer[0].upper() + fazer[1:],
        regra="R-187",
    )
