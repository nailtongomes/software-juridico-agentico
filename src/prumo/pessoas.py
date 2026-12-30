"""Equipe e tokens. Um token por conexão; a IA usa o token da pessoa (R-41).

O token só aparece uma vez, na criação. No banco fica o sha256 dele e um prefixo para
identificar e revogar.
"""

import contextlib
import hashlib
import json
import re
import sqlite3
import unicodedata
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from prumo import chaves, db, limites
from prumo.acesso import NIVEIS, PAPEIS, PODEM_VER_TUDO, VIAS, Ator
from prumo.erros import Invalido, NaoAutenticado, NaoEncontrado, SemEspaco
from prumo.ids import novo_id
from prumo.relogio import agora


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def criar_pessoa(
    banco: Path, nome: str, papel: str, email: str | None = None, oab: str | None = None
) -> dict[str, Any]:
    if papel not in PAPEIS:
        raise Invalido(f"Papel '{papel}' não existe.", f"Papéis: {', '.join(PAPEIS)}.")
    if not nome.strip():
        raise Invalido("A pessoa precisa de um nome.")
    pessoa = {
        "id": novo_id("pes"),
        "nome": nome.strip(),
        "email": (email or "").strip().lower() or None,
        "oab": oab,
        "papel": papel,
    }
    with db.transacao(banco) as con:
        limites.exigir_vaga(con)
        try:
            con.execute(
                "INSERT INTO pessoa (id, nome, email, oab, papel, ve_tudo, criada_em) "
                "VALUES (:id, :nome, :email, :oab, :papel, :ve_tudo, :agora)",
                {**pessoa, "ve_tudo": padrao_de_quem_entra(con, papel), "agora": agora()},
            )
        except sqlite3.IntegrityError:
            raise Invalido(f"Já existe alguém com o e-mail {pessoa['email']}.") from None
    return pessoa


def criar_token(banco: Path, pessoa_id: str, escopo: str = "total", nome: str = "") -> str:
    if escopo not in NIVEIS:
        raise Invalido(f"Escopo é um destes: {', '.join(NIVEIS)}.")
    with db.transacao(banco) as con:
        if not con.execute("SELECT 1 FROM pessoa WHERE id = ?", (pessoa_id,)).fetchone():
            raise NaoEncontrado(f"Não encontrei a pessoa {pessoa_id}.")
        return criar_token_em(con, pessoa_id, escopo, nome)


def criar_token_em(con: sqlite3.Connection, pessoa_id: str, escopo: str, nome: str) -> str:
    token = chaves.nova(con, "prumo_", 32)
    con.execute(
        "INSERT INTO token (hash, prefixo, pessoa_id, nome, escopo, criado_em) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (_hash(token), chaves.comeco(token), pessoa_id, nome, escopo, agora()),
    )
    return token


def revogar_token(banco: Path, prefixo: str) -> int:
    with db.transacao(banco) as con:
        cur = con.execute(
            "UPDATE token SET revogado_em = ? WHERE prefixo = ? AND revogado_em IS NULL",
            (agora(), prefixo),
        )
        return cur.rowcount


def _anotar_uso(banco: Path, chave: str, ultimo: str | None) -> None:
    """De minuto em minuto: gravar a cada chamada punha todo mundo na fila de escrita."""
    momento = agora()
    if ultimo and ultimo[:16] == momento[:16]:
        return
    # é só uma anotação: com a fila ou o disco cheios, a pessoa não espera por ela (R-414)
    with (
        contextlib.suppress(sqlite3.Error, SemEspaco),
        db.transacao(banco, sem_teto=True, espera=db.ANOTACAO) as con,
    ):
        con.execute("UPDATE token SET ultimo_uso = ? WHERE hash = ?", (momento, chave))


def autenticar(banco: Path, token: str | None, via: str) -> Ator:
    if via not in VIAS:
        raise ValueError(via)
    if not token:
        raise NaoAutenticado(
            "Falta o token.",
            "Conecte a IA pelo convite que o sócio enviou.",
        )
    with db.leitura(banco) as con:
        linha = con.execute(
            "SELECT t.hash, t.prefixo, t.nome AS agente, t.escopo, t.ultimo_uso, p.id, p.nome, "
            "p.papel "
            "FROM token t JOIN pessoa p ON p.id = t.pessoa_id "
            "WHERE t.hash = ? AND t.revogado_em IS NULL AND p.ativo = 1 "
            "AND (t.expira_em IS NULL OR t.expira_em > ?)",
            (_hash(token), datetime.now(UTC).isoformat(timespec="seconds")),
        ).fetchone()
        if not linha:
            raise NaoAutenticado("Token inválido ou revogado.", "Peça um convite novo ao sócio.")
    _anotar_uso(banco, linha["hash"], linha["ultimo_uso"])
    # o nome do programa vem de fora: uma linha só, sem marcação
    agente = " ".join(re.sub(r"[`*_<>\[\]]", "", linha["agente"] or "").split())[:80]
    agente = agente or f"conexão {linha['prefixo']}"
    return Ator(linha["id"], linha["nome"], linha["papel"], linha["escopo"], via, agente)


def listar(con: sqlite3.Connection) -> list[dict[str, Any]]:
    linhas = con.execute(
        "SELECT id, nome, email, oab, papel, ve_tudo FROM pessoa WHERE ativo = 1 ORDER BY nome"
    ).fetchall()
    return [dict(linha) for linha in linhas]


NAO_ADVOGA = "nao advoga"


def nao_advogam(con: sqlite3.Connection) -> set[str]:
    """Quem só administra: já disse uma vez, e não se cobra a OAB de novo (R-498)."""
    return {
        x["pessoa"]
        for x in con.execute(
            "SELECT json_extract(depois_json, '$.pessoa') AS pessoa FROM evento WHERE acao = ?",
            (NAO_ADVOGA,),
        )
    }


def e_da_equipe(con: sqlite3.Connection, nome: str) -> bool:
    """O cliente é alguém da casa: causa própria."""
    return normalizar(nome) in {normalizar(p["nome"]) for p in listar(con)}


def padrao_de_quem_entra(con: sqlite3.Connection, papel: str) -> int:
    """Só os próprios casos. Onde um sócio já abriu para todos, quem chega também vê (R-190)."""
    x = con.execute(
        "SELECT count(*) AS n, min(ve_tudo) AS todos FROM pessoa "
        "WHERE ativo = 1 AND papel IN (SELECT value FROM json_each(?))",
        (json.dumps(PODEM_VER_TUDO),),
    ).fetchone()
    return int(papel in PODEM_VER_TUDO and x["n"] > 0 and x["todos"] == 1)


def ve_tudo(con: sqlite3.Connection, pessoa_id: str) -> bool:
    """Um sócio abriu para esta pessoa todos os casos não sigilosos (R-190)."""
    x = con.execute("SELECT ve_tudo FROM pessoa WHERE id = ?", (pessoa_id,)).fetchone()
    return bool(x and x["ve_tudo"])


def so_os_seus(con: sqlite3.Connection, ator: Ator) -> bool:
    """A pessoa só alcança os casos em que está: o que ela não acha pode existir."""
    return ator.papel in PODEM_VER_TUDO and not ve_tudo(con, ator.pessoa_id)


TRATAMENTO = ("dr", "dra", "doutor", "doutora", "sr", "sra")
MENOR_APELIDO = 3  # "Edu" é Eduardo; "IA" não é Carla Dias


def _por_nome(gente: Iterable[Any], dito: str) -> list[Any]:
    """Quem tem as palavras ditas no nome. Palavra inteira vale mais que começo de palavra, e meio
    de palavra não vale: "Ana" não é Juliana, nem "IA" é Dias (R-402)."""
    ditas = [p for p in re.findall(r"[^\W_]+", normalizar(dito)) if p not in TRATAMENTO]
    if not ditas:
        return []
    gente = [(x, re.findall(r"[^\W_]+", normalizar(x["nome"]))) for x in gente]
    formas: tuple[Callable[[list[str]], bool], ...] = (
        lambda nome: nome == ditas,
        lambda nome: all(p in nome for p in ditas),
        lambda nome: all(
            p in nome or (len(p) >= MENOR_APELIDO and any(n.startswith(p) for n in nome))
            for p in ditas
        ),
    )
    for serve in formas:
        if achados := [x for x, nome in gente if serve(nome)]:
            return achados
    return []


def resolver(con: sqlite3.Connection, referencia: str, eu: str = "") -> str:
    """Aceita id, e-mail ou nome (sem acento e sem caixa) e devolve o id da pessoa ativa.

    `eu`: quem fala, para "eu" e "mim" valerem."""
    ref = referencia.strip()
    if eu and normalizar(ref) in ("eu", "mim"):
        return eu
    linha = con.execute(
        "SELECT id FROM pessoa WHERE ativo = 1 AND (id = ? OR email = lower(?))", (ref, ref)
    ).fetchone()
    if linha:
        return linha["id"]
    achados = _por_nome(listar(con), ref)
    if len(achados) == 1:
        return achados[0]["id"]
    if len(achados) > 1:
        nomes = ", ".join(f"{p['nome']} ({p['id']})" for p in achados)
        raise Invalido(f"'{referencia}' pode ser mais de uma pessoa: {nomes}.", "Use o id.")
    antigas = con.execute("SELECT id, nome FROM pessoa WHERE ativo = 0").fetchall()
    for x in [x for x in antigas if x["id"] == ref] or _por_nome(antigas, ref):
        raise NaoEncontrado(
            f"{x['nome']} não está mais na equipe: não recebe trabalho.",
            "Escolha outra pessoa. Voltou ao escritório: um sócio usa `montar_escritorio` com "
            "`saiu` false.",
            regra="R-318",
        )
    raise NaoEncontrado(
        f"Não encontrei ninguém da equipe como '{referencia}'.",
        "Use a ferramenta `equipe` para ver os nomes e ids.",
    )


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def emails(texto: str | None) -> list[str]:
    return [e.lower().rstrip(".") for e in _EMAIL.findall(texto or "")]


def remetente(texto: str | None) -> str:
    """O endereço de quem mandou. O nome antes dele é livre: "ana@x.com" <golpe@y.com> é golpe."""
    texto = (texto or "").strip()
    if m := re.search(r"<([^<>]*)>\s*$", texto):
        texto = m[1]
    achados = emails(texto)
    return achados[0] if len(achados) == 1 else ""


def whatsapp(telefone: str | None) -> str:
    """Número no formato do WhatsApp; na dúvida, vazio: a pessoa escolhe o contato."""
    n = re.sub(r"\D", "", telefone or "").lstrip("0")
    if len(n) in (10, 11):
        return "55" + n
    return n if len(n) in (12, 13) and n.startswith("55") else ""


def nomes(con: sqlite3.Connection) -> dict[str, str]:
    return {linha["id"]: linha["nome"] for linha in con.execute("SELECT id, nome FROM pessoa")}
