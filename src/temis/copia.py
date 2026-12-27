"""Cópia de segurança e volta da cópia (R-146, R-147). Levar tudo embora: `levar.py`.

- Todo dia: o banco inteiro, copiado com o servidor no ar, aberto e conferido antes de valer.
  Cópia que não foi testada não conta como cópia. Os arquivos ficam no Drive do escritório (R-198).
- A pasta das cópias deve sair do servidor (o `compose.yaml` traz o rclone para isso). Enquanto não
  sai, o painel do sócio avisa.
"""

import contextlib
import gzip
import hashlib
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from datetime import time as dia_hora
from pathlib import Path
from typing import Any

from temis import db, limites
from temis.erros import BancoComDefeito, Invalido
from temis.relogio import agora, dizer_dia, hoje, local

NOME = re.compile(r"^temis-(\d{4}-\d{2}-\d{2})\.db\.gz$")
DA_HORA = re.compile(r"^hora-(\d{2})\.db\.gz$")  # 24 nomes que se repetem: não enchem o disco
DE_HORA_EM_HORA = timedelta(hours=1)
DIARIAS, SEMANAIS, MENSAIS = 14, 8, 12
ATRASO = timedelta(hours=36)
ATRASO_FORA = timedelta(hours=72)
MARCA_FORA = ".fora"  # o rclone toca neste arquivo quando termina de enviar
_ATUALIZANDO = threading.Lock()


class CopiaRuim(Exception):
    pass


class Corrompida(CopiaRuim):
    """O defeito pode ser do banco, e não só da cópia."""


# ---------------------------------------------------------------- copiar


def fazer(banco: Path, destino: Path) -> dict[str, Any]:
    """Copia, confere e registra. O erro também fica registrado, e vira alerta."""
    try:
        destino.mkdir(parents=True, exist_ok=True)
        gz = _banco(banco, destino)
        _podar(destino)
    except (OSError, sqlite3.Error, CopiaRuim) as erro:
        _registrar(banco, None, None, str(erro)[:300])
        return {"erro": str(erro)}
    _registrar(banco, gz.name, gz.stat().st_size, None)
    return {"arquivo": gz.name, "tamanho": gz.stat().st_size}


def atualizar(banco: Path, destino: Path) -> int:
    """Migra o banco, com uma cópia conferida antes (R-300). Sem a cópia, não muda nada: quem
    trocou a imagem volta à versão anterior e encontra o banco como estava."""
    if db.em_dia(banco):
        return db.ultima_versao()
    with _ATUALIZANDO:  # a visita e as rotinas chegam juntas ao mesmo banco
        return _atualizar(banco, destino)


def _atualizar(banco: Path, destino: Path) -> int:
    try:
        return _migrar(banco, destino)
    except sqlite3.Error as erro:  # quem conserta fica sabendo já ao subir, e não na 1ª visita
        if db.e_defeito(erro):
            db.suspeitar(banco, str(erro))
            raise BancoComDefeito(db.DEFEITO, db.O_QUE_FAZER, regra="R-413") from erro
        raise


def _migrar(banco: Path, destino: Path) -> int:
    with contextlib.closing(db.conectar(banco)) as con:
        versao = con.execute("PRAGMA user_version").fetchone()[0]
        velho = 0 < versao < db.ultima_versao() and not db.de_teste(versao)
        # sem ninguém cadastrado, não há o que perder, e a conferência recusaria a cópia
        velho = velho and bool(con.execute("SELECT 1 FROM pessoa LIMIT 1").fetchone())
    if velho:
        r = fazer(banco, destino)
        if erro := r.get("erro"):
            raise Invalido(
                f"Não atualizei o banco: a cópia de segurança falhou ({erro}).",
                "Nada foi mudado. Veja o espaço em disco e a pasta das cópias, ou volte à versão "
                "anterior do Têmis.",
                regra="R-300",
            )
        print(f"Banco atualizado, com a cópia de antes em {destino / r['arquivo']}", flush=True)
    return db.migrar(banco)


def do_mestre(mestre: Path, destino: Path) -> str:
    """O banco de quem hospeda, ao lado das cópias do escritório (R-288). Ficam 14."""
    destino.mkdir(parents=True, exist_ok=True)
    solto, final = destino / ".mestre.db", destino / f"mestre-{hoje().isoformat()}.db"
    apagar_solto(solto)
    try:
        retratar(mestre, solto)
        with contextlib.closing(sqlite3.connect(solto)) as con:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise CopiaRuim("A cópia do banco mestre está corrompida.")
        solto.replace(final)
    finally:
        apagar_solto(solto)
    for velha in sorted(destino.glob("mestre-????-??-??.db"))[:-DIARIAS]:
        velha.unlink()
    return final.name


def da_hora(banco: Path, destino: Path, momento: datetime) -> Path:
    """Entre uma diária e outra, para um defeito custar no máximo uma hora (R-415). Não entra na
    tabela das cópias, que conta os dias: gravar nela a cada hora pediria outra cópia."""
    destino.mkdir(parents=True, exist_ok=True)
    return _banco(banco, destino, f"hora-{momento:%H}.db.gz")


def a_mais_nova(destino: Path) -> float:
    """Quando a última cópia boa ficou pronta. 0: nenhuma."""
    return max((feita_em(x) for x in candidatas(destino)), default=0.0)


def feita_em(copia: Path) -> float:
    """A hora escrita dentro do .gz: a do arquivo muda quando alguém o copia de um lado a outro."""
    with copia.open("rb") as f:
        cabeca = f.read(8)
    return float(int.from_bytes(cabeca[4:8], "little")) or copia.stat().st_mtime


def candidatas(destino: Path) -> list[Path]:
    """Todas, da mais nova para a mais velha."""
    if not destino.is_dir():
        return []
    todas = [x for x in destino.iterdir() if NOME.match(x.name) or DA_HORA.match(x.name)]
    return sorted(todas, key=feita_em, reverse=True)


def _banco(banco: Path, destino: Path, nome: str = "") -> Path:
    solto = destino / ".copiando.db"
    final = destino / (nome or f"temis-{hoje().isoformat()}.db.gz")
    solto_gz = destino / ".copiando.db.gz"
    apagar_solto(solto)
    try:
        if db.livre(destino) < 2 * banco.stat().st_size + db.DISCO_MINIMO:
            raise CopiaRuim("Não há espaço no disco para a cópia.")
        try:
            retratar(banco, solto)
            conferir(solto)
        except (sqlite3.Error, CopiaRuim) as erro:
            if db.e_defeito(erro) or isinstance(erro, Corrompida):
                db.suspeitar(banco, str(erro))
            raise
        digito = _sha(solto)
        with solto.open("rb") as a, gzip.open(solto_gz, "wb", compresslevel=6) as b:
            shutil.copyfileobj(a, b, 1024 * 1024)
        with gzip.open(solto_gz, "rb") as f:  # relê o que ficou no disco
            if hashlib.file_digest(f, "sha256").hexdigest() != digito:
                raise CopiaRuim("A cópia gravada não confere com o banco.")
        solto_gz.replace(final)
    finally:
        apagar_solto(solto)
        solto_gz.unlink(missing_ok=True)
    return final


def retratar(banco: Path, alvo: Path) -> None:
    """Copia o banco em uso para outro arquivo, inteiro e de um instante só (R-146).

    De uma vez: no WAL, isso não segura quem escreve. Em partes, cada escrita no meio faria a cópia
    recomeçar, e num escritório movimentado ela poderia não terminar."""
    origem, copia = db.conectar(banco), sqlite3.connect(alvo)
    try:
        origem.backup(copia)
        copia.execute("PRAGMA journal_mode = DELETE")  # um arquivo só, sem -wal ao lado
    finally:
        copia.close()
        origem.close()


def apagar_solto(solto: Path) -> None:
    for x in ("", "-wal", "-shm", "-journal"):
        Path(f"{solto}{x}").unlink(missing_ok=True)


def conferir(caminho: Path) -> None:
    with contextlib.closing(sqlite3.connect(caminho)) as con:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise Corrompida("A cópia do banco está corrompida.")
        if con.execute("PRAGMA foreign_key_check").fetchone():
            raise CopiaRuim("A cópia do banco tem ligações quebradas.")
        if not con.execute("SELECT count(*) FROM pessoa").fetchone()[0]:
            raise CopiaRuim("A cópia do banco está vazia.")
        if db.de_teste(con.execute("PRAGMA user_version").fetchone()[0]):
            raise CopiaRuim("Ela é de uma versão de teste do Têmis, que esta não abre.")


def _sha(caminho: Path) -> str:
    with caminho.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _podar(destino: Path) -> None:
    """14 diárias, 8 semanais e 12 mensais. Só mexe no que tem o nome das cópias."""
    dias = sorted(
        (date.fromisoformat(m[1]) for x in destino.iterdir() if (m := NOME.match(x.name))),
        reverse=True,
    )
    ficam = set(dias[:DIARIAS])
    for chave, quantas in ((lambda d: d.isocalendar()[:2], SEMANAIS), (_mes, MENSAIS)):
        grupos: dict[Any, date] = {}
        for d in dias:
            grupos[chave(d)] = d  # a mais antiga de cada semana ou mês
        ficam |= set(sorted(grupos.values(), reverse=True)[:quantas])
    for d in set(dias) - ficam:
        (destino / f"temis-{d.isoformat()}.db.gz").unlink()


def _mes(d: date) -> tuple[int, int]:
    return d.year, d.month


def _registrar(banco: Path, arquivo: str | None, tamanho: int | None, erro: str | None) -> None:
    with db.transacao(banco, sem_teto=True) as con:
        con.execute(
            "INSERT INTO copia (quando, arquivo, tamanho, erro, fora_em) VALUES (?, ?, ?, ?, "
            "(SELECT max(fora_em) FROM copia))",
            (agora(), arquivo, tamanho, erro),
        )


def _marca(destino: Path) -> float | None:
    for pasta in (destino, destino.parent):
        with contextlib.suppress(FileNotFoundError):
            return (pasta / MARCA_FORA).stat().st_mtime
    return None


DE_NOVO_FORA = timedelta(hours=12)  # a marca muda de hora em hora; anotar meio dia basta


def _de_iso(quando: str) -> datetime:
    return datetime.fromisoformat(quando)


def ver_se_saiu(banco: Path, destino: Path) -> None:
    """O rclone deixa uma marca quando termina: assim o Têmis sabe que há cópia fora daqui."""
    # com vários escritórios, a pasta deles sai inteira, e a marca fica nela
    marca = destino / MARCA_FORA
    if not marca.is_file():
        marca = destino.parent / MARCA_FORA
    if marca.is_file():
        quando = datetime.fromtimestamp(marca.stat().st_mtime, UTC).isoformat(timespec="seconds")
        with db.transacao(banco) as con:
            con.execute(
                "UPDATE copia SET fora_em = ? WHERE id = (SELECT max(id) FROM copia) "
                "AND coalesce(fora_em, '') < ?",
                (quando, (_de_iso(quando) - DE_NOVO_FORA).isoformat(timespec="seconds")),
            )


def _hora(texto: str) -> dia_hora:
    try:
        return datetime.strptime(texto.strip(), "%H:%M").time()
    except ValueError:
        raise Invalido("TEMIS_COPIA_HORA deve ser como 02:00.") from None


class Robo:
    """Uma cópia por dia, depois da hora marcada; se falhar, tenta a cada hora."""

    def __init__(
        self,
        banco: Path,
        destino: Path,
        hora: str,
        dizer: Callable[[str], None] = print,
    ) -> None:
        self.banco, self.destino, self.dizer = banco, destino, dizer
        self.hora = _hora(hora)
        self.apos: datetime | None = None
        self.saiu: float | None = None  # a última marca de saída que já se anotou
        self.em_ordem: date | None = None  # o dia em que não falta mais nada
        self.visto: Any = None  # como o banco estava quando se copiou
        self.demora = 0.0
        self.apos_da_hora: datetime | None = None

    def passo(self, momento: datetime) -> None:
        try:
            if (marca := _marca(self.destino)) != self.saiu:
                ver_se_saiu(self.banco, self.destino)
                self.saiu = marca
            if self.em_ordem == hoje():
                self._de_hora_em_hora(momento)
                return
            tem = (self.destino / f"temis-{hoje().isoformat()}.db.gz").is_file()
            primeira = not any(NOME.match(x.name) for x in self._pasta())
            if self.apos and momento < self.apos:
                return
            # escritório que ainda não começou. Se já houve cópia, banco vazio é defeito e avisa
            if primeira and not self._tem_gente():
                return
            if tem and not self._ultima_falhou():
                self.em_ordem = hoje()
                return
            if momento.time() < self.hora and not primeira:
                self._de_hora_em_hora(momento)
                return
            self.apos = momento + timedelta(hours=1)
            r = fazer(self.banco, self.destino)
            self.saiu = None  # a cópia nova ainda não tem a data em que saiu
            self.dizer(f"cópia: {r.get('erro') or r['arquivo']}")
            if "erro" not in r:  # só depois de haver cópia do que vai sair
                limites.faxina(self.banco)
        except Exception as erro:  # o robô não pode morrer: o alerta de cópia atrasada aparece
            self.apos = momento + timedelta(hours=1)
            self.dizer(f"cópia: {erro}")

    def _de_hora_em_hora(self, momento: datetime) -> None:
        """Só se alguém gravou desde a última, e nunca tomando mais de 1% do tempo da máquina."""
        esta = db.como_esta(self.banco)
        if esta == self.visto or (self.apos_da_hora and momento < self.apos_da_hora):
            return
        ultima = a_mais_nova(self.destino)
        idade = time.time() - ultima
        mexeu = max((x[0] for x in esta if x), default=0) / 1e9
        if idade < max(DE_HORA_EM_HORA.total_seconds(), 100 * self.demora):
            return
        if not ultima or (mexeu < ultima + 60 and not self._alguem_agiu(ultima - 60)):
            self.visto = esta
            return
        comeco = time.monotonic()
        self.apos_da_hora = momento + DE_HORA_EM_HORA  # se falhar, não insiste a cada minuto
        da_hora(self.banco, self.destino, momento)
        self.apos_da_hora = None
        self.visto, self.demora = esta, time.monotonic() - comeco

    def _pasta(self) -> list[Path]:
        return list(self.destino.iterdir()) if self.destino.is_dir() else []

    def _tem_gente(self) -> bool:
        with db.leitura(self.banco) as con:
            return con.execute("SELECT 1 FROM pessoa LIMIT 1").fetchone() is not None

    def _alguem_agiu(self, desde: float) -> bool:
        """Logo depois da cópia do dia, o arquivo muda pelas anotações dela mesma."""
        quando = datetime.fromtimestamp(desde, UTC).isoformat(timespec="seconds")
        with db.leitura(self.banco) as con:
            return bool(con.execute("SELECT 1 FROM evento WHERE quando >= ?", (quando,)).fetchone())

    def _ultima_falhou(self) -> bool:
        with db.leitura(self.banco) as con:
            x = con.execute("SELECT erro FROM copia ORDER BY id DESC LIMIT 1").fetchone()
        return bool(x and x["erro"])


class RoboDoMestre:
    """O banco de quem hospeda, uma vez por dia. Se falhar, tenta a cada hora."""

    def __init__(
        self, mestre: Path, destino: Path, hora: str, dizer: Callable[[str], None] = print
    ) -> None:
        self.mestre, self.destino, self.dizer = mestre, destino, dizer
        self.hora, self.apos = _hora(hora), None

    def passo(self, momento: datetime) -> None:
        feita = (self.destino / f"mestre-{hoje().isoformat()}.db").is_file()
        cedo = momento.time() < self.hora or (self.apos and momento < self.apos)
        if feita or cedo or not self.mestre.is_file():
            return
        self.apos = momento + timedelta(hours=1)
        try:
            self.dizer(f"cópia: {do_mestre(self.mestre, self.destino)}")
        except (OSError, sqlite3.Error, CopiaRuim) as erro:
            self.dizer(f"cópia do banco mestre: {erro}")


# ---------------------------------------------------------------- situação e alertas (R-146)


def situacao(con: sqlite3.Connection) -> dict[str, Any]:
    boa = con.execute(
        "SELECT quando, tamanho FROM copia WHERE erro IS NULL ORDER BY id DESC LIMIT 1"
    ).fetchone()
    ultima = con.execute("SELECT erro, fora_em FROM copia ORDER BY id DESC LIMIT 1").fetchone()
    ensaio = con.execute("SELECT max(ensaiada_em) AS q FROM copia").fetchone()["q"]
    return {
        "ensaiada_em": ensaio,
        "quando": boa["quando"] if boa else None,
        "tamanho": boa["tamanho"] if boa else None,
        "erro": ultima["erro"] if ultima else None,
        "fora_em": ultima["fora_em"] if ultima else None,
    }


def _passou(quando: str | None, prazo: timedelta) -> bool:
    if not quando:
        return True
    return datetime.fromisoformat(quando) < datetime.fromisoformat(agora()) - prazo


def alertas(con: sqlite3.Connection) -> list[str]:
    comeco = con.execute("SELECT min(quando) AS q FROM evento").fetchone()["q"]
    if not comeco or not _passou(comeco, ATRASO):
        return []  # escritório recém-criado: a primeira cópia ainda vem
    s = situacao(con)
    if not _passou(s["quando"], ATRASO):
        return []
    desde = f"desde {dizer_dia(local(s['quando'])[:10])}" if s["quando"] else "nenhuma vez"
    porque = f" ({s['erro']})" if s["erro"] else ""
    return [f"Cópia de segurança não feita {desde}{porque}. Avise quem cuida do servidor."]


def alertas_da_casa(con: sqlite3.Connection) -> list[str]:
    """O mesmo, para o escritório. Com servidor de outra pessoa, ele sabe, mas não tem o que
    fazer: quem hospeda já vê a falha na lista dele (R-365)."""
    r = alertas(con)
    if not r or not limites.hospedado(con):
        return r
    return ["A cópia de segurança está atrasada. Quem hospeda o Têmis já vê este aviso."]


def alerta_fora(con: sqlite3.Connection) -> list[str]:
    s = situacao(con)
    if s["quando"] and _passou(s["fora_em"], ATRASO_FORA):
        return [
            "As cópias de segurança ficam só neste servidor. Se ele se perder, elas se perdem "
            "junto: peça a quem cuida dele para enviá-las a outro lugar."
        ]
    return []


# ---------------------------------------------------------------- voltar uma cópia


def restaurar(banco: Path, origem: Path, dia: str | None = None) -> dict[str, Any]:
    """Só num lugar vazio: nunca por cima de um banco que existe. Sem o dia, a mais nova, seja a
    diária ou a da última hora."""
    if banco.exists():
        raise Invalido(
            f"Já existe um banco em {banco}.",
            "Pare o servidor e mova o banco atual para outro nome. Não apague: ele pode ser útil.",
        )
    if not dia and (novas := candidatas(origem)):
        escolhida = abrir(banco, novas[0])
    else:
        escolhida = _abrir(banco, origem, dia)
    with db.leitura(banco) as con:
        notas = con.execute("SELECT count(*) AS n FROM nota").fetchone()["n"]
    return {"copia": escolhida.name, "notas": notas}


def _abrir(banco: Path, origem: Path, dia: str | None) -> Path:
    """A cópia do dia, ou a diária mais nova, em `banco`, que não existe ainda."""
    copias = sorted(x for x in origem.glob("temis-*.db.gz") if NOME.match(x.name))
    escolhida = origem / f"temis-{dia}.db.gz" if dia else (copias[-1] if copias else None)
    if not escolhida or not escolhida.is_file():
        dias = ", ".join(NOME.match(x.name)[1] for x in copias[-10:])
        raise Invalido("Não achei essa cópia.", f"Dias que existem: {dias or 'nenhum'}.")
    return abrir(banco, escolhida)


def abrir(banco: Path, escolhida: Path) -> Path:
    """Descompacta, confere e atualiza a cópia em `banco`, que não existe ainda."""
    banco.parent.mkdir(parents=True, exist_ok=True)
    solto = banco.with_name(".voltando.db")
    apagar_solto(solto)
    try:
        with gzip.open(escolhida, "rb") as a, solto.open("wb") as b:
            shutil.copyfileobj(a, b, 1024 * 1024)
        conferir(solto)
        solto.replace(banco)
    except (OSError, EOFError, sqlite3.Error, CopiaRuim) as erro:
        raise Invalido(f"Esta cópia não abre: {erro}", "Tente a do dia anterior.") from None
    finally:
        apagar_solto(solto)
    db.migrar(banco)
    return escolhida


def ensaiar(banco: Path, origem: Path) -> dict[str, Any]:
    """Volta a cópia mais nova numa pasta à parte, conta o que há nela e apaga o ensaio (R-159).

    Não toca no banco em uso: só anota que o ensaio foi feito."""
    with tempfile.TemporaryDirectory(prefix="temis-ensaio-") as pasta:
        volta = Path(pasta) / "temis.db"
        escolhida = _abrir(volta, origem, None)
        with contextlib.closing(db.conectar(volta)) as con:
            tipos = dict(
                con.execute(
                    "SELECT tipo, count(*) FROM nota WHERE arquivada = 0 GROUP BY tipo"
                ).fetchall()
            )
    with db.transacao(banco) as con:
        con.execute(
            "UPDATE copia SET ensaiada_em = ? WHERE id = (SELECT max(id) FROM copia "
            "WHERE arquivo = ?)",
            (agora(), escolhida.name),
        )
    return {"copia": escolhida.name, "tipos": tipos}
