"""Desfazer de uma vez o que uma pessoa fez num período (R-394).

"Desfaz o que a Ana fez ontem depois das 18h": o Prumo mostra antes o que volta e o que não volta, e
só grava com o ok. O que outra pessoa mexeu depois fica como está, numa lista: a mudança dela pode
ter partido do que se quer desfazer. Nada se apaga, e isto também se desfaz do mesmo jeito.
"""

import json
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from prumo import caderno, catalogo, db, esteira, pessoas, recados, wiki
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.erros import Conflito, ErroPrumo, Invalido, SemPermissao
from prumo.relogio import FUSO, agora, local

PEDIDO = re.compile(r"(?P<quem>.+?)\s+desde\s+(?P<de>\S+)(?:\s+at[ée]\s+(?P<ate>\S+))?", re.I)
VOLTOU = "desfez em bloco"
SAIU = "sai da agenda"
MAX_DIAS, MAX_NOTAS = 31, 500
SO_LEU = caderno.NAO_MUDA
# têm a sua própria volta, inteira, pelo id
EM_LOTE = ("importou", "desfez_importacao", "arrumou", "juntou a outra", "juntou outra fonte")


def e_pedido(ident: str) -> bool:
    return bool(PEDIDO.fullmatch(ident.strip()))


def desfazer(banco: Path, ator: Ator, pedido: str, gravar: bool = False) -> dict[str, Any]:
    """`pedido`: "Ana desde 2026-12-26T18:00", com ou sem "até …". Sem `gravar`, só mostra."""
    m = PEDIDO.fullmatch(pedido.strip())
    de, ate = _momento(m["de"]), _momento(m["ate"], fim=True) if m["ate"] else agora()
    if ate < de or datetime.fromisoformat(ate) - datetime.fromisoformat(de) > timedelta(MAX_DIAS):
        raise Invalido(f"O período vai de alguns minutos a {MAX_DIAS} dias.", regra="R-394")
    if gravar:
        exigir_decisao(ator)
    with db.transacao(banco) as con:
        quem = pessoas.resolver(con, m["quem"], ator.pessoa_id)
        if quem != ator.pessoa_id and ator.papel not in ("socio", "controladoria"):
            raise SemPermissao(
                "O que outra pessoa fez, só um sócio ou a controladoria desfaz de uma vez.",
                "O que é seu, você desfaz: diga o seu nome e desde quando.",
                regra="R-394",
            )
        nome = pessoas.nomes(con)[quem]
        con.execute("SAVEPOINT ensaio")
        voltam, ficam, fora = _desfazer(con, ator, quem, de, ate)
        if not gravar:
            con.execute("ROLLBACK TO ensaio")
        con.execute("RELEASE ensaio")
        if gravar and voltam:
            recados.avisar(
                con,
                ator,
                quem,
                f"{ator.nome} voltou a como estavam {len(voltam)} item(ns) que você mudou entre "
                f"{_dizer(de)} e {_dizer(ate)}. O histórico de cada um mostra o que mudou.",
                urgente=True,
            )
            texto = f"{ator.nome} desfez o que {nome} mudou desde {_dizer(de)}: {len(voltam)}."
            recados.aos_socios(con, ator, texto, (quem,))
    return {
        "nome": nome,
        "de": _dizer(de),
        "ate": _dizer(ate),
        "voltam": voltam,
        "ficam": ficam,
        "da_equipe": fora,
        "gravado": gravar,
        "pedido": pedido.strip(),
    }


MAX_POR_VEZ = 50


def itens(banco: Path, ator: Ator, ids: list[str]) -> dict[str, Any]:
    """Desfaz o que se fez em cada um: o destino da publicação, o prazo ou a tarefa que entrou, a
    conferência ou a última mudança. Um que não volta não segura os outros (R-462)."""
    ids = list(dict.fromkeys(ids))
    if not 1 <= len(ids) <= MAX_POR_VEZ:
        raise Invalido(f"São de 1 a {MAX_POR_VEZ} por vez.", regra="R-462")
    exigir_decisao(ator)
    voltam, ficam = [], []
    with db.transacao(banco) as con:
        for i in ids:
            con.execute("SAVEPOINT um")
            try:
                voltam.append({"id": i, "mensagem": _um(con, ator, i)})
            except ErroPrumo as erro:
                if len(ids) == 1:
                    raise
                con.execute("ROLLBACK TO um")
                ficam.append({"id": i, "porque": erro.mensagem})
            con.execute("RELEASE um")
    return {"voltam": voltam, "ficam": ficam}


def _um(con: sqlite3.Connection, ator: Ator, nota_id: str) -> str:
    if voltou := caderno.devolver_tirada(con, ator, nota_id):
        return voltou["mensagem"]
    linha = caderno.nota_visivel(con, ator, nota_id)
    ultima = con.execute(
        "SELECT * FROM evento WHERE nota_id = ? "
        f"AND acao NOT IN ({', '.join('?' * len(SO_LEU))}) ORDER BY id DESC LIMIT 1",
        (nota_id, *SO_LEU),
    ).fetchone()
    acao, de = (ultima["acao"], ultima["pessoa_id"]) if ultima else ("", "")
    publicacao = linha["tipo"] == "publicacao" and acao != "atualizou"
    if not publicacao and acao not in ("registrou", "validou", "conferiu"):
        return caderno.desfazer_em(con, ator, nota_id)["mensagem"]
    origem = json.loads(linha["campos_json"]).get("origem") or ""
    if linha["tipo"] == "compromisso" and origem.startswith("pub_"):
        # a audiência que a publicação marcou: quem volta é a publicação, e ela a leva junto
        linha, publicacao = caderno.nota_visivel(con, ator, origem), True
    if linha["tipo"] != "prazo" and not publicacao:
        raise Invalido("Isto se tira com `decidir` descartar.", regra="R-385")
    if de != ator.pessoa_id and ator.papel not in ("socio", "controladoria"):
        raise SemPermissao(
            "Foi outra pessoa que fez.",
            "Quem fez, um sócio ou a controladoria desfaz.",
            regra="R-462",
        )
    if publicacao:
        esteira.desfazer_destino(con, ator, linha, "destino desfeito")
        return f"{linha['titulo']}: voltou a esperar destino."
    if acao == "registrou":
        _tirar(con, ator, linha)
        return f"{linha['titulo']}: saiu da agenda."
    era = {k: v for k, v in json.loads(ultima["antes_json"] or "{}").items() if k[0] != "_"}
    if json.loads(linha["campos_json"])["situacao"] != "conferido":
        raise Conflito("Este prazo já foi adiante.", "Reabra com `encerrar` se for erro.")
    caderno.aplicar_mudanca(
        con, ator, linha, era, liberar=tuple(era), acao=VOLTOU, conferir_papel=False
    )
    return f"{linha['titulo']}: a data volta a esperar conferência."


def _momento(texto: str, fim: bool = False) -> str:
    try:
        x = datetime.fromisoformat(texto)
    except ValueError:
        raise Invalido(
            f"Não entendi “{texto}”.", "Use 2026-12-26 ou 2026-12-26T18:00.", regra="R-394"
        ) from None
    if fim and len(texto) == 10:
        x += timedelta(days=1)
    x = x if x.tzinfo else x.replace(tzinfo=FUSO)
    padrao = datetime.fromisoformat(agora()).tzinfo
    return x.astimezone(padrao).isoformat(timespec="seconds")


def _dizer(quando: str) -> str:
    aqui = local(quando)
    return f"{aqui[8:10]}/{aqui[5:7]} às {aqui[11:16]}"


def _desfazer(
    con: sqlite3.Connection, ator: Ator, quem: str, de: str, ate: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    por_nota: dict[str, list[sqlite3.Row]] = {}
    da_equipe = []
    for x in con.execute(
        "SELECT * FROM evento WHERE pessoa_id = ? AND quando >= ? AND quando <= ? ORDER BY id DESC",
        (quem, de, ate),
    ).fetchall():
        if x["nota_id"]:
            if x["acao"] not in SO_LEU:
                por_nota.setdefault(x["nota_id"], []).append(x)
        elif x["acao"] in DA_EQUIPE:
            da_equipe.append(f"{_dizer(x['quando'])}: {DA_EQUIPE[x['acao']]}")
    if len(por_nota) > MAX_NOTAS:
        raise Conflito(
            f"São {len(por_nota)} itens: é muito para uma vez.",
            "Faça por partes, com um período menor.",
            regra="R-394",
        )
    voltam, ficam, foram = [], [], {}
    clausula, p = clausula_visivel(ator)
    tirada, _ = clausula_visivel(ator, tirada=True)
    # do mais novo ao mais velho: o prazo sai antes do caso que ele segura
    for nota_id, feitos in por_nota.items():
        if nota_id in foram:
            voltam.append({"id": nota_id, "titulo": foram[nota_id], "o_que": "volta à esteira"})
            continue
        linha = con.execute(
            f"SELECT n.* FROM nota n WHERE n.id = :id AND ({clausula} OR {tirada})",
            {**p, "id": nota_id},
        ).fetchone()
        if not linha:
            ficam.append({"id": "", "titulo": "Item que você não vê", "motivo": "peça a um sócio"})
            continue
        con.execute("SAVEPOINT nota")
        try:
            fez = _uma(con, ator, linha, feitos, quem)
            voltam.append({"id": nota_id, "titulo": linha["titulo"], "o_que": fez})
            if linha["tipo"] == "prazo" and fez == SAIU:
                foram |= _publicacao_de(con, linha)
        except ErroPrumo as erro:
            con.execute("ROLLBACK TO nota")
            motivo = erro.mensagem.rstrip(".")
            ficam.append({"id": nota_id, "titulo": linha["titulo"], "motivo": motivo})
        con.execute("RELEASE nota")
    return voltam, ficam, da_equipe


DA_EQUIPE = {
    "mudou na equipe": "mudou um cadastro da equipe",
    "incluiu na equipe": "incluiu alguém na equipe",
    "saiu da equipe": "tirou alguém da equipe",
    "tirou o acesso": "cortou o acesso de alguém",
    "convidou": "gerou um convite",
    "ligou_agente": "ligou uma IA de fora",
}


def _publicacao_de(con: sqlite3.Connection, linha: sqlite3.Row) -> dict[str, str]:
    pub = json.loads(linha["campos_json"]).get("publicacao")
    x = con.execute("SELECT id, titulo FROM nota WHERE id = ?", (pub,)).fetchone()
    return {x["id"]: x["titulo"]} if x else {}


def _uma(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, feitos: list[sqlite3.Row], quem: str
) -> str:
    """Volta uma nota, ou diz por que não. `feitos` vem do mais novo ao mais velho."""
    depois = con.execute(
        "SELECT p.nome FROM evento e LEFT JOIN pessoa p ON p.id = e.pessoa_id WHERE e.nota_id = ? "
        f"AND e.id > ? AND e.pessoa_id IS NOT ? AND e.acao NOT IN ({', '.join('?' * len(SO_LEU))}) "
        "ORDER BY e.id DESC LIMIT 1",
        (linha["id"], feitos[-1]["id"], quem, *SO_LEU),
    ).fetchone()
    if depois:
        raise Conflito(f"{depois['nome'] or 'o próprio Prumo'} mexeu depois")
    acoes = {x["acao"] for x in feitos}
    if acoes & set(EM_LOTE):
        raise Conflito("veio de importação ou de juntada, que se desfaz inteira pelo id dela")
    if "cumpriu" in acoes:
        raise Conflito("o prazo foi cumprido, com comprovante")
    if "registrou" in acoes:
        return _tirar(con, ator, linha)
    t = catalogo.tipo(linha["tipo"])
    if linha["arquivada"]:
        if feitos[0]["acao"] != wiki.TIROU:
            raise Conflito("saiu da vista por outro caminho")
        caderno.devolver_em(con, ator, linha["id"])
        feitos = [x for x in feitos if x["acao"] != wiki.TIROU]
        linha = con.execute("SELECT * FROM nota WHERE id = ?", (linha["id"],)).fetchone()
        if not feitos:
            return "volta para a lista"
    antes, titulo, corpo = {}, None, None
    for x in feitos:
        era = {k: v for k, v in json.loads(x["antes_json"] or "{}").items() if k[0] != "_"}
        titulo = era.pop("titulo", titulo)
        if "corpo_md" in era:
            texto = era.pop("corpo_md")
            atual = linha["corpo_md"] if corpo is None else corpo
            corpo = atual[: texto["letras"]] if isinstance(texto, dict) else texto
        antes |= era
    if not antes and titulo is None and corpo is None:
        raise Conflito("é registro do que aconteceu, e fica no histórico")
    campos = {k: v for k, v in antes.items() if k in t.schema["properties"]}
    r = caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        campos,
        titulo,
        corpo,
        liberar=tuple(t.protegidos),
        acao=VOLTOU,
        avisar=False,
        conferir_papel=False,
        ver_agenda=False,
    )
    if not r["mudou"]:
        raise Conflito("já estava como antes")
    return ", ".join(r["mudou"]).replace("corpo_md", "texto").replace("_", " ")


def _tirar(con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row) -> str:
    """O que a pessoa criou sai da vista, se for do que se tira. O prazo que veio de publicação a
    devolve à esteira, que continua a cobrar (R-462)."""
    if linha["arquivada"]:
        raise Conflito("já estava fora da vista")
    if linha["tipo"] == "prazo":
        c = json.loads(linha["campos_json"])
        if c.get("publicacao"):
            esteira.tirar_da_agenda(con, ator, linha, "o cadastro foi desfeito")
            return SAIU
        if c["situacao"] in esteira.ENCERRADO:
            raise Conflito("o prazo já foi encerrado")
        caderno.nada_depende(con, ator, linha)
        caderno.arquivar_em(con, ator, linha["id"], wiki.TIROU)
        return SAIU
    caderno.pode_sair(con, ator, linha)
    caderno.arquivar_em(con, ator, linha["id"], wiki.TIROU)
    return "sai da vista"
