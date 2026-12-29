"""O escritório de laboratório: as IAs que testam usam a produção e limpam depois (R-350).

Nasce assim, com a equipe inventada da demonstração, e nenhum escritório vira laboratório depois:
a limpeza não pode alcançar dado de cliente. São três travas: a ficha na pasta, escrita só na
criação; o código dela, que tem de ser o do banco; e a equipe, que tem de ser a inventada.
"""

import json
import sqlite3
import tempfile
import threading
from pathlib import Path
from typing import Any

from prumo import db, demonstracao, diario, ensaio
from prumo.acesso import Ator, exigir_decisao
from prumo.erros import Invalido, SemPermissao
from prumo.relogio import agora, local

FICHA = "laboratorio.json"
NOME = "Laboratório"
_um_por_vez = threading.Lock()


def montar(banco: Path, trocas: dict[str, str] | None = None) -> dict[str, str]:
    """Banco novo e já migrado, com a linha de `casa`: põe a equipe e o trabalho. Devolve as
    chaves, por pessoa: só aparecem aqui."""
    with db.leitura(banco) as con:
        codigo = con.execute("SELECT codigo FROM casa").fetchone()["codigo"]
        if con.execute("SELECT 1 FROM pessoa").fetchone():
            raise Invalido("Só um escritório novo pode ser de laboratório.", regra="R-350")
    trocas = trocas or {}
    gente, chaves = demonstracao.criar_equipe(banco, trocas=trocas)
    demonstracao.popular(banco, gente, trocas)
    ficha = {"codigo": codigo, "equipe": {c: a.pessoa_id for c, a in gente.items()}}
    if trocas:  # quem recomeça recebe os mesmos nomes
        ficha["trocas"] = trocas
    (banco.parent / FICHA).write_text(json.dumps(ficha), "utf-8")
    return {trocas.get(nome, nome): chaves[c] for c, nome, *_ in demonstracao.EQUIPE}


def _trocas(banco: Path) -> dict[str, str]:
    return json.loads((Path(banco).parent / FICHA).read_text("utf-8")).get("trocas", {})


def equipe(banco: Path) -> dict[str, str]:
    """Quem é quem, se isto é um laboratório. Vazio: é um escritório de verdade."""
    try:
        ficha = json.loads((Path(banco).parent / FICHA).read_text("utf-8"))
        codigo, gente = ficha["codigo"], dict(ficha["equipe"])
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    with db.leitura(banco) as con:
        x = con.execute("SELECT codigo FROM casa").fetchone()
        inventados = {
            p["id"]
            for p in con.execute("SELECT id, email FROM pessoa")
            if (p["email"] or "").endswith(diario.DEMO)
        }
    # a equipe inteira sumiu ou é outra: trocaram o banco da pasta
    return gente if x and x["codigo"] == codigo and set(gente.values()) <= inventados else {}


def grupo(banco: Path) -> int:
    """Zero: escritório de verdade. Os inventados só se veem dentro do mesmo grupo: cada teste cego
    tem o seu, e o laboratório comum é o 1."""
    if dela := ensaio.ficha(banco):
        return dela["n"] + 1
    return int(bool(equipe(banco)))


def recomecar(banco: Path, ator: Ator, confirmar: bool = False) -> dict[str, Any]:
    """Apaga o que os testes fizeram e põe a demonstração de volta, com as datas de hoje. As
    conexões da equipe inventada continuam; as de quem entrou depois, não."""
    exigir_decisao(ator)
    if ator.papel != "socio":
        raise SemPermissao("Quem recomeça o laboratório é o sócio.", regra="R-350")
    gente = equipe(banco)
    if not gente:
        raise SemPermissao(
            "Isto só existe no escritório de laboratório. Nada foi apagado.", regra="R-350"
        )
    if not confirmar:
        return _o_que_some(banco)
    with _um_por_vez, tempfile.TemporaryDirectory(prefix="prumo-lab-") as pasta:
        novo = Path(pasta) / "novo.db"
        db.migrar(novo)
        _trazer(novo, banco, gente)
        with db.leitura(novo) as de, db.leitura(banco) as para:
            de.backup(para)  # de uma vez: quem lê no meio ainda vê o de antes, inteiro
    return {
        "mensagem": "O laboratório recomeçou: a demonstração está como nova, com as datas de hoje. "
        "As conexões continuam. Links de tela e códigos de notas antigos deixaram de valer."
    }


def _o_que_some(banco: Path) -> dict[str, Any]:
    with db.leitura(banco) as con:
        x = con.execute(
            "SELECT e.quando, p.nome FROM evento e LEFT JOIN pessoa p ON p.id = e.pessoa_id "
            "ORDER BY e.id DESC LIMIT 1"
        ).fetchone()
        quantas = con.execute("SELECT count(*) FROM nota").fetchone()[0]
    ultima = (
        f" A última gravação foi de {x['nome'] or 'um robô'}, {local(x['quando'])}." if x else ""
    )
    return {
        "mensagem": f"Ainda não apaguei nada. Somem as {quantas} notas daqui, e volta a "
        f"demonstração.{ultima} Há outra IA testando agora? Se não, chame com `confirmar`."
    }


def _trazer(novo: Path, banco: Path, gente: dict[str, str]) -> None:
    """Da casa de agora fica só o que não é teste: o código, o plano, as cópias, a medição de erros
    e as conexões da equipe. As pessoas voltam como eram, mesmo a que um teste desligou."""
    con = db.conectar(novo)
    try:
        con.execute("ATTACH ? AS viva", (str(banco),))
        con.execute("PRAGMA foreign_keys = OFF")
        for tabela in ("casa", "plano"):
            con.execute(f"INSERT OR REPLACE INTO {tabela} SELECT * FROM viva.{tabela}")
    finally:
        con.close()
    trocas = _trocas(banco)
    atores, _ = demonstracao.criar_equipe(novo, gente, trocas)
    demonstracao.popular(novo, atores, trocas)
    con = db.conectar(novo)
    try:
        con.execute("ATTACH ? AS viva", (str(banco),))
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM token")  # as que a criação da equipe fez: ninguém as viu
        con.execute("DELETE FROM medida")  # as da criação da equipe: valem as de antes
        ids = ", ".join("?" * len(gente))
        for tabela, onde, dados in (
            ("app_ia", "1", ()),
            ("token", f"pessoa_id IN ({ids})", tuple(gente.values())),
            ("renovacao", f"pessoa_id IN ({ids})", tuple(gente.values())),
            ("link", f"modelo = 'convite' AND pessoa_id IN ({ids})", tuple(gente.values())),
            ("copia", "1", ()),
            ("uso_mcp", "1", ()),
            ("medida", "1", ()),
        ):
            con.execute(f"INSERT INTO {tabela} SELECT * FROM viva.{tabela} WHERE {onde}", dados)
        con.execute(
            "INSERT INTO evento (quando, pessoa_id, via, acao, depois_json) "
            "VALUES (?, ?, 'ia', 'recomeçou o laboratório', '{}')",
            (agora(), gente["ana"]),
        )
        con.execute("COMMIT")
    except sqlite3.Error:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()
