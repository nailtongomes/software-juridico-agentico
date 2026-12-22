"""Cópia de segurança, volta da cópia e exportação completa (R-61, R-146, R-147).

- Todo dia: o banco inteiro, copiado com o servidor no ar, aberto e conferido antes de valer; e os
  arquivos novos. Cópia que não foi testada não conta como cópia.
- A pasta das cópias deve sair do servidor (o `compose.yaml` traz o rclone para isso). Enquanto não
  sai, o painel do sócio avisa.
"""

import contextlib
import csv
import gzip
import hashlib
import io
import json
import re
import shutil
import sqlite3
import tempfile
import time
import zipfile
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from pauta import db
from pauta.erros import Invalido
from pauta.relogio import agora, dizer_dia, hoje, local

NOME = re.compile(r"^pauta-(\d{4}-\d{2}-\d{2})\.db\.gz$")
DIARIAS, SEMANAIS, MENSAIS = 14, 8, 12
ATRASO = timedelta(hours=36)
ATRASO_FORA = timedelta(hours=72)
MARCA_FORA = ".fora"  # o rclone toca neste arquivo quando termina de enviar


GUARDADOS = (
    "SELECT json_extract(campos_json, '$.guardado_em') AS onde, "
    "json_extract(campos_json, '$.sha256') AS sha, "
    "json_extract(campos_json, '$.tamanho') AS tamanho FROM nota WHERE tipo = 'documento' "
    "AND json_extract(campos_json, '$.guardado_em') IS NOT NULL"
)


class CopiaRuim(Exception):
    pass


# ---------------------------------------------------------------- copiar


def fazer(banco: Path, arquivos: Path, destino: Path) -> dict[str, Any]:
    """Copia, confere e registra. O erro também fica registrado, e vira alerta."""
    try:
        destino.mkdir(parents=True, exist_ok=True)
        gz = _banco(banco, destino)
        novos = _arquivos(banco, arquivos, destino / "arquivos")
        _podar(destino)
    except (OSError, sqlite3.Error, CopiaRuim) as erro:
        _registrar(banco, None, None, str(erro)[:300])
        return {"erro": str(erro)}
    _registrar(banco, gz.name, gz.stat().st_size, None)
    return {"arquivo": gz.name, "tamanho": gz.stat().st_size, "novos": novos}


def _banco(banco: Path, destino: Path) -> Path:
    solto = destino / ".copiando.db"
    final = destino / f"pauta-{hoje().isoformat()}.db.gz"
    solto_gz = destino / ".copiando.db.gz"
    _apagar_solto(solto)
    try:
        origem = db.conectar(banco)
        alvo = sqlite3.connect(solto)
        try:
            origem.backup(alvo, pages=2000, sleep=0.01)
            alvo.execute("PRAGMA journal_mode = DELETE")  # um arquivo só, sem -wal ao lado
        finally:
            alvo.close()
            origem.close()
        _conferir(solto)
        digito = _sha(solto)
        with solto.open("rb") as a, gzip.open(solto_gz, "wb", compresslevel=6) as b:
            shutil.copyfileobj(a, b, 1024 * 1024)
        with gzip.open(solto_gz, "rb") as f:  # relê o que ficou no disco
            if hashlib.file_digest(f, "sha256").hexdigest() != digito:
                raise CopiaRuim("A cópia gravada não confere com o banco.")
        solto_gz.replace(final)
    finally:
        _apagar_solto(solto)
        solto_gz.unlink(missing_ok=True)
    return final


def _apagar_solto(solto: Path) -> None:
    for x in ("", "-wal", "-shm", "-journal"):
        Path(f"{solto}{x}").unlink(missing_ok=True)


def _conferir(caminho: Path) -> None:
    with contextlib.closing(sqlite3.connect(caminho)) as con:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise CopiaRuim("A cópia do banco está corrompida.")
        if con.execute("PRAGMA foreign_key_check").fetchone():
            raise CopiaRuim("A cópia do banco tem ligações quebradas.")
        if not con.execute("SELECT count(*) FROM pessoa").fetchone()[0]:
            raise CopiaRuim("A cópia do banco está vazia.")


def _sha(caminho: Path) -> str:
    with caminho.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _arquivos(banco: Path, origem: Path, destino: Path) -> int:
    """Arquivo guardado nunca muda: copia só o que falta e confere pela impressão digital."""
    novos, faltam = 0, []
    with contextlib.closing(db.conectar(banco)) as con:
        esperados = con.execute(GUARDADOS).fetchall()
    for x in esperados:
        de, para = origem / x["onde"], destino / x["onde"]
        if para.is_file() and para.stat().st_size == x["tamanho"]:
            continue
        if not de.is_file():
            faltam.append(x["onde"])
            continue
        para.parent.mkdir(parents=True, exist_ok=True)
        solto = para.with_name(f".copiando-{para.name}")
        shutil.copyfile(de, solto)
        if _sha(solto) != x["sha"]:
            solto.unlink()
            faltam.append(x["onde"])
            continue
        solto.replace(para)
        novos += 1
    if faltam:
        raise CopiaRuim(
            f"{len(faltam)} arquivo(s) sumiram ou estragaram no servidor. O banco foi copiado."
        )
    return novos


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
        (destino / f"pauta-{d.isoformat()}.db.gz").unlink()


def _mes(d: date) -> tuple[int, int]:
    return d.year, d.month


def _registrar(banco: Path, arquivo: str | None, tamanho: int | None, erro: str | None) -> None:
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO copia (quando, arquivo, tamanho, erro, fora_em) VALUES (?, ?, ?, ?, "
            "(SELECT max(fora_em) FROM copia))",
            (agora(), arquivo, tamanho, erro),
        )


def ver_se_saiu(banco: Path, destino: Path) -> None:
    """O rclone deixa uma marca quando termina: assim o Pauta sabe que há cópia fora daqui."""
    marca = destino / MARCA_FORA
    if marca.is_file():
        quando = datetime.fromtimestamp(marca.stat().st_mtime, UTC).isoformat(timespec="seconds")
        with db.transacao(banco) as con:
            con.execute(
                "UPDATE copia SET fora_em = ? WHERE id = (SELECT max(id) FROM copia) "
                "AND coalesce(fora_em, '') < ?",
                (quando, quando),
            )


class Robo:
    """Uma cópia por dia, depois da hora marcada; se falhar, tenta a cada hora."""

    def __init__(
        self,
        banco: Path,
        arquivos: Path,
        destino: Path,
        hora: str,
        dizer: Callable[[str], None] = print,
    ) -> None:
        self.banco, self.arquivos, self.destino, self.dizer = banco, arquivos, destino, dizer
        try:
            self.hora = datetime.strptime(hora.strip(), "%H:%M").time()
        except ValueError:
            raise Invalido("PAUTA_COPIA_HORA deve ser como 02:00.") from None
        self.apos: datetime | None = None

    def passo(self, momento: datetime) -> None:
        try:
            ver_se_saiu(self.banco, self.destino)
            tem = (self.destino / f"pauta-{hoje().isoformat()}.db.gz").is_file()
            primeira = not any(NOME.match(x.name) for x in self._pasta())
            if self.apos and momento < self.apos:
                return
            # escritório que ainda não começou. Se já houve cópia, banco vazio é defeito e avisa
            if primeira and not self._tem_gente():
                return
            # feita hoje e com erro nos arquivos: tenta de novo também
            if tem and not self._ultima_falhou():
                return
            if momento.time() < self.hora and not primeira:
                return
            self.apos = momento + timedelta(hours=1)
            r = fazer(self.banco, self.arquivos, self.destino)
            self.dizer(f"cópia: {r.get('erro') or r['arquivo']}")
        except Exception as erro:  # o robô não pode morrer: o alerta de cópia atrasada aparece
            self.apos = momento + timedelta(hours=1)
            self.dizer(f"cópia: {erro}")

    def _pasta(self) -> list[Path]:
        return list(self.destino.iterdir()) if self.destino.is_dir() else []

    def _tem_gente(self) -> bool:
        with db.leitura(self.banco) as con:
            return con.execute("SELECT 1 FROM pessoa LIMIT 1").fetchone() is not None

    def _ultima_falhou(self) -> bool:
        with db.leitura(self.banco) as con:
            x = con.execute("SELECT erro FROM copia ORDER BY id DESC LIMIT 1").fetchone()
        return bool(x and x["erro"])

    def rodar(self, relogio: Callable[[], datetime]) -> None:
        while True:
            self.passo(relogio())
            time.sleep(60)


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


def alerta_fora(con: sqlite3.Connection) -> list[str]:
    s = situacao(con)
    if s["quando"] and _passou(s["fora_em"], ATRASO_FORA):
        return [
            "As cópias de segurança ficam só neste servidor. Se ele se perder, elas se perdem "
            "junto: peça a quem cuida dele para enviá-las a outro lugar."
        ]
    return []


# ---------------------------------------------------------------- voltar uma cópia


def restaurar(banco: Path, arquivos: Path, origem: Path, dia: str | None = None) -> dict[str, Any]:
    """Só num lugar vazio: nunca por cima de um banco que existe."""
    if banco.exists():
        raise Invalido(
            f"Já existe um banco em {banco}.",
            "Pare o servidor e mova o banco atual para outro nome. Não apague: ele pode ser útil.",
        )
    escolhida = _abrir(banco, origem, dia)
    voltaram, faltam = 0, 0
    with db.leitura(banco) as con:
        for x in con.execute(
            "SELECT json_extract(campos_json, '$.guardado_em') AS onde FROM nota "
            "WHERE tipo = 'documento' AND json_extract(campos_json, '$.guardado_em') IS NOT NULL"
        ):
            de, para = origem / "arquivos" / x["onde"], arquivos / x["onde"]
            if para.is_file():
                continue
            if not de.is_file():
                faltam += 1
                continue
            para.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(de, para)
            voltaram += 1
        notas = con.execute("SELECT count(*) AS n FROM nota").fetchone()["n"]
    return {"copia": escolhida.name, "notas": notas, "arquivos": voltaram, "faltam": faltam}


def _abrir(banco: Path, origem: Path, dia: str | None) -> Path:
    """Descompacta e confere a cópia do dia (ou a mais nova) em `banco`, que não existe ainda."""
    copias = sorted(x for x in origem.glob("pauta-*.db.gz") if NOME.match(x.name))
    escolhida = origem / f"pauta-{dia}.db.gz" if dia else (copias[-1] if copias else None)
    if not escolhida or not escolhida.is_file():
        dias = ", ".join(NOME.match(x.name)[1] for x in copias[-10:])
        raise Invalido("Não achei essa cópia.", f"Dias que existem: {dias or 'nenhum'}.")
    banco.parent.mkdir(parents=True, exist_ok=True)
    solto = banco.with_name(".voltando.db")
    _apagar_solto(solto)
    try:
        with gzip.open(escolhida, "rb") as a, solto.open("wb") as b:
            shutil.copyfileobj(a, b, 1024 * 1024)
        _conferir(solto)
        solto.replace(banco)
    except (OSError, EOFError, sqlite3.Error, CopiaRuim) as erro:
        raise Invalido(f"Esta cópia não abre: {erro}", "Tente a do dia anterior.") from None
    finally:
        _apagar_solto(solto)
    db.migrar(banco)
    return escolhida


def ensaiar(banco: Path, origem: Path) -> dict[str, Any]:
    """Volta a cópia mais nova numa pasta à parte, confere cada arquivo e apaga o ensaio (R-159).

    Não toca no banco em uso: só anota que o ensaio foi feito."""
    with tempfile.TemporaryDirectory(prefix="pauta-ensaio-") as pasta:
        volta = Path(pasta) / "pauta.db"
        escolhida = _abrir(volta, origem, None)
        ruins = arquivos = 0
        with contextlib.closing(db.conectar(volta)) as con:
            tipos = dict(
                con.execute(
                    "SELECT tipo, count(*) FROM nota WHERE arquivada = 0 GROUP BY tipo"
                ).fetchall()
            )
            for x in con.execute(GUARDADOS):
                arquivos += 1
                guardado = origem / "arquivos" / x["onde"]
                ruins += not guardado.is_file() or _sha(guardado) != x["sha"]
    if ruins:
        raise Invalido(
            f"A cópia abre, mas {ruins} de {arquivos} arquivos faltam ou estão estragados.",
            "Faça uma cópia nova e ensaie de novo.",
            regra="R-159",
        )
    with db.transacao(banco) as con:
        con.execute(
            "UPDATE copia SET ensaiada_em = ? WHERE id = (SELECT max(id) FROM copia "
            "WHERE arquivo = ?)",
            (agora(), escolhida.name),
        )
    return {"copia": escolhida.name, "tipos": tipos, "arquivos": arquivos}


# ---------------------------------------------------------------- levar tudo embora (R-61)


def _celula(valor: Any) -> Any:
    """Planilha executa texto que começa com sinal: o apóstrofo o mantém como texto."""
    if isinstance(valor, list | dict):
        valor = json.dumps(valor, ensure_ascii=False)
    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + valor
    return valor


def exportar(banco: Path, arquivos: Path, destino: Path) -> dict[str, Any]:
    """Um .zip com uma planilha por tipo, tudo em JSON e os arquivos. Inclui sigilosos."""
    if destino.exists():
        raise Invalido(f"{destino} já existe.", "Escolha outro nome.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    solto = destino.with_name(f".{destino.name}")
    contas: dict[str, int] = {}
    try:
        with db.leitura(banco) as con, zipfile.ZipFile(solto, "w", zipfile.ZIP_DEFLATED) as z:
            con.execute("BEGIN")  # retrato único: ninguém muda nada no meio
            pessoas = [
                dict(x)
                for x in con.execute("SELECT id, nome, email, oab, papel, ativo FROM pessoa")
            ]
            nomes = {p["id"]: p["nome"] for p in pessoas}
            titulos = {x["id"]: x["titulo"] for x in con.execute("SELECT id, titulo FROM nota")}
            z.writestr("equipe.json", json.dumps(pessoas, ensure_ascii=False, indent=1))
            for (tipo,) in con.execute("SELECT DISTINCT tipo FROM nota ORDER BY tipo").fetchall():
                notas = []
                for x in con.execute("SELECT * FROM nota WHERE tipo = ? ORDER BY rowid", (tipo,)):
                    n = dict(x)
                    n["campos"] = json.loads(n.pop("campos_json"))
                    notas.append(n)
                contas[tipo] = len(notas)
                z.writestr(f"json/{tipo}.json", json.dumps(notas, ensure_ascii=False, indent=1))
                z.writestr(f"planilhas/{tipo}.csv", _planilha(notas, nomes | titulos))
            for nome in ("vinculo", "evento"):
                tudo = [dict(x) for x in con.execute(f"SELECT * FROM {nome}")]
                z.writestr(f"json/{nome}.json", json.dumps(tudo, ensure_ascii=False))
            guardados = {
                x["onde"]
                for x in con.execute(
                    "SELECT json_extract(campos_json, '$.guardado_em') AS onde FROM nota "
                    "WHERE tipo = 'documento'"
                )
                if x["onde"]
            }
            for onde in sorted(guardados):
                ha = (arquivos / onde).is_file()
                if ha:
                    z.write(arquivos / onde, f"arquivos/{onde}")
                conta = "arquivos" if ha else "arquivos que faltam"
                contas[conta] = contas.get(conta, 0) + 1
        solto.replace(destino)
    finally:
        solto.unlink(missing_ok=True)
    return contas


def _planilha(notas: list[dict[str, Any]], legivel: dict[str, str]) -> bytes:
    """CSV que o Excel em português abre com dois cliques; ids de pessoa e nota viram nomes."""
    colunas = list(dict.fromkeys(c for n in notas for c in n["campos"]))
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=";")
    w.writerow(["id", "titulo", "arquivada", "criada_em", *colunas, "texto"])
    for n in notas:
        valores = [n["campos"].get(c) for c in colunas]
        valores = [legivel.get(v, v) if isinstance(v, str) else v for v in valores]
        linha = [n["id"], n["titulo"], n["arquivada"], n["criada_em"], *valores, n["corpo_md"]]
        w.writerow([_celula(v) for v in linha])
    return ("\ufeff" + saida.getvalue()).encode()
