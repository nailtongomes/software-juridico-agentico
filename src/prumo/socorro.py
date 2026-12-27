"""O banco com defeito se conserta sozinho, e todos ficam sabendo (R-413).

Do mais barato ao mais caro: era engano, e a porta reabre; só um índice estragou, e ele é refeito
sem perder nada; o arquivo estragou, e volta a última cópia boa. O arquivo com defeito nunca é
apagado. O Prumo espera uma pessoa quando a cópia é velha demais, ou quando o defeito volta: aí o
problema é o disco, e trocar de banco de novo só perderia mais trabalho.
"""

import contextlib
import os
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from prumo import copia, db, escritorios, vigia
from prumo.config import Config
from prumo.erros import BancoComDefeito, ErroPrumo, Invalido
from prumo.relogio import agora, local

IDADE = timedelta(hours=24)  # cópia mais velha que isto só volta se alguém mandar
VEZES, EM = 2, timedelta(hours=24)  # voltou duas vezes num dia: o defeito é do disco
AVISAR_POR = timedelta(days=3)
GUARDADO = "prumo-com-defeito-"
# defeito só no índice: o que se escreveu está inteiro, e o índice se refaz
_DE_INDICE = ("missing from index", "wrong # of entries in index", "non-unique entry in index")
_DE_BUSCA = "fts5"
_um_por_vez = threading.Lock()


class Espera(Invalido):
    """Precisa de uma pessoa: a frase diz por quê e o que rodar."""


class Depois(Invalido):
    """Passa sozinho: tenta de novo sem incomodar ninguém."""


def socorrer(banco: Path, destino: Path, forcar: bool = False) -> dict[str, Any]:
    """`feito`: nada (era engano), indice ou copia. Levanta `Espera` se precisar de alguém."""
    with _um_por_vez, db.fechado(banco) as vazio:
        if not vazio:
            raise Depois("Ainda há quem esteja usando o banco.", "Tento de novo em um minuto.")
        feito = _sem_perder_nada(banco)
        r = {"feito": feito} if feito else _voltar(banco, destino, forcar)
    db.liberar(banco)
    return r


# ---------------------------------------------------------------- sem perder nada


def _sem_perder_nada(banco: Path) -> str:
    if not banco.is_file():
        return ""
    try:
        with contextlib.closing(sqlite3.connect(banco, isolation_level=None, timeout=15)) as con:
            defeitos = _exame(con)
            if not defeitos and _busca_boa(con):
                return "nada"
            if all(_so_indice(x) for x in defeitos):
                con.execute("REINDEX")
                con.execute("INSERT INTO nota_busca (nota_busca) VALUES ('rebuild')")
                if not _exame(con) and _busca_boa(con):
                    return "indice"
    except sqlite3.Error as erro:
        codigo = getattr(erro, "sqlite_errorcode", 0) or 0
        if not db.e_defeito(erro) and codigo & 0xFF != sqlite3.SQLITE_ERROR:
            raise Depois(f"Não deu para examinar o banco ({erro}).") from None
    return ""


def _exame(con: sqlite3.Connection) -> list[str]:
    ditos = [
        linha for x in con.execute("PRAGMA integrity_check(100)") for linha in x[0].split("\n")
    ]
    return [] if ditos == ["ok"] else ditos


def _so_indice(dito: str) -> bool:
    return any(x in dito for x in _DE_INDICE) or _DE_BUSCA in dito.lower()


def _busca_boa(con: sqlite3.Connection) -> bool:
    try:
        con.execute("INSERT INTO nota_busca (nota_busca) VALUES ('integrity-check')")
    except sqlite3.DatabaseError as erro:
        if db.e_defeito(erro):
            return False
        raise
    return True


# ---------------------------------------------------------------- volta a cópia


def _voltar(banco: Path, destino: Path, forcar: bool) -> dict[str, Any]:
    copias = copia.candidatas(destino)
    if not copias:
        raise Espera(
            "O banco está com defeito e não há cópia de segurança para voltar.",
            "Pare o servidor e guarde o arquivo do banco: parte dele ainda pode ser lida.",
        )
    if not forcar:
        _pode_sozinho(banco, copias[0])
    novo = banco.with_name(".socorro.db")
    copia.apagar_solto(novo)
    try:
        escolhida = _primeira_que_abre(novo, copias, forcar)
        de = datetime.fromtimestamp(copia.feita_em(escolhida), UTC).isoformat(timespec="seconds")
        guardado = f"{GUARDADO}{datetime.now(UTC):%Y%m%d-%H%M%S}.db"
        _ajustar(novo, banco, de, guardado)
        _trocar(novo, banco, banco.with_name(guardado))
    finally:
        copia.apagar_solto(novo)
    return {"feito": "copia", "copia": escolhida.name, "de": de, "guardado": guardado}


def _pode_sozinho(banco: Path, melhor: Path) -> None:
    mandar = "Quem cuida do servidor decide. Para voltar mesmo assim: prumo socorrer"
    feita = datetime.fromtimestamp(copia.feita_em(melhor), UTC)
    if feita < datetime.now(UTC) - IDADE:
        quando = local(feita.isoformat(timespec="seconds"))
        raise Espera(f"O banco está com defeito, e a cópia mais nova é de {_hora(quando)}.", mandar)
    ha_pouco = [
        x
        for x in banco.parent.glob(f"{GUARDADO}*.db")
        if datetime.fromtimestamp(x.stat().st_ctime, UTC) > datetime.now(UTC) - EM
    ]
    if len(ha_pouco) >= VEZES:
        raise Espera(
            "O banco estragou de novo no mesmo dia: o disco do servidor pode estar falhando.",
            mandar,
        )


def _primeira_que_abre(novo: Path, copias: list[Path], forcar: bool) -> Path:
    limite = 0.0 if forcar else (datetime.now(UTC) - IDADE).timestamp()
    for x in copias:
        if copia.feita_em(x) < limite:
            break
        with contextlib.suppress(ErroPrumo, sqlite3.Error, OSError):
            return copia.abrir(novo, x)
    raise Espera(
        "O banco está com defeito, e nenhuma cópia das últimas 24 horas abriu.",
        "Quem cuida do servidor decide. Para tentar as mais velhas: prumo socorrer",
    )


def _ajustar(novo: Path, ruim: Path, de: str, guardado: str) -> None:
    """O que não pode voltar no tempo junto com o banco."""
    with contextlib.closing(db.conectar(novo)) as con:
        _acessos_de_agora(con, ruim)
        con.execute("BEGIN IMMEDIATE")
        # pode já ter sido protocolado depois da cópia: mandar outra vez seria protocolar em dobro
        con.execute(
            "UPDATE protocolo SET situacao = 'conferir', mudou_em = ?, andamento = "
            "'O banco voltou de uma cópia. Confira no tribunal antes de mandar de novo.' "
            "WHERE situacao IN ('aguardando', 'em_andamento')",
            (agora(),),
        )
        # alguém pode ter segurado depois da cópia: a contagem recomeça inteira, e avisa de novo
        for x in con.execute("SELECT * FROM espera WHERE situacao = 'contando'").fetchall():
            tempo = datetime.fromisoformat(x["vale_em"]) - datetime.fromisoformat(x["criada_em"])
            vale = datetime.fromisoformat(agora()) + tempo
            con.execute(
                "UPDATE espera SET criada_em = ?, vale_em = ? WHERE id = ?",
                (agora(), vale.isoformat(timespec="seconds"), x["id"]),
            )
        con.execute(
            "INSERT INTO socorro (quando, copia_de, guardado) VALUES (?, ?, ?)",
            (agora(), de, guardado),
        )
        con.execute("COMMIT")
        con.execute("PRAGMA journal_mode = DELETE")  # um arquivo só, para a troca ser de uma vez


def _acessos_de_agora(con: sqlite3.Connection, ruim: Path) -> None:
    """Se ainda der para ler, traz do banco com defeito quem saiu, o papel de cada um e as chaves
    de agora. Assim o que se cancelou depois da cópia continua cancelado, e nem as IAs nem os links
    das pessoas param. Gente cadastrada depois da cópia não volta por aqui: precisa de convite."""
    try:
        r = sqlite3.connect(f"{ruim.absolute().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error:
        return
    con.execute("BEGIN IMMEDIATE")
    with contextlib.closing(r):
        for ident, papel, ativo, ve_tudo in _ler(r, "SELECT id, papel, ativo, ve_tudo FROM pessoa"):
            with contextlib.suppress(sqlite3.IntegrityError):
                con.execute(
                    "UPDATE pessoa SET papel = ?, ativo = min(ativo, ?), ve_tudo = min(ve_tudo, ?) "
                    "WHERE id = ?",
                    (papel, ativo, ve_tudo, ident),
                )
        for t in ("app_ia", "token", "renovacao", "link"):
            colunas = [c[1] for c in _ler(r, f"PRAGMA table_info({t})")]
            vagas = ", ".join("?" * len(colunas))
            iguais = ", ".join(f"{c} = excluded.{c}" for c in colunas[1:])
            for linha in _ler(r, f"SELECT * FROM {t}"):
                with contextlib.suppress(sqlite3.IntegrityError):
                    con.execute(
                        f"INSERT INTO {t} ({', '.join(colunas)}) VALUES ({vagas}) "
                        f"ON CONFLICT ({colunas[0]}) DO UPDATE SET {iguais}",
                        linha,
                    )
    con.execute("COMMIT")


def _ler(r: sqlite3.Connection, sql: str) -> list[Any]:
    """O que der para ler desta tabela, ou nada."""
    linhas = []
    with contextlib.suppress(sqlite3.Error):
        for x in r.execute(sql):
            linhas.append(x)
    return linhas


def _trocar(novo: Path, banco: Path, guardado: Path) -> None:
    """O -wal sai antes: o banco novo não pode aplicar as gravações do antigo. Em nenhum instante
    falta um arquivo no lugar do banco, ou outro processo criaria um vazio."""
    for resto in ("-wal", "-shm"):
        with contextlib.suppress(FileNotFoundError):
            os.replace(f"{banco}{resto}", f"{guardado}{resto}")
    if banco.is_file():
        try:
            os.link(banco, guardado)
        except OSError:  # disco que não faz ligação
            shutil.copyfile(banco, guardado)
    with novo.open("rb+") as f:
        os.fsync(f.fileno())
    os.replace(novo, banco)


# ---------------------------------------------------------------- quem fica sabendo


def _hora(quando: str) -> str:
    """'27/12 às 14:02', de uma hora local."""
    return f"{quando[8:10]}/{quando[5:7]} às {quando[11:16]}"


def alertas(con: sqlite3.Connection) -> list[str]:
    """Para todos, por três dias: cada um sabe o que fez naquela hora."""
    desde = (datetime.fromisoformat(agora()) - AVISAR_POR).isoformat(timespec="seconds")
    return [
        f"O banco teve um defeito em {_hora(local(x['quando']))}, e o Prumo voltou sozinho à cópia "
        f"de {_hora(local(x['copia_de']))}. O que se registrou entre uma hora e outra precisa "
        "entrar de novo: prazos primeiro. Confira também se alguém que saiu da equipe voltou."
        for x in con.execute("SELECT * FROM socorro WHERE quando > ? ORDER BY id DESC", (desde,))
    ]


class Socorrista:
    """Acorda na hora em que alguém topa com o defeito, e a cada minuto enquanto não se resolve."""

    def __init__(
        self,
        cfg: Config,
        dizer: Callable[[str], None] = print,
        enviar: Callable[[str, str], str] = vigia.enviar,
    ) -> None:
        self.cfg, self.dizer, self.enviar = cfg, dizer, enviar
        self.dito: dict[Path, tuple[str, str]] = {}
        self.esperando: dict[Path, tuple[Any, float]] = {}

    def passo(self, _: datetime | None = None) -> None:
        for banco, motivo in db.com_defeito().items():
            esta = db.como_esta(banco)
            antes, quando = self.esperando.pop(banco, (None, 0.0))
            # depende de alguém: examinar um banco grande a cada minuto só pesaria
            if antes == esta and time.monotonic() - quando < 3600:
                self.esperando[banco] = antes, quando
                continue
            try:
                self._um(banco, motivo)
            except Depois as erro:
                self.dizer(f"{self._quem(banco)}: {erro.mensagem}")
            except ErroPrumo as erro:
                texto = erro.como_texto()
                if self.cfg.escritorios:
                    comando = f"prumo --em {self._quem(banco)} socorrer"
                    texto = texto.replace("prumo socorrer", comando)
                self._contar(banco, texto)
                self.esperando[banco] = esta, time.monotonic()
            except Exception as erro:  # um que falha não deixa os outros sem socorro
                self._contar(banco, f"O banco está com defeito, e o conserto falhou: {erro!r}")

    def _um(self, banco: Path, motivo: str) -> None:
        cfg = self.cfg
        if cfg.escritorios and banco == cfg.escritorios / escritorios.ENTRADA:
            with db.fechado(banco):
                escritorios.preparar_entrada(cfg)
            db.liberar(banco)
            self.dizer("entrada: tinha defeito e começou outra; quem estava ligando a IA repete")
            return
        if cfg.mestre and banco == cfg.mestre:
            pasta = cfg.pasta_do_mestre
            self._contar(
                banco,
                f"O banco de quem hospeda está com defeito ({motivo}). Os escritórios seguem. Pare "
                f"o servidor e ponha no lugar a cópia mestre-*.db mais nova de {pasta}.",
            )
            return
        r = socorrer(banco, self.pasta(banco))
        if r["feito"] == "nada":
            self.dizer(f"{self._quem(banco)}: suspeita de defeito, e o banco está inteiro")
        elif r["feito"] == "indice":
            self._contar(banco, "Um índice do banco tinha defeito e foi refeito. Nada se perdeu.")
        else:
            self._contar(
                banco,
                f"O banco teve defeito, e voltou a cópia de {_hora(local(r['de']))}. O que se "
                f"gravou depois precisa entrar de novo. O arquivo com defeito ficou guardado "
                f"({r['guardado']}). Se acontecer outra vez, troque o disco do servidor.",
            )
        self.dito.pop(banco, None)

    def pasta(self, banco: Path) -> Path:
        cfg = self.cfg
        if not cfg.escritorios:
            return cfg.pasta_copias
        return cfg.copias / banco.parent.name if cfg.copias else banco.parent / "copias"

    def _quem(self, banco: Path) -> str:
        return banco.parent.name if self.cfg.escritorios else self.cfg.escritorio

    def _contar(self, banco: Path, frase: str) -> None:
        """No registro e, se houver para onde, fora daqui. O mesmo aviso, uma vez por dia."""
        dia = local(agora())[:10]
        if self.dito.get(banco) == (dia, frase):
            return
        self.dizer(f"{self._quem(banco)}: {frase}")
        texto = f"Prumo, {self._quem(banco)}: {frase}"
        if self.cfg.aviso_url and (erro := self.enviar(self.cfg.aviso_url, texto)):
            self.dizer(f"aviso: {erro}")
            return  # tenta avisar outra vez
        self.dito[banco] = (dia, frase)


def como_texto(r: dict[str, Any]) -> str:
    if r["feito"] == "nada":
        return "O banco está inteiro. Nada foi mudado."
    if r["feito"] == "indice":
        return "Um índice tinha defeito e foi refeito. Nada se perdeu."
    return (
        f"Voltou {r['copia']}, de {_hora(local(r['de']))}. O que se gravou depois precisa entrar "
        f"de novo, e todos são avisados. O arquivo com defeito ficou em {r['guardado']}, ao lado "
        "do banco."
    )


def ao_subir(cfg: Config, dizer: Callable[[str], None]) -> bool:
    """Atualiza o banco e, se ele tiver defeito, tenta consertar antes de atender. Falso: subiu sem
    ele, para dizer às pessoas o que houve e deixar rodar `prumo socorrer`."""
    banco = Path(cfg.banco)
    for _ in range(2):
        try:
            copia.atualizar(banco, cfg.pasta_copias)
            return True
        except BancoComDefeito:
            Socorrista(cfg, dizer).passo()
            if banco in db.com_defeito():
                break
    return False


def ligar(cfg: Config, dizer: Callable[[str], None]) -> None:
    quem = Socorrista(cfg, dizer)

    def olhar() -> None:
        while True:
            db.socorro_ja.wait(60)
            db.socorro_ja.clear()
            quem.passo()

    threading.Thread(target=olhar, daemon=True, name="socorro").start()
