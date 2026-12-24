"""SQLite com WAL: um arquivo por escritório.

Cada operação abre a própria conexão (barato no SQLite) e roda numa transação. As migrações são
arquivos SQL numerados em `migracoes/`, aplicados em ordem e registrados em `user_version`.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from pathlib import Path


def conectar(caminho: Path) -> sqlite3.Connection:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho, timeout=15, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 15000")
    return con


@contextmanager
def transacao(caminho: Path) -> Iterator[sqlite3.Connection]:
    """Transação de escrita (BEGIN IMMEDIATE evita o 'database is locked' no meio)."""
    con = conectar(caminho)
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    finally:
        con.close()


@contextmanager
def leitura(caminho: Path) -> Iterator[sqlite3.Connection]:
    con = conectar(caminho)
    try:
        yield con
    finally:
        con.close()


@contextmanager
def copia_em_memoria(caminho: Path) -> Iterator[sqlite3.Connection]:
    """Cópia descartável: o ensaio grava à vontade e ninguém espera por ele."""
    copia = sqlite3.connect(":memory:", isolation_level=None)
    try:
        with leitura(caminho) as con:
            con.backup(copia)
        copia.row_factory = sqlite3.Row
        copia.execute("BEGIN")
        yield copia
    finally:
        copia.close()


def _migracoes() -> list[tuple[int, str]]:
    pasta = resources.files("pauta") / "migracoes"
    itens = []
    for arq in pasta.iterdir():
        if arq.name.endswith(".sql"):
            itens.append((int(arq.name.split("_", 1)[0]), arq.read_text(encoding="utf-8")))
    return sorted(itens)


def ultima_versao() -> int:
    return _migracoes()[-1][0]


def migrar(caminho: Path) -> int:
    """Aplica as migrações pendentes e devolve a versão do banco."""
    con = conectar(caminho)
    try:
        atual = con.execute("PRAGMA user_version").fetchone()[0]
        for numero, sql in _migracoes():
            if numero > atual:
                try:
                    con.executescript(
                        f"BEGIN IMMEDIATE; {sql}; PRAGMA user_version = {numero}; COMMIT;"
                    )
                except sqlite3.OperationalError:
                    if con.in_transaction:
                        con.execute("ROLLBACK")
                    # outro processo pode ter aplicado a mesma, ao subir junto
                    if con.execute("PRAGMA user_version").fetchone()[0] < numero:
                        raise
                atual = numero
        return atual
    finally:
        con.close()
