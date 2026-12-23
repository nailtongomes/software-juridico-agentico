"""Roteiros: "quando sair publicação assim, peça isto a fulano" (R-137 a R-139).

O servidor só reconhece o texto e cria a tarefa, sempre do mesmo jeito e sem IA. Quem julga é quem
recebe a tarefa, pessoa ou IA, e quem confere é uma pessoa. O roteiro não mexe em prazo nem dá
destino à publicação: isso não pode esperar a análise de ninguém.
"""

import json
import logging
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import re2

from pauta import avisos, caderno, contagem, db, ias, pessoas, triagem
from pauta.acesso import PODEM_VER_TUDO, Ator, clausula_visivel
from pauta.diario_leitor import compilar, sem_acento
from pauta.erros import ErroPauta, Invalido, NaoEncontrado, SemPermissao
from pauta.ids import novo_id
from pauta.relogio import agora, hoje

PAPEIS = ("socio", "controladoria")
MAX_ROTEIROS = 30
MAX_POR_DIA = 30  # por roteiro: acima disso o filtro está amplo demais
DIAS_RECENTES = 10  # publicação mais velha, trazida na carga inicial, não dispara
DIAS_DO_ENSAIO = 90
NAO_RODOU = "roteiro não rodou"
SO_FORA = "roteiro só fora do dispositivo"
log = logging.getLogger(__name__)


def _exigir_papel(ator: Ator) -> None:
    if ator.papel not in PAPEIS or ator.escopo != "total":
        raise SemPermissao(
            "Quem cuida dos roteiros é a controladoria ou um sócio.",
            "Peça a um deles.",
            regra="R-137",
        )


def _acha(expressao: Any, texto: str) -> bool:
    return bool(expressao.search(texto) or expressao.search(sem_acento(texto)))


# ---------------------------------------------------------------- criar e cuidar


def salvar(
    banco: Path,
    ator: Ator,
    nome: str,
    padrao: str,
    instrucoes: str,
    quem: str | None = None,
    quem_confere: str | None = None,
    dias: int = 2,
    confirmar: bool = False,
) -> dict[str, Any]:
    """Sem `confirmar`, só ensaia nas publicações que já existem e mostra o que pegaria."""
    _exigir_papel(ator)
    nome, instrucoes = " ".join((nome or "").split())[:80], (instrucoes or "").strip()
    if not nome or not padrao or not instrucoes:
        raise Invalido("Falta o nome, o padrão ou as instruções.")
    if len(padrao) > 300 or len(instrucoes) > 4_000:
        raise Invalido("Ficou longo demais.", "Padrão até 300 letras; instruções até 4.000.")
    if not 0 <= dias <= 60:
        raise Invalido("O prazo da tarefa vai de 0 a 60 dias.")
    try:
        expressao = compilar(padrao)
    except re2.error as erro:
        raise Invalido(f"Padrão inválido: {erro}.", "Use a sintaxe do RE2.") from None
    if _acha(expressao, ""):
        raise Invalido("Este padrão pega qualquer publicação.", "Diga o que o texto deve conter.")
    with db.transacao(banco) as con:
        faz = avisos.como_ator(con, pessoas.resolver(con, quem)) if quem else None
        confere = (
            avisos.como_ator(con, pessoas.resolver(con, quem_confere)) if quem_confere else None
        )
        if faz and faz.papel == "agente" and not ias.ficha(con, faz.pessoa_id):
            raise Invalido(f"Ninguém responde pela IA {faz.nome}.", regra="R-134")
        if confere and confere.papel == "agente":
            raise Invalido("Quem confere é uma pessoa.", regra="R-106")
        if faz and confere and faz.pessoa_id == confere.pessoa_id:
            raise Invalido("Quem faz não confere o próprio trabalho.", regra="R-04")
        antigo = con.execute("SELECT id FROM roteiro WHERE nome = ?", (nome,)).fetchone()
        r = {
            "nome": nome,
            "padrao": padrao,
            "quem": faz.nome if faz else "o responsável pelo caso",
            "quem_confere": confere.nome if confere else "o responsável pelo caso",
            "dias": dias,
            "muda": bool(antigo),
            "confirmado": confirmar,
            **_ensaio(con, ator, expressao),
        }
        if not confirmar:
            return r
        quantos = con.execute("SELECT count(*) AS n FROM roteiro").fetchone()["n"]
        if not antigo and quantos >= MAX_ROTEIROS:
            raise Invalido(f"Já há {MAX_ROTEIROS} roteiros.", "Mude um que não usa mais.")
        con.execute(
            "INSERT INTO roteiro (id, nome, padrao, instrucoes, quem_id, revisor_id, dias, "
            "criado_por, criado_em) VALUES (:id, :nome, :padrao, :instrucoes, :quem, :revisor, "
            ":dias, :eu, :agora) ON CONFLICT (nome) DO UPDATE SET padrao = :padrao, "
            "instrucoes = :instrucoes, quem_id = :quem, revisor_id = :revisor, dias = :dias, "
            "ativo = 1, revisto = 1",
            {
                "id": novo_id("rot"),
                "nome": nome,
                "padrao": padrao,
                "instrucoes": instrucoes,
                "quem": faz.pessoa_id if faz else None,
                "revisor": confere.pessoa_id if confere else None,
                "dias": dias,
                "eu": ator.pessoa_id,
                "agora": agora(),
            },
        )
        caderno.evento(
            con,
            ator,
            "mudou roteiro" if antigo else "criou roteiro",
            None,
            None,
            {"nome": nome, "padrao": padrao, "instrucoes": instrucoes, "quem": r["quem"]},
        )
    return r


def _ensaio(con: sqlite3.Connection, ator: Ator, expressao: Any) -> dict[str, Any]:
    """Quantas publicações dos últimos 90 dias ele teria pego, com exemplos."""
    clausula, p = clausula_visivel(ator)
    linhas = con.execute(
        "SELECT json_extract(n.campos_json, '$.teor') AS teor, "
        "json_extract(n.campos_json, '$.data') AS data, c.titulo AS caso "
        f"FROM nota n LEFT JOIN nota c ON c.id = n.caso_id WHERE n.tipo = 'publicacao' "
        f"AND json_extract(n.campos_json, '$.data') >= :desde AND {clausula} "
        "ORDER BY data DESC",
        {**p, "desde": (hoje() - timedelta(days=DIAS_DO_ENSAIO)).isoformat()},
    ).fetchall()
    regras = triagem.ativas(con)
    pegas = [x for x in linhas if _acha(expressao, triagem.para_roteiro(x["teor"], regras))]
    inteiras = sum(_acha(expressao, x["teor"]) for x in linhas)
    return {
        "olhadas": len(linhas),
        "pegaria": len(pegas),
        "so_fora": max(0, inteiras - len(pegas)),
        "exemplos": [
            {"data": x["data"], "caso": x["caso"], "trecho": " ".join(x["teor"].split())[:160]}
            for x in pegas[:3]
        ],
    }


def listar(banco: Path, ator: Ator) -> dict[str, Any]:
    _exigir_papel(ator)
    with db.leitura(banco) as con:
        return {
            "roteiros": [
                dict(x)
                for x in con.execute(
                    "SELECT r.*, q.nome AS quem, v.nome AS quem_confere, "
                    "(SELECT count(*) FROM roteiro_disparo d WHERE d.roteiro_id = r.id) AS vezes "
                    "FROM roteiro r LEFT JOIN pessoa q ON q.id = r.quem_id "
                    "LEFT JOIN pessoa v ON v.id = r.revisor_id ORDER BY r.ativo DESC, r.nome"
                )
            ],
            "ias": ias.listar(con),
        }


def ligar(banco: Path, ator: Ator, nome: str, ativo: bool) -> dict[str, Any]:
    _exigir_papel(ator)
    with db.transacao(banco) as con:
        if not con.execute(
            "UPDATE roteiro SET ativo = ? WHERE nome = ?", (int(ativo), nome)
        ).rowcount:
            raise NaoEncontrado(f"Não há roteiro chamado “{nome}”.")
        acao = "religou roteiro" if ativo else "pausou roteiro"
        caderno.evento(con, ator, acao, None, None, {"nome": nome})
    fim = "voltou a valer" if ativo else "está parado. O que ele já pediu continua na fila"
    return {"mensagem": f"O roteiro “{nome}” {fim}."}


# ---------------------------------------------------------------- disparar


def disparar(con: sqlite3.Connection, ator: Ator, pub_id: str) -> list[str]:
    """Cria a tarefa de cada roteiro que reconhece a publicação. Devolve o que foi pedido.

    Falha aqui nunca impede a publicação de entrar: o roteiro é desfeito sozinho e vira alerta."""
    pub = con.execute(
        "SELECT id, caso_id, campos_json FROM nota WHERE id = ?", (pub_id,)
    ).fetchone()
    campos = json.loads(pub["campos_json"])
    if not pub["caso_id"]:
        return []  # sem caso não há a quem pedir: roda quando ela ganhar um, ao receber destino
    dia = campos.get("disponibilizada_em") or campos["data"]
    if date.fromisoformat(dia) < hoje() - timedelta(days=DIAS_RECENTES):
        return []
    r = []
    texto = triagem.para_roteiro(campos["teor"], triagem.ativas(con))
    for x in con.execute(
        "SELECT * FROM roteiro r WHERE ativo = 1 AND NOT EXISTS (SELECT 1 FROM roteiro_disparo d "
        "WHERE d.roteiro_id = r.id AND d.nota_id = ?) ORDER BY nome",
        (pub_id,),
    ).fetchall():
        con.execute("SAVEPOINT roteiro")
        try:
            expressao = compilar(x["padrao"])
            if _acha(expressao, texto):
                r.append(_pedir(con, x, pub))
            elif not x["revisto"] and _acha(expressao, campos["teor"]):
                caderno.evento(con, ator, SO_FORA, pub_id, None, {"roteiro": x["id"]})
        except Exception as erro:  # perder a publicação custa mais que perder o roteiro
            con.execute("ROLLBACK TO roteiro")
            log.exception("roteiro %s", x["id"]) if not isinstance(erro, ErroPauta) else None
            motivo = erro.mensagem if isinstance(erro, ErroPauta) else "erro interno."
            caderno.evento(con, ator, NAO_RODOU, pub_id, None, {"roteiro": x["id"], "por": motivo})
            r.append(f"O roteiro “{x['nome']}” não rodou: {motivo}")
        con.execute("RELEASE roteiro")
    return r


def _no_ultimo_dia(con: sqlite3.Connection, roteiro_id: str) -> int:
    desde = datetime.fromisoformat(agora()) - timedelta(days=1)
    return con.execute(
        "SELECT count(*) AS n FROM roteiro_disparo WHERE roteiro_id = ? AND quando > ?",
        (roteiro_id, desde.isoformat(timespec="seconds")),
    ).fetchone()["n"]


def _pedir(con: sqlite3.Connection, x: sqlite3.Row, pub: sqlite3.Row) -> str:
    if _no_ultimo_dia(con, x["id"]) >= MAX_POR_DIA:
        raise Invalido(
            f"passou de {MAX_POR_DIA} pedidos em um dia. Deixe o padrão mais específico."
        )
    caso = con.execute(
        "SELECT sigiloso, campos_json FROM nota WHERE id = ?", (pub["caso_id"],)
    ).fetchone()
    responsavel = json.loads(caso["campos_json"])["responsavel"]
    quem = avisos.como_ator(con, x["quem_id"]) if x["quem_id"] else None
    obs = ""
    if quem and not _pode_receber(con, quem, pub["caso_id"], bool(caso["sigiloso"])):
        obs = f"\n\nIria para {quem.nome}, que não tem acesso a este caso."
        quem = None
    quem_id = quem.pessoa_id if quem else responsavel
    # a tarefa nasce no nome de quem responde pelo caso: é quem sempre pode vê-la
    dono = avisos.como_ator(con, responsavel)
    if not dono:
        raise Invalido("O responsável pelo caso não está mais na equipe.")
    dono = Ator(dono.pessoa_id, dono.nome, dono.papel, "total", "extensao")
    ate = hoje() + timedelta(days=x["dias"])
    while contagem.nao_util(ate, []):
        ate += timedelta(days=1)
    t = caderno.registrar_em(
        con,
        dono,
        "tarefa",
        {
            "o_que": x["nome"],
            "quem": quem_id,
            "caso": pub["caso_id"],
            "origem": pub["id"],
            "ate_quando": ate.isoformat(),
        },
        corpo_md=f"{x['instrucoes']}{obs}",
        origem=f"roteiro {x['nome']}",
        servico=False,
    )
    con.execute(
        "INSERT INTO roteiro_disparo VALUES (?, ?, ?, ?)", (x["id"], pub["id"], t["id"], agora())
    )
    return f"Roteiro “{x['nome']}”: pedido a {pessoas.nomes(con)[quem_id]}."


def _pode_receber(con: sqlite3.Connection, quem: Ator, caso_id: str, sigiloso: bool) -> bool:
    if quem.papel == "agente":  # a IA ganha o acesso com a tarefa; a caso sigiloso, nunca
        return not sigiloso and ias.ficha(con, quem.pessoa_id) is not None
    # quem o roteiro escolheu entra na equipe do caso ao receber a tarefa (R-191)
    return avisos.enxerga(con, quem.pessoa_id, caso_id) or (
        not sigiloso and quem.papel in PODEM_VER_TUDO
    )


def revisor(con: sqlite3.Connection, tarefa_id: str) -> str | None:
    """Quem o roteiro mandou conferir esta tarefa."""
    x = con.execute(
        "SELECT r.revisor_id FROM roteiro_disparo d JOIN roteiro r ON r.id = d.roteiro_id "
        "WHERE d.tarefa_id = ?",
        (tarefa_id,),
    ).fetchone()
    return x["revisor_id"] if x else None


def alertas(con: sqlite3.Connection) -> list[str]:
    """Roteiro que deixou de pedir, nos últimos 7 dias: em silêncio, ninguém daria falta."""
    desde = datetime.fromisoformat(agora()) - timedelta(days=7)
    parou = [
        f"O roteiro “{x['nome']}” deixou de pedir em {x['n']} publicação(ões) nos últimos 7 dias: "
        f"{x['por']}"
        for x in con.execute(
            "SELECT r.nome, count(*) AS n, max(json_extract(e.depois_json, '$.por')) AS por "
            "FROM evento e JOIN roteiro r ON r.id = json_extract(e.depois_json, '$.roteiro') "
            "WHERE e.acao = ? AND e.quando > ? AND r.ativo = 1 GROUP BY r.id ORDER BY r.nome",
            (NAO_RODOU, desde.isoformat(timespec="seconds")),
        )
    ]
    # de antes de olhar só o dispositivo (R-204): deixou de pedir por isso, e alguém precisa saber
    return parou + [
        f"O roteiro “{x['nome']}” deixou de pedir em {x['n']} publicação(ões) porque o texto só "
        "aparecia em citação ou fora do dispositivo. Se está certo, salve de novo; se não, ajuste."
        for x in con.execute(
            "SELECT r.nome, count(DISTINCT e.nota_id) AS n FROM evento e "
            "JOIN roteiro r ON r.id = json_extract(e.depois_json, '$.roteiro') "
            "WHERE e.acao = ? AND r.ativo = 1 AND r.revisto = 0 GROUP BY r.id ORDER BY r.nome",
            (SO_FORA,),
        )
    ]
