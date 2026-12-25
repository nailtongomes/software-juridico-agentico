"""Regras: "quando chegar X, peça Y a fulano" (R-137 a R-139, R-260).

X é algo que o Pauta já reconhece na publicação ("sentença improcedente"; veja `triagem`) ou um
trecho do texto. O servidor só reconhece e cria a tarefa, sempre do mesmo jeito e sem IA. Quem julga
é quem recebe a tarefa, pessoa ou IA, e quem confere é uma pessoa. A regra não mexe em prazo nem dá
destino à publicação: isso não pode esperar a análise de ninguém.
"""

import json
import logging
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import re2

from pauta import avisos, caderno, ciclos, contagem, db, ias, pessoas, triagem
from pauta.acesso import PODEM_VER_TUDO, Ator, clausula_visivel, exigir_decisao
from pauta.diario_leitor import compilar, sem_acento
from pauta.erros import ErroPauta, Invalido, NaoEncontrado, SemPermissao
from pauta.ids import novo_id
from pauta.relogio import agora, hoje

PAPEIS = ("socio", "controladoria")
MAX_REGRAS = 30
MAX_POR_DIA = 30  # por regra: acima disso o filtro está amplo demais
DIAS_RECENTES = 10  # publicação mais velha, trazida na carga inicial, não dispara
DIAS_DO_ENSAIO = 90
NAO_RODOU = "regra não rodou"
log = logging.getLogger(__name__)
# bom ou ruim depende de quem é o cliente, e isso o texto da publicação não diz (R-269)
_LADO = re2.compile(r"(?i)\b(?:(?:des)?favor[aá]ve(?:l|is))\b")


def _exigir_papel(ator: Ator) -> None:
    if ator.papel not in PAPEIS:
        raise SemPermissao(
            "Quem cuida das regras é a controladoria ou um sócio.",
            "Peça a um deles.",
            regra="R-137",
        )
    exigir_decisao(ator)


def _serve(quando: str, teor: str, leitura: triagem.Regras) -> bool:
    """O nome de algo que o Pauta reconhece, ou um padrão (RE2) procurado onde a decisão está."""
    alvo = _nome(quando)
    if alvo in map(_nome, triagem.reconhece(leitura)):
        lida = triagem.ler(teor, leitura)
        ditos = [*lida.sinais, *lida.grupos, *([triagem.COM_PRAZO] if lida.prazos else [])]
        return alvo in map(_nome, ditos)
    return _acha(compilar(quando), triagem.para_regra(teor, leitura))


def _nome(texto: str) -> str:
    return " ".join(sem_acento(texto).lower().split())


def _acha(expressao: Any, texto: str) -> bool:
    return bool(expressao.search(texto) or expressao.search(sem_acento(texto)))


# ---------------------------------------------------------------- criar e cuidar


def salvar(
    banco: Path,
    ator: Ator,
    quando: str,
    instrucoes: str,
    quem: str | None = None,
    quem_confere: str | None = None,
    dias: int | None = None,
    confirmar: bool = False,
    nome: str = "",
) -> dict[str, Any]:
    """Sem `confirmar`, só ensaia nas publicações que já existem e mostra o que pegaria."""
    quando, instrucoes = " ".join((quando or "").split()), (instrucoes or "").strip()
    if ciclos.entender(quando):
        return ciclos.salvar(banco, ator, quando, instrucoes, quem, dias, confirmar, nome)
    _exigir_papel(ator)
    dias = 2 if dias is None else dias
    nome = " ".join((nome or quando).split())[:80]
    lado = _LADO.search(quando)
    if lado and instrucoes:
        quando = " ".join(_LADO.sub("", quando).split())
        instrucoes = (
            f"Primeiro diga se é {lado[0].lower()} ao nosso cliente. Se não for, encerre a tarefa "
            f"dizendo isso. Se for:\n{instrucoes}"
        )
    if not quando or not instrucoes:
        raise Invalido("Falta o `quando` (o que chegou) ou as `instrucoes` (o que pedir).")
    if len(quando) > 300 or len(instrucoes) > 4_000:
        raise Invalido("Ficou longo demais.", "`quando` até 300 letras; instruções até 4.000.")
    if not 0 <= dias <= 60:
        raise Invalido("O prazo da tarefa vai de 0 a 60 dias.")
    try:
        expressao = compilar(quando)
    except re2.error as erro:
        raise Invalido(f"`quando` inválido: {erro}.", "Use a sintaxe do RE2.") from None
    if _acha(expressao, ""):
        raise Invalido("Isto pega qualquer publicação.", "Diga o que o texto deve conter.")
    with db.transacao(banco) as con:
        faz = avisos.como_ator(con, pessoas.resolver(con, quem, ator.pessoa_id)) if quem else None
        confere = (
            avisos.como_ator(con, pessoas.resolver(con, quem_confere, ator.pessoa_id))
            if quem_confere
            else None
        )
        if faz and faz.papel == "agente" and not ias.ficha(con, faz.pessoa_id):
            raise Invalido(f"Ninguém responde pela IA {faz.nome}.", regra="R-134")
        if confere and confere.papel == "agente":
            raise Invalido("Quem confere é uma pessoa.", regra="R-106")
        if faz and confere and faz.pessoa_id == confere.pessoa_id:
            raise Invalido(
                "Quem faz não confere o próprio trabalho.",
                "Deixe `quem_confere` vazio: confere o responsável pelo caso.",
                regra="R-04",
            )
        antigo = con.execute("SELECT id FROM regra WHERE nome = ?", (nome,)).fetchone()
        r = {
            "nome": nome,
            "quando": quando,
            "quem": faz.nome if faz else "o responsável pelo caso",
            "quem_confere": confere.nome if confere else "o responsável pelo caso",
            "dias": dias,
            "muda": bool(antigo),
            "confirmado": confirmar,
            "lado": lado[0].lower() if lado else "",
            **_ensaio(con, ator, quando),
        }
        if not confirmar:
            return r
        quantos = con.execute("SELECT count(*) AS n FROM regra").fetchone()["n"]
        if not antigo and quantos >= MAX_REGRAS:
            raise Invalido(f"Já há {MAX_REGRAS} regras.", "Mude um que não usa mais.")
        con.execute(
            "INSERT INTO regra (id, nome, quando, instrucoes, quem_id, revisor_id, dias, "
            "criado_por, criado_em) VALUES (:id, :nome, :quando, :instrucoes, :quem, :revisor, "
            ":dias, :eu, :agora) ON CONFLICT (nome) DO UPDATE SET quando = :quando, "
            "instrucoes = :instrucoes, quem_id = :quem, revisor_id = :revisor, dias = :dias, "
            "ativo = 1",
            {
                "id": novo_id("reg"),
                "nome": nome,
                "quando": quando,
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
            "mudou regra" if antigo else "criou regra",
            None,
            None,
            {"nome": nome, "quando": quando, "instrucoes": instrucoes, "quem": r["quem"]},
        )
    return r


def _ensaio(con: sqlite3.Connection, ator: Ator, quando: str) -> dict[str, Any]:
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
    leitura = triagem.ativas(con)
    conhecido = _nome(quando) in map(_nome, triagem.reconhece(leitura))
    pegas = [x for x in linhas if _serve(quando, x["teor"], leitura)]
    return {
        "olhadas": len(linhas),
        "pegaria": len(pegas),
        "conhecido": conhecido,
        # nada pego costuma ser nome trocado: "liminar cassada" por "liminar revogada"
        "reconhece": [] if pegas or conhecido else triagem.reconhece(leitura),
        "exemplos": [
            {"data": x["data"], "caso": x["caso"], "trecho": " ".join(x["teor"].split())[:160]}
            for x in pegas[:3]
        ],
    }


def listar(banco: Path, ator: Ator) -> dict[str, Any]:
    if ator.papel not in (*PAPEIS, "agente"):  # as próprias rotinas, cada um vê e cria
        with db.leitura(banco) as con:
            return {"regras": [], "reconhece": [], "ias": [], "ciclos": ciclos.listar(con, ator)}
    _exigir_papel(ator)
    with db.leitura(banco) as con:
        return {
            "ciclos": ciclos.listar(con, ator),
            "regras": [
                dict(x)
                for x in con.execute(
                    "SELECT r.*, q.nome AS quem, v.nome AS quem_confere, "
                    "(SELECT count(*) FROM regra_disparo d WHERE d.regra_id = r.id) AS vezes "
                    "FROM regra r LEFT JOIN pessoa q ON q.id = r.quem_id "
                    "LEFT JOIN pessoa v ON v.id = r.revisor_id ORDER BY r.ativo DESC, r.nome"
                )
            ],
            "reconhece": triagem.reconhece(triagem.ativas(con)),
            "ias": ias.listar(con),
        }


def ligar(banco: Path, ator: Ator, nome: str, ativo: bool) -> dict[str, Any]:
    with db.transacao(banco) as con:
        if dita := ciclos.ligar(con, ator, nome, ativo):
            return {"mensagem": dita}
        _exigir_papel(ator)
        if not con.execute(
            "UPDATE regra SET ativo = ? WHERE nome = ?", (int(ativo), nome)
        ).rowcount:
            raise NaoEncontrado(f"Não há regra chamada “{nome}”.")
        acao = "religou regra" if ativo else "pausou regra"
        caderno.evento(con, ator, acao, None, None, {"nome": nome})
    fim = "voltou a valer" if ativo else "está parada. O que ela já pediu continua na fila"
    return {"mensagem": f"A regra “{nome}” {fim}."}


# ---------------------------------------------------------------- disparar


def disparar(con: sqlite3.Connection, ator: Ator, pub_id: str) -> list[str]:
    """Cria a tarefa de cada regra que reconhece a publicação. Devolve o que foi pedido.

    Falha aqui nunca impede a publicação de entrar: a regra é desfeita sozinha e vira alerta."""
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
    leitura = triagem.ativas(con)
    for x in con.execute(
        "SELECT * FROM regra r WHERE ativo = 1 AND NOT EXISTS (SELECT 1 FROM regra_disparo d "
        "WHERE d.regra_id = r.id AND d.nota_id = ?) ORDER BY nome",
        (pub_id,),
    ).fetchall():
        con.execute("SAVEPOINT regra")
        try:
            if _serve(x["quando"], campos["teor"], leitura):
                r.append(_pedir(con, x, pub))
        except Exception as erro:  # perder a publicação custa mais que perder a regra
            con.execute("ROLLBACK TO regra")
            log.exception("regra %s", x["id"]) if not isinstance(erro, ErroPauta) else None
            motivo = erro.mensagem if isinstance(erro, ErroPauta) else "erro interno."
            caderno.evento(con, ator, NAO_RODOU, pub_id, None, {"regra": x["id"], "por": motivo})
            r.append(f"A regra “{x['nome']}” não rodou: {motivo}")
        con.execute("RELEASE regra")
    return r


def _no_ultimo_dia(con: sqlite3.Connection, regra_id: str) -> int:
    desde = datetime.fromisoformat(agora()) - timedelta(days=1)
    return con.execute(
        "SELECT count(*) AS n FROM regra_disparo WHERE regra_id = ? AND quando > ?",
        (regra_id, desde.isoformat(timespec="seconds")),
    ).fetchone()["n"]


def _pedir(con: sqlite3.Connection, x: sqlite3.Row, pub: sqlite3.Row) -> str:
    if _no_ultimo_dia(con, x["id"]) >= MAX_POR_DIA:
        raise Invalido(
            f"passou de {MAX_POR_DIA} pedidos em um dia. Deixe o `quando` mais específico."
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
        origem=f"regra {x['nome']}",
        servico=False,
    )
    con.execute(
        "INSERT INTO regra_disparo VALUES (?, ?, ?, ?)", (x["id"], pub["id"], t["id"], agora())
    )
    return f"Regra “{x['nome']}”: pedido a {pessoas.nomes(con)[quem_id]}."


def _pode_receber(con: sqlite3.Connection, quem: Ator, caso_id: str, sigiloso: bool) -> bool:
    if quem.papel == "agente":  # a IA ganha o acesso com a tarefa; a caso sigiloso, nunca
        return not sigiloso and ias.ficha(con, quem.pessoa_id) is not None
    # quem a regra escolheu entra na equipe do caso ao receber a tarefa (R-191)
    return avisos.enxerga(con, quem.pessoa_id, caso_id) or (
        not sigiloso and quem.papel in PODEM_VER_TUDO
    )


def revisor(con: sqlite3.Connection, tarefa_id: str) -> str | None:
    """Quem a regra mandou conferir esta tarefa."""
    x = con.execute(
        "SELECT r.revisor_id FROM regra_disparo d JOIN regra r ON r.id = d.regra_id "
        "WHERE d.tarefa_id = ?",
        (tarefa_id,),
    ).fetchone()
    return x["revisor_id"] if x else None


def alertas(con: sqlite3.Connection) -> list[str]:
    """Regra que deixou de pedir, nos últimos 7 dias: em silêncio, ninguém daria falta."""
    desde = datetime.fromisoformat(agora()) - timedelta(days=7)
    return [
        f"A regra “{x['nome']}” deixou de pedir em {x['n']} publicação(ões) nos últimos 7 dias: "
        f"{x['por']}"
        for x in con.execute(
            "SELECT r.nome, count(*) AS n, max(json_extract(e.depois_json, '$.por')) AS por "
            "FROM evento e JOIN regra r ON r.id = json_extract(e.depois_json, '$.regra') "
            "WHERE e.acao = ? AND e.quando > ? AND r.ativo = 1 GROUP BY r.id ORDER BY r.nome",
            (NAO_RODOU, desde.isoformat(timespec="seconds")),
        )
    ]
