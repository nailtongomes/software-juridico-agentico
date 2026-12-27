"""O que mexeram com a pessoa e não é de uma nota: papel, OAB, e-mail, acesso, sigilo, trabalho que
passou para outro (R-390 e R-391).

Ninguém descobre depois que algo mudou no próprio cadastro. O que abre ou fecha a porta vai também
ao e-mail do cadastro, tenha a pessoa ligado os avisos ou não: é a prova de que foi ela, e o caminho
de volta se não foi.
"""

import json
import sqlite3
from typing import Any

from temis.acesso import Ator
from temis.ids import novo_id
from temis.relogio import agora

AVISOU = "avisou"
MOSTRA = 20


def anotar(
    con: sqlite3.Connection,
    ator: Ator | None,
    acao: str,
    depois: dict[str, Any],
    nota_id: str | None = None,
) -> int:
    """Uma linha do histórico. Sem `ator`, foi o próprio Têmis."""
    cur = con.execute(
        "INSERT INTO evento (quando, pessoa_id, via, agente, acao, nota_id, depois_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            agora(),
            ator.pessoa_id if ator else None,
            ator.via if ator else "temis",
            (ator.agente or None) if ator else None,
            acao,
            nota_id,
            json.dumps(depois, ensure_ascii=False),
        ),
    )
    return cur.lastrowid or 0


def email_de(con: sqlite3.Connection, pessoa_id: str) -> str | None:
    """O do cadastro; na falta dele, o que a pessoa confirmou para os avisos."""
    x = con.execute(
        "SELECT coalesce(nullif(p.email, ''), (SELECT c.email FROM canal c "
        "WHERE c.pessoa_id = p.id AND c.confirmado_em IS NOT NULL)) AS email "
        "FROM pessoa p WHERE p.id = ?",
        (pessoa_id,),
    ).fetchone()
    return x["email"] if x else None


def avisar(
    con: sqlite3.Connection,
    ator: Ator | None,
    pessoa_id: str,
    texto: str,
    *,
    fora: str = "",
    urgente: bool = False,
    acesso: str = "",
    para_email: str | None = None,
    volta: str | None = None,
    volta_ate: str | None = None,
    so_email: bool = False,
    a_mim: bool = False,
) -> None:
    """`a_mim`: vale também quando quem fez foi a própria pessoa, porque pode não ter sido ela.
    `so_email`: na lista, ela já vê o assunto de outro jeito."""
    if ator and pessoa_id == ator.pessoa_id and not a_mim:
        return
    if so_email and not para_email:
        return
    momento = agora()
    i = novo_id("rec")
    evento = anotar(con, None, AVISOU, {"pessoa": pessoa_id, "recado": i, "texto": texto})
    con.execute(
        "INSERT INTO recado (id, pessoa_id, texto, fora, por, quando, urgente, evento_id, "
        "visto_em, acesso, para_email, volta, volta_ate) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            i,
            pessoa_id,
            texto,
            fora,
            ator.pessoa_id if ator else None,
            momento,
            int(urgente),
            evento,
            momento if so_email else None,
            acesso or None,
            para_email,
            volta,
            volta_ate,
        ),
    )


def aos_socios(
    con: sqlite3.Connection, ator: Ator, texto: str, menos: tuple[str, ...] = ()
) -> None:
    for x in con.execute("SELECT id FROM pessoa WHERE ativo = 1 AND papel = 'socio'").fetchall():
        if x["id"] not in menos:
            avisar(con, ator, x["id"], texto)


def novos(con: sqlite3.Connection, ator: Ator, desde: int | None = None) -> list[dict[str, Any]]:
    """O que a pessoa ainda não disse que viu; com `desde`, o que veio depois daquela linha."""
    return [
        {
            "id": x["id"],
            "texto": x["texto"],
            "quando": x["quando"],
            "urgente": bool(x["urgente"]),
            "nao_fui_eu": bool(x["acesso"]),
            "fora": x["fora"] or "Mexeram no seu cadastro: veja no Têmis",
            "por_email": bool(x["para_email"]),
        }
        for x in con.execute(
            "SELECT * FROM recado WHERE pessoa_id = ? AND visto_em IS NULL AND evento_id > ? "
            "ORDER BY evento_id DESC LIMIT ?",
            (ator.pessoa_id, desde or 0, MOSTRA),
        )
    ]


def vistos(con: sqlite3.Connection, ator: Ator, qual: str | None = None) -> int:
    """Sem `qual`, todos, menos o que pergunta "foi você?": esse só sai com a resposta."""
    return con.execute(
        "UPDATE recado SET visto_em = ? WHERE pessoa_id = ? AND visto_em IS NULL "
        "AND ((? IS NULL AND acesso IS NULL) OR id = ?)",
        (agora(), ator.pessoa_id, qual, qual),
    ).rowcount
