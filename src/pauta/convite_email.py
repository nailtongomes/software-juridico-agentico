"""O convite que o próprio Pauta manda ao e-mail de cada pessoa (R-254 a R-256).

O sócio pede à IA e confere os endereços; a IA nunca vê o link. O que não sai aparece com o motivo,
e o convite que a pessoa já tinha continua valendo.
"""

import json
import re
import secrets
import sqlite3
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pauta import caderno, convites, correio, db, views
from pauta.acesso import Ator
from pauta.config import Config
from pauta.relogio import agora, hoje, local

POR_DIA = 30
ENTRE_ENVIOS = timedelta(minutes=10)
PACIENCIA = 40  # segundos: a IA que pediu está esperando a resposta
VAI, SAIU, NAO_SAIU, TELA, PRONTO = "vai receber", "enviado", "não saiu", "pela tela", "já entrou"
SEM_EMAIL = "falta o e-mail"


def ligado(cfg: Config) -> bool:
    return bool(cfg.email_servidor) and not cfg.demo


def mandar(
    banco: Path,
    ator: Ator,
    cfg: Config,
    gente: list[dict[str, Any]] | None = None,
    confirmar: bool = False,
    pela_tela: bool = False,
    enviar: Callable[[Config, str, str, str], str] | None = None,
) -> dict[str, Any]:
    """Sem `gente`: todos os que ainda não têm convite. Sem `confirmar`, só mostra (R-254).

    `gente` são pessoas como em `montar_equipe`: id (se já existe), nome, papel e email."""
    convites.exigir_socio(ator)
    if not ligado(cfg):
        return {"sem_servidor": True, "itens": []}
    with db.leitura(banco) as con:
        itens = _conferir(con, ator, gente, pela_tela)
    if confirmar:
        _enviar(banco, ator, cfg, itens, enviar or correio.por_smtp)
    return {"sem_servidor": False, "itens": itens, "confirmado": confirmar}


def _conferir(
    con: sqlite3.Connection, ator: Ator, gente: list[dict[str, Any]] | None, pela_tela: bool
) -> list[dict[str, Any]]:
    ligados, abertos = convites.conectados(con), convites.abertos(con)
    itens = []
    for p in gente if gente is not None else convites.pessoas.listar(con):
        if p["papel"] == "agente" or p.get("id") == ator.pessoa_id:
            continue
        if gente is None and (p["id"] in ligados or convites.vale(abertos.get(p["id"]))):
            continue
        x = {"id": p.get("id"), "nome": p["nome"], "email": p["email"], "situacao": VAI}
        ultimo = abertos.get(p.get("id")) or {}
        if not p["email"]:
            x |= {"situacao": SEM_EMAIL, "porque": "peça e grave em `equipe`"}
        elif not pela_tela and p.get("id") in ligados:
            # trocar o e-mail e convidar de novo daria a outro o acesso de quem já usa (R-255)
            x |= {"situacao": PRONTO, "porque": "já conectou a IA; outro aparelho, só pela tela"}
        elif not pela_tela and p["papel"] == "socio":
            x |= {"situacao": TELA, "porque": "sócio vê tudo: quem convida é você, pela tela"}
        elif ultimo.get("email") == p["email"] and _ha_pouco(ultimo["quando"]):
            x |= {"situacao": SAIU, "porque": "saiu há menos de 10 minutos; veja o spam"}
        itens.append(x)
    return itens


def _ha_pouco(quando: str) -> bool:
    return datetime.fromisoformat(agora()) - datetime.fromisoformat(quando) < ENTRE_ENVIOS


def _enviar(
    banco: Path,
    ator: Ator,
    cfg: Config,
    itens: list[dict[str, Any]],
    enviar: Callable[[Config, str, str, str], str],
) -> None:
    comeco, parou = time.monotonic(), ""
    for x in itens:
        if x["situacao"] != VAI:
            continue
        if not parou and time.monotonic() - comeco > PACIENCIA:
            parou = "o servidor de e-mail está lento; peça de novo para mandar os que faltam"
        erro = parou or _um(banco, ator, cfg, x, enviar)
        x |= {"situacao": NAO_SAIU, "porque": erro} if erro else {"situacao": SAIU}
        if erro and erro != correio.RECUSOU_DESTINO:
            parou = erro  # senha, conexão, cota: seria igual para todos


def _um(
    banco: Path,
    ator: Ator,
    cfg: Config,
    x: dict[str, Any],
    enviar: Callable[[Config, str, str, str], str],
) -> str:
    """O convite nasce fechado e só abre depois que o e-mail saiu: se cair no meio, nada vale."""
    token = secrets.token_urlsafe(24)
    with db.transacao(banco) as con:
        n = con.execute(
            "SELECT count(*) AS n FROM link WHERE modelo = 'convite' AND criado_em >= ? "
            "AND json_extract(parametros, '$.email') IS NOT NULL",
            ((datetime.fromisoformat(agora()) - timedelta(days=1)).isoformat(timespec="seconds"),),
        ).fetchone()["n"]
        if n >= POR_DIA:
            return f"o limite é de {POR_DIA} convites por e-mail por dia; use a tela Equipe"
        convites.guardar(con, ator, x["id"], token, "total", x["email"], aberto=False)
    url = cfg.url_publica.rstrip("/") + views.MODELOS["convite"].format(token=token)
    if erro := enviar(cfg, x["email"], *escrever(cfg, ator.nome, x["nome"], url)):
        with db.transacao(banco) as con:
            con.execute(
                "UPDATE link SET parametros = json_set(parametros, '$.erro', ?) WHERE hash = ?",
                (erro, convites.sha(token)),
            )
        return erro
    with db.transacao(banco) as con:
        convites.abrir(con, x["id"], token)
        caderno.evento(
            con,
            ator,
            "convidou",
            None,
            None,
            {"pessoa": x["id"], "acesso": "total", "email": x["email"]},
        )
    return ""


def _so_nome(nome: str) -> str:
    """O nome vem da conversa: sem isto, daria para pôr um endereço no e-mail que o Pauta manda."""
    return " ".join(re.sub(r"[^\w\s'’-]|_", " ", nome).split())[:60]


def escrever(cfg: Config, de: str, para: str, url: str) -> tuple[str, str]:
    de, para = _so_nome(de), _so_nome(para)
    return (
        f"{de} convidou você para o Pauta",
        f"Oi, {para.split()[0] if para else 'tudo bem'}!\n\n"
        f"{de} convidou você para o Pauta, o caderno de trabalho de {cfg.escritorio}. Com ele, a "
        "IA que você já usa passa a saber dos seus casos, prazos e tarefas.\n\n"
        f"Abra no aparelho em que você usa a sua IA. A página mostra o passo a passo:\n{url}\n\n"
        "O link é só seu e vale 7 dias. Não encaminhe: quem abrir entra como você.\n"
        f"Não esperava este convite? Fale com {de.split()[0] if de else 'o escritório'} antes de "
        "abrir.",
    )


def frase(itens: list[dict[str, Any]]) -> str:
    """O resultado para a tela."""
    foram = [x["nome"] for x in itens if x["situacao"] == SAIU]
    nao = [f"{x['nome']}: {x['porque']}" for x in itens if x["situacao"] == NAO_SAIU]
    nao += [f"{x['nome']}: {SEM_EMAIL}" for x in itens if x["situacao"] == SEM_EMAIL]
    r = f"Convite enviado a {', '.join(foram)}." if foram else ""
    return f"{r} Não saiu para {'; '.join(nao)}.".strip() if nao else r or "Ninguém a convidar."


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Todo sócio vê hoje para onde foram os convites pedidos a uma IA: ela pode ter sido enganada
    por um texto que leu (R-255)."""
    if ator.papel != "socio":
        return []
    foram = [
        json.loads(x["depois_json"]) | {"nome": x["nome"]}
        for x in con.execute(
            "SELECT e.quando, e.depois_json, p.nome FROM evento e JOIN pessoa p "
            "ON p.id = json_extract(e.depois_json, '$.pessoa') "
            "WHERE e.nota_id IS NULL AND e.acao = 'convidou' AND e.via != 'link' "
            "AND json_extract(e.depois_json, '$.email') IS NOT NULL AND e.quando >= ? "
            "ORDER BY e.id DESC LIMIT 40",
            ((datetime.fromisoformat(agora()) - timedelta(days=1)).isoformat(timespec="seconds"),),
        )
        if local(x["quando"])[:10] == hoje().isoformat()
    ]
    if not foram:
        return []
    quem = ", ".join(dict.fromkeys(f"{x['nome']} ({x['email']})" for x in foram))
    return [f"Convite enviado hoje por e-mail: {quem}. Endereço errado? Tire o acesso na Equipe."]
