"""As primeiras tarefas de quem abre a conta: montar o acervo e a casa, com data (R-490).

São tarefas comuns, no nome do sócio que entrou: ele aprende a lista do dia usando a lista do dia.
Cada uma se encerra sozinha quando o que ela pede aparece no Prumo. Quem não quer, encerra.
"""

import sqlite3
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

from prumo import caderno, db, etiquetas, ias, minimo
from prumo.acesso import Ator
from prumo.contagem import nao_util
from prumo.relogio import hoje

DE = "primeiros dias: "  # na origem da nota: é como se reconhece a tarefa depois

# chave, dias a contar de hoje, o que fazer, como
TAREFAS = (
    (
        "acervo",
        1,
        "Conferir os processos que o diário trouxe",
        "Peça à sua IA: “lê as minhas publicações e monta a carteira”. Depois confira, em Mais › "
        "Acervo, os casos com algo por dizer. Encerra sozinha quando não faltar nada.",
    ),
    (
        "clientes",
        2,
        "Dizer quem é cliente e o que não acompanhar",
        "A sua IA mostra os nomes de uma vez: cliente, parte contrária, cliente antigo ou não "
        "acompanhar. Encerra sozinha quando nenhum caso estiver sem cliente.",
    ),
    (
        "equipe",
        3,
        "Convidar sócios e auxiliares",
        "Só o nome e a função: sai um link para cada um. Trabalha só? Toque em “Já fiz”.",
    ),
    (
        "ias",
        5,
        "Escolher uma IA para cuidar do cadastro",
        "Em Equipe › Agentes de IA, dê o assento Cadastro a uma IA: ela completa o que falta, e "
        "você confere. Não vai usar? Toque em “Já fiz”.",
    ),
    (
        "configuracao",
        7,
        "Conferir a configuração do Prumo",
        "Em Mais: avisos por e-mail e entrada neste aparelho. Em Equipe: o nome do escritório. "
        "Peça à sua IA: “os feriados da minha cidade estão certos?”.",
    ),
)


def criar(con: sqlite3.Connection, ator: Ator) -> None:
    """Uma vez só, quando o sócio entra pela primeira vez num escritório ainda vazio."""
    if ator.papel != "socio" or con.execute("SELECT 1 FROM nota LIMIT 1").fetchone():
        return
    # quem cria é o Prumo: a pessoa ainda não fez nada, e a IA lhe dá as boas-vindas
    prumo = replace(ator, escopo="total", via="extensao")
    for chave, dias, o_que, como in TAREFAS:
        dia = hoje() + timedelta(days=dias)
        while nao_util(dia, []):
            dia += timedelta(days=1)
        caderno.registrar_em(
            con,
            prumo,
            "tarefa",
            {"o_que": o_que, "quem": ator.pessoa_id, "ate_quando": dia.isoformat()},
            corpo_md=como,
            origem=DE + chave,
            avisar=False,
        )


def _prontas(con: sqlite3.Connection, ator: Ator) -> dict[str, Callable[[], bool]]:
    tem_caso = lambda: etiquetas.acervo(con, ator)["casos"] > 0  # noqa: E731
    return {
        "acervo": lambda: tem_caso() and not etiquetas.acervo(con, ator)["incompletos"],
        "clientes": lambda: tem_caso() and not minimo.a_identificar(con),
        "equipe": lambda: _alguem_entrou(con, ator),
        "ias": lambda: bool(ias.listar(con)),
    }


def _alguem_entrou(con: sqlite3.Connection, ator: Ator) -> bool:
    x = con.execute(
        "SELECT 1 FROM pessoa p JOIN link l ON l.pessoa_id = p.id AND l.modelo = 'convite' "
        "WHERE p.ativo = 1 AND p.papel != 'agente' AND p.id != ? LIMIT 1",
        (ator.pessoa_id,),
    ).fetchone()
    return bool(x)


def _abertas(con: sqlite3.Connection, ator: Ator) -> list[Any]:
    return con.execute(
        "SELECT * FROM nota WHERE tipo = 'tarefa' AND arquivada = 0 AND origem LIKE :de "
        "AND dono_id = :eu AND json_extract(campos_json, '$.situacao') != 'feito'",
        {"de": f"{DE}%", "eu": ator.pessoa_id},
    ).fetchall()


def acertar(banco: Path, ator: Ator) -> None:
    """Encerra as que já aconteceram. Só escreve se houver o que encerrar."""
    if ator.papel != "socio":
        return
    with db.leitura(banco) as con:
        prontas = _prontas(con, ator)
        feitas = [
            x["id"]
            for x in _abertas(con, ator)
            if (pronta := prontas.get(x["origem"].removeprefix(DE))) and pronta()
        ]
    if not feitas:
        return
    prumo = replace(ator, escopo="total", via="extensao")
    with db.transacao(banco) as con:
        for x in _abertas(con, ator):
            if x["id"] in feitas:
                caderno.aplicar_mudanca(con, prumo, x, {"situacao": "feito"})
