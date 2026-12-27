"""SQLite com WAL: um arquivo por escritório.

Cada operação abre a própria conexão (barato no SQLite) e roda numa transação. As migrações são
arquivos SQL numerados em `migracoes/`, aplicados em ordem e registrados em `user_version`. O
primeiro é o banco inteiro (D-140).
"""

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache, wraps
from importlib import resources
from pathlib import Path
from typing import Any

from temis.erros import Invalido, SemEspaco

_um_ensaio = threading.Lock()
MB = 1_000_000
# antes disso, a consulta de quem vê o quê não cabe no leitor de SQL dele (D-184)
SQLITE_MINIMO = (3, 46, 0)


class _Leitura(sqlite3.Connection):
    """Conexão que guarda o que já contou, enquanto ninguém grava."""

    contas: dict[Any, Any] | None = None
    versao = -1
    fio = 0


# a leitura aberta neste pedido: quem lê dentro dela usa a mesma, e nada se conta duas vezes (D-228)
_aberta: ContextVar[tuple[Path, _Leitura] | None] = ContextVar("leitura", default=None)
RESERVA = 1.25  # da cota do plano: até aqui ainda entram publicação, prazo e agenda (R-245)


def conectar(
    caminho: Path, tipo: type[sqlite3.Connection] = sqlite3.Connection
) -> sqlite3.Connection:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho, timeout=15, isolation_level=None, factory=tipo)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 15000")
    con.execute("PRAGMA journal_size_limit = 32000000")  # o -wal encolhe depois de um pico
    return con


@contextmanager
def transacao(caminho: Path, sem_teto: bool = False) -> Iterator[sqlite3.Connection]:
    """Transação de escrita (BEGIN IMMEDIATE evita o 'database is locked' no meio).

    `sem_teto`: anotação miúda de que a leitura, a saída e o aumento do plano dependem. Com o banco
    cheio, elas têm de funcionar."""
    con = conectar(caminho)
    try:
        if not sem_teto:
            _teto(con)
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException as erro:
        if con.in_transaction:
            con.execute("ROLLBACK")
        if registrar := getattr(erro, "ao_recusar", None):
            con.execute("BEGIN IMMEDIATE")
            registrar(con)
            con.execute("COMMIT")
        if getattr(erro, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL:
            raise SemEspaco(
                "Nada foi gravado: o espaço do Têmis acabou.",
                "Avise a pessoa para falar agora com quem cuida do servidor.",
                regra="R-245",
            ) from None
        raise
    finally:
        con.close()


def _teto(con: sqlite3.Connection) -> None:
    """O próprio SQLite recusa crescer além da reserva, venha a gravação de onde vier."""
    try:
        x = con.execute("SELECT banco_mb FROM plano").fetchone()
    except sqlite3.OperationalError as erro:
        if "no such table" in str(erro):  # banco de versão antiga, antes de `migrar`
            return
        raise
    if x and x["banco_mb"]:
        pagina = con.execute("PRAGMA page_size").fetchone()[0]
        con.execute(f"PRAGMA max_page_count = {int(x['banco_mb'] * MB * RESERVA / pagina)}")


@contextmanager
def leitura(caminho: Path) -> Iterator[sqlite3.Connection]:
    fora = _aberta.get()
    if fora and fora[0] == caminho and fora[1].fio == threading.get_ident():
        yield fora[1]
        return
    con = conectar(caminho, _Leitura)
    assert isinstance(con, _Leitura)
    con.contas, con.fio = {}, threading.get_ident()
    marca = _aberta.set((caminho, con))
    try:
        yield con
    finally:
        _aberta.reset(marca)
        con.close()


def uma_vez[**P, T](conta: Callable[P, T]) -> Callable[P, T]:
    """Conta cara que várias partes da mesma tela pedem. Vale só dentro de uma leitura; gravou
    alguém no meio, conta de novo. Quem recebe não muda o resultado: ele é de todos."""

    @wraps(conta)
    def guardada(*args: P.args, **kwargs: P.kwargs) -> T:
        con, *resto = args
        if not isinstance(con, _Leitura) or con.contas is None or con.in_transaction:
            return conta(*args, **kwargs)
        versao = con.execute("PRAGMA data_version").fetchone()[0] + con.total_changes
        if versao != con.versao:
            con.versao = versao
            con.contas.clear()
        chave = (conta, *resto, *sorted(kwargs.items()))
        if chave not in con.contas:
            con.contas[chave] = conta(*args, **kwargs)
        return con.contas[chave]

    return guardada


@contextmanager
def copia_descartavel(caminho: Path) -> Iterator[sqlite3.Connection]:
    """Cópia descartável: o ensaio grava à vontade e ninguém espera por ele. Uma por vez, e num
    arquivo temporário sem nome, que o SQLite apaga: na memória, um banco grande a esgotaria."""
    with _um_ensaio:
        yield from _descartavel(caminho)


def _descartavel(caminho: Path) -> Iterator[sqlite3.Connection]:
    copia = sqlite3.connect("", isolation_level=None)
    try:
        with leitura(caminho) as con:
            con.backup(copia)
        copia.row_factory = sqlite3.Row
        copia.execute("BEGIN")
        yield copia
    finally:
        copia.close()


@cache
def _migracoes() -> list[tuple[int, str]]:
    pasta = resources.files("temis") / "migracoes"
    itens = []
    for arq in pasta.iterdir():
        if arq.name.endswith(".sql"):
            itens.append((int(arq.name.split("_", 1)[0]), arq.read_text(encoding="utf-8")))
    return sorted(itens)


def ultima_versao() -> int:
    return _migracoes()[-1][0]


def versao_escrita(caminho: Path) -> int | None:
    """A do começo do arquivo, sem abrir o banco: são milhares deles ao subir. None: não é banco.
    Com gravação ainda no `-wal`, pode vir a anterior; nunca uma que ele não tem."""
    with caminho.open("rb") as f:
        cabeca = f.read(64)
    return int.from_bytes(cabeca[60:64]) if cabeca.startswith(b"SQLite format 3") else None


def em_dia(caminho: Path) -> bool:
    return (
        sqlite3.sqlite_version_info >= SQLITE_MINIMO
        and caminho.is_file()
        and versao_escrita(caminho) == ultima_versao()
    )


def de_teste(versao: int) -> bool:
    """O banco é de antes do piloto, e este Têmis não sabe abrir. 0 é banco vazio."""
    return 0 < versao < _migracoes()[0][0]


def _aplicar(con: sqlite3.Connection, numero: int, sql: str) -> None:
    """Uma migração inteira, ou nada. Com a trava na mão, confere se outro processo que subiu junto
    já a aplicou: repetir desfaria o que ele fez."""
    con.execute("BEGIN IMMEDIATE")
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] < numero:
            comando = ""
            for linha in sql.splitlines(keepends=True):
                comando += linha
                if sqlite3.complete_statement(comando):
                    con.execute(comando)
                    comando = ""
            con.execute(comando)  # o que sobrou sem `;`: comentário, ou um comando de verdade
            con.execute(f"PRAGMA user_version = {numero}")
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise


def migrar(caminho: Path) -> int:
    """Aplica as migrações pendentes e devolve a versão do banco."""
    if sqlite3.sqlite_version_info < SQLITE_MINIMO:
        raise Invalido(
            f"O Têmis precisa do SQLite 3.46 ou mais novo, e este Python traz o "
            f"{sqlite3.sqlite_version}.",
            "Rode com `uv run --managed-python --python 3.13 temis …`: o uv baixa um Python com o "
            "SQLite novo, em vez de usar o do sistema. Ou use a imagem do Docker. "
            "Nada foi mudado no banco.",
        )
    con = conectar(caminho)
    try:
        atual = con.execute("PRAGMA user_version").fetchone()[0]
        if de_teste(atual):
            raise Invalido(
                f"O banco em {caminho} é de uma versão de teste ({atual}), que esta não abre.",
                "Nada foi mudado nele. Para começar de novo, mude o nome do arquivo, sem apagar. "
                "Para aproveitar os dados, volte ao Têmis anterior, use `temis exportar` e traga "
                "as planilhas por “Trazer ou levar dados”.",
                regra="R-262",
            )
        for numero, sql in _migracoes():
            if numero > atual:
                _aplicar(con, numero, sql)
                atual = numero
        return atual
    finally:
        con.close()
