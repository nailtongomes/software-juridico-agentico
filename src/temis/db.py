"""SQLite com WAL: um arquivo por escritório.

Cada operação abre a própria conexão (barato no SQLite) e roda numa transação. As migrações são
arquivos SQL numerados em `migracoes/`, aplicados em ordem e registrados em `user_version`. O
primeiro é o banco inteiro (D-140).
"""

import os
import shutil
import sqlite3
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache, wraps
from importlib import resources
from pathlib import Path
from typing import Any

from temis.erros import BancoComDefeito, BancoOcupado, ErroTemis, Invalido, SemEspaco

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


ESPERA = 15.0  # segundos na fila de quem grava
ANOTACAO = 0.3  # anotação interna, de que a pessoa não precisa: não espera a fila
DISCO_MINIMO = 20 * MB  # abaixo disto ninguém grava: o que resta é para o banco continuar abrindo


def conectar(
    caminho: Path,
    tipo: type[sqlite3.Connection] = sqlite3.Connection,
    espera: float = ESPERA,
) -> sqlite3.Connection:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho, timeout=espera, isolation_level=None, factory=tipo)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode = WAL")
        con.execute("PRAGMA foreign_keys = ON")
        con.execute(f"PRAGMA busy_timeout = {int(espera * 1000)}")
        con.execute("PRAGMA journal_size_limit = 32000000")  # o -wal encolhe depois de um pico
    except BaseException:
        con.close()
        raise
    return con


# ---------------------------------------------------------------- quando o arquivo falha (R-413)

# O banco com defeito fecha a porta até o socorro dizer se é defeito mesmo: o que se gravasse nele
# seria confirmado à pessoa e sumiria na volta da cópia.
_porta = threading.Condition()
_em_uso: Counter[Path] = Counter()
_fechados: set[Path] = set()
_com_defeito: dict[Path, str] = {}
socorro_ja = threading.Event()  # acorda quem conserta, sem esperar o minuto seguinte

DEFEITO = "O banco deste escritório apresentou um defeito. Nada foi gravado agora."
O_QUE_FAZER = (
    "O Têmis tenta consertar sozinho. Tente de novo em dois minutos. Se continuar, avise quem "
    "cuida do servidor."
)


def suspeitar(caminho: Path, motivo: str) -> None:
    with _porta:
        novo = Path(caminho) not in _com_defeito
        _com_defeito.setdefault(Path(caminho), motivo)
    if novo:
        socorro_ja.set()


def com_defeito() -> dict[Path, str]:
    with _porta:
        return dict(_com_defeito)


def liberar(caminho: Path) -> None:
    with _porta:
        _com_defeito.pop(Path(caminho), None)


@contextmanager
def fechado(caminho: Path, espera: float = 30) -> Iterator[bool]:
    """Ninguém entra, e espera quem está dentro sair. Falso: alguém não saiu a tempo."""
    caminho = Path(caminho)
    with _porta:
        _fechados.add(caminho)
        vazio = _porta.wait_for(lambda: not _em_uso[caminho], espera)
    try:
        yield vazio
    finally:
        with _porta:
            _fechados.discard(caminho)


@contextmanager
def _dentro(caminho: Path) -> Iterator[None]:
    """Conta quem usa o banco e põe em português o que o SQLite disser."""
    caminho = Path(caminho)
    with _porta:
        if caminho in _fechados or caminho in _com_defeito:
            raise BancoComDefeito(DEFEITO, O_QUE_FAZER, regra="R-413")
        _em_uso[caminho] += 1
    try:
        yield
    except ErroTemis:
        raise
    except sqlite3.Error as erro:
        if dito := _em_portugues(caminho, erro):
            raise dito from erro
        raise
    finally:
        with _porta:
            _em_uso[caminho] -= 1
            if not _em_uso[caminho]:
                del _em_uso[caminho]
                _porta.notify_all()


def e_defeito(erro: BaseException) -> bool:
    """O arquivo está estragado: não é falta de espaço, de permissão nem fila."""
    codigo = (getattr(erro, "sqlite_errorcode", None) or 0) & 0xFF
    return codigo in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)


def _em_portugues(caminho: Path, erro: sqlite3.Error) -> ErroTemis | None:
    codigo = (getattr(erro, "sqlite_errorcode", None) or 0) & 0xFF
    if e_defeito(erro):
        suspeitar(caminho, str(erro))
        return BancoComDefeito(DEFEITO, O_QUE_FAZER, regra="R-413")
    if codigo in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return BancoOcupado(
            "Nada foi gravado: outra gravação demorada está na frente.",
            "Espere um minuto e repita igual.",
        )
    if codigo == sqlite3.SQLITE_FULL:
        return _sem_espaco()
    if codigo in (sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN) and falta_disco(caminho):
        return _sem_espaco()
    return None


def _sem_espaco() -> SemEspaco:
    return SemEspaco(
        "Nada foi gravado: o espaço do Têmis acabou.",
        "Avise a pessoa para falar agora com quem cuida do servidor.",
        regra="R-245",
    )


def como_esta(banco: Path) -> tuple[tuple[int, int] | None, ...]:
    """Muda quando alguém grava. Olhar o arquivo custa mil vezes menos que abrir o banco."""
    r = []
    for x in (str(banco), f"{banco}-wal"):
        try:
            s = os.stat(x)
            r.append((s.st_mtime_ns, s.st_size) if s.st_size else None)
        except FileNotFoundError:
            r.append(None)
    return tuple(r)


def livre(caminho: Path) -> int:
    """Bytes que restam no disco do banco. Disco que não sabe dizer não segura ninguém."""
    try:
        return shutil.disk_usage(Path(caminho).parent).free
    except OSError:
        return 1 << 60


def arquivo(con: sqlite3.Connection) -> Path:
    return Path(con.execute("PRAGMA database_list").fetchone()["file"])


def falta_disco(caminho: Path) -> bool:
    return livre(caminho) < DISCO_MINIMO


@contextmanager
def transacao(
    caminho: Path, sem_teto: bool = False, espera: float = ESPERA
) -> Iterator[sqlite3.Connection]:
    """Transação de escrita (BEGIN IMMEDIATE evita o 'database is locked' no meio).

    `sem_teto`: anotação miúda de que a leitura, a saída e o aumento do plano dependem. Com o banco
    cheio, elas têm de funcionar."""
    with _dentro(caminho):
        if not sem_teto and falta_disco(caminho):
            raise _sem_espaco()
        yield from _transacao(caminho, sem_teto, espera)


def _transacao(caminho: Path, sem_teto: bool, espera: float) -> Iterator[sqlite3.Connection]:
    con = conectar(caminho, espera=espera)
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
    with _dentro(caminho):
        con = _para_ler(caminho)
        con.contas, con.fio = {}, threading.get_ident()
        marca = _aberta.set((caminho, con))
        try:
            yield con
        finally:
            _aberta.reset(marca)
            con.close()


def _para_ler(caminho: Path) -> _Leitura:
    try:
        con = conectar(caminho, _Leitura)
    except sqlite3.OperationalError:
        # disco cheio: nem o arquivo auxiliar do WAL cabe. Sem gravação pendente, o arquivo sozinho
        # está inteiro, e dá para consultar (R-414)
        pendente = Path(f"{caminho}-wal")
        if not falta_disco(caminho) or (pendente.is_file() and pendente.stat().st_size):
            raise
        onde = f"{Path(caminho).absolute().as_uri()}?mode=ro&immutable=1"
        con = sqlite3.connect(onde, uri=True, isolation_level=None, factory=_Leitura)
        con.row_factory = sqlite3.Row
    assert isinstance(con, _Leitura)
    return con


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
