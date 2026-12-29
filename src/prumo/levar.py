"""Levar os dados embora e abrir o pacote em outro lugar (R-61, R-234 a R-236).

O pacote é um .zip com o banco pronto para outro Prumo, planilhas que o Excel abre e tudo em JSON.
Sai de uma cópia única do banco: ninguém muda nada no meio. As chaves de acesso ficam: quem guarda o
pacote tem os dados, não a entrada no sistema em uso.
"""

import contextlib
import csv
import io
import json
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from collections.abc import Iterable, Iterator
from datetime import timedelta
from itertools import chain
from pathlib import Path
from typing import Any, BinaryIO

from prumo import acompanhar, convites, copia, db, espera, textos
from prumo.acesso import Ator
from prumo.catalogo import OUTROS
from prumo.erros import Conflito, Invalido
from prumo.relogio import agora, dizer_passado, hoje, local

FORMATO = "prumo-pacote/1"
BANCO = "prumo.db"
FICHA = "pacote.json"
LEVOU = "levou os dados"
COPIOU = "baixou a cópia de segurança"
AVISAR_DIAS = 7

# Chave de acesso não viaja. A ordem respeita as ligações entre as tabelas.
CHAVES = ("codigo_acesso", "autorizacao", "renovacao", "app_ia", "token", "link")
# A situação do servidor antigo: levada junto, diria que no novo já há cópia de segurança.
DO_SERVIDOR = ("copia", "rotina", "aviso_fora", "uso_mcp", "medida", "plano", "casa")
# o que já sai de outro jeito, ou só serve ao programa
FORA_DO_JSON = (*CHAVES, "nota", "pessoa", "extensao", "canal")
_um_por_vez = threading.Lock()
# "+55 84 9…" e "-12,50" não são fórmula: com o apóstrofo, outro sistema leria o telefone errado
_FORMULA = re.compile(r"[=@\t\r]|[+-](?![\d\s().,/-]*$)")


# ---------------------------------------------------------------- fazer o pacote


def pacote(
    banco: Path,
    destino: Path,
    ator: Ator | None = None,
    escritorio: str = "Escritório",
    sozinha: bool = False,
) -> dict[str, Any]:
    """Grava o pacote em `destino`. `ator` None é quem cuida do servidor, pela linha de comando.

    Pela tela, a nota particular de um colega fica de fora: nem o sócio a vê (R-41). `sozinha`: a
    cópia de toda semana, que os sócios já sabem que existe e não avisa a cada vez (R-386)."""
    if ator:
        convites.exigir_socio(ator)
    if destino.exists():
        raise Invalido(f"{destino} já existe.", "Escolha outro nome.")
    if not _um_por_vez.acquire(blocking=False):
        raise Conflito("Já há um pacote sendo preparado.", "Espere um minuto e tente de novo.")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        varrer(destino.parent)
        _exigir_espaco(destino.parent, banco)
        with tempfile.TemporaryDirectory(prefix=".levando-", dir=destino.parent) as pasta:
            retrato, solto = Path(pasta) / BANCO, Path(pasta) / "pacote.zip"
            copia.retratar(banco, retrato)
            particulares, vazias = _limpar(retrato, ator)
            copia.conferir(retrato)
            ficha = {
                "formato": FORMATO,
                "escritorio": escritorio,
                "gerado_em": agora(),
                "por": ator.nome if ator else "quem cuida do servidor",
                "particulares_de_fora": particulares,
            }
            _montar(retrato, solto, ficha, vazias)
            solto.replace(destino)
    except (OSError, sqlite3.Error, copia.CopiaRuim) as erro:
        raise Invalido(f"O pacote não saiu: {erro}", "Avise quem cuida do servidor.") from None
    finally:
        _um_por_vez.release()
    _registrar(banco, ator, destino.stat().st_size, COPIOU if sozinha else LEVOU)
    return ficha


def baixar(banco: Path, ator: Ator, escritorio: str, sozinha: bool = False) -> BinaryIO:
    """O pacote para a tela. O arquivo já não tem nome no disco quando começa a descer: se a conexão
    cair no meio, nada fica para trás no servidor."""
    if not sozinha:
        convites.exigir_socio(ator)
        with db.transacao(banco) as con:
            espera.exigir_dados(con, ator)
    solto = banco.parent / f".levando-{secrets.token_hex(8)}.zip"
    try:
        pacote(banco, solto, ator, escritorio, sozinha)
        return solto.open("rb")
    finally:
        solto.unlink(missing_ok=True)


def varrer(pasta: Path) -> None:
    """O servidor caiu no meio de um pacote: o que sobrou tem os dados de todos, e sai."""
    limite = time.time() - 3600
    for x in pasta.glob(".levando-*"):
        with contextlib.suppress(OSError):
            if x.stat().st_mtime < limite:
                shutil.rmtree(x) if x.is_dir() else x.unlink()


def _exigir_espaco(pasta: Path, banco: Path) -> None:
    precisa = 3 * banco.stat().st_size + 20_000_000
    if shutil.disk_usage(pasta).free < precisa:
        raise Invalido(
            f"Falta espaço no servidor: o pacote precisa de {precisa // 1_000_000} MB livres.",
            "Avise quem cuida do servidor.",
        )


def _limpar(retrato: Path, ator: Ator | None) -> tuple[dict[str, int], set[str]]:
    """Tira as chaves e, pela tela, o que é particular dos colegas: de quem, quantas e quais."""
    with contextlib.closing(db.conectar(retrato)) as con:
        con.execute("PRAGMA journal_mode = DELETE")  # um arquivo só, sem -wal ao lado
        con.execute("BEGIN IMMEDIATE")
        textos.devolver(con)  # quem leva, leva o texto inteiro
        for tabela in (*CHAVES, *DO_SERVIDOR):
            con.execute(f"DELETE FROM {tabela}")
        con.execute(
            "UPDATE extensao SET hash = 'sem chave ' || id, "
            "desligada_em = coalesce(desligada_em, ?)",
            (agora(),),
        )
        con.execute("UPDATE canal SET codigo = NULL")
        tirou = _tirar_particulares(con, ator.pessoa_id) if ator else ({}, set())
        con.execute("COMMIT")
        con.execute("VACUUM")  # o que foi apagado some também do arquivo
    return tirou


def _tirar_particulares(con: sqlite3.Connection, eu: str) -> tuple[dict[str, int], set[str]]:
    """A linha fica, vazia e arquivada, para nenhuma ligação quebrar. O conteúdo não vai."""
    con.execute(
        "CREATE TEMP TABLE particular AS SELECT id FROM nota "
        "WHERE visibilidade = 'privado' AND dono_id != ?",
        (eu,),
    )
    # o comentário ou o arquivo de uma nota particular também é
    con.execute(
        "INSERT INTO particular SELECT id FROM nota WHERE dono_id != ? "
        "AND id NOT IN (SELECT id FROM particular) AND coalesce("
        "json_extract(campos_json, '$.sobre'), json_extract(campos_json, '$.trabalho')) "
        "IN (SELECT id FROM particular)",
        (eu,),
    )
    de_quem = con.execute(
        "SELECT p.nome, count(*) AS n FROM nota n JOIN pessoa p ON p.id = n.dono_id "
        "WHERE n.id IN (SELECT id FROM particular) GROUP BY p.id ORDER BY p.nome"
    ).fetchall()
    dela = "IN (SELECT id FROM particular)"
    con.execute(
        "UPDATE nota SET titulo = 'Nota particular', corpo_md = '', campos_json = '{}', "
        f"arquivada = 1 WHERE id {dela}"
    )
    # só nesta cópia, que ainda não é de ninguém: a trava do histórico volta logo em seguida (R-393)
    travas = con.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'evento'"
    ).fetchall()
    for x in travas:
        con.execute(f"DROP TRIGGER {x['name']}")
    con.execute(f"UPDATE evento SET antes_json = NULL, depois_json = NULL WHERE nota_id {dela}")
    for x in travas:
        con.execute(x["sql"])
    con.execute(f"DELETE FROM nota_busca WHERE nota_id {dela}")
    con.execute(f"DELETE FROM vinculo WHERE origem_id {dela} OR destino_id {dela}")
    con.execute(f"DELETE FROM ia_nomes WHERE nota_id {dela}")
    con.execute(f"DELETE FROM radar WHERE nota_id {dela} OR cliente_id {dela}")
    con.execute(f"DELETE FROM andamento WHERE processo_id {dela}")
    quais = {x["id"] for x in con.execute("SELECT id FROM particular")}
    con.execute("DROP TABLE particular")
    return {x["nome"]: x["n"] for x in de_quem}, quais


def _montar(retrato: Path, solto: Path, ficha: dict[str, Any], vazias: set[str]) -> None:
    contas: dict[str, int] = {}
    with (
        contextlib.closing(sqlite3.connect(retrato)) as con,
        zipfile.ZipFile(solto, "w", zipfile.ZIP_DEFLATED) as z,
    ):
        con.row_factory = sqlite3.Row
        pessoal = "SELECT id, nome, email, oab, papel, ativo FROM pessoa"
        equipe = [dict(x) for x in con.execute(pessoal)]
        legivel = {x["id"]: x["titulo"] for x in con.execute("SELECT id, titulo FROM nota")}
        legivel |= {p["id"]: p["nome"] for p in equipe}
        _json(z, "equipe.json", equipe)
        for (tipo,) in con.execute("SELECT DISTINCT tipo FROM nota ORDER BY tipo").fetchall():
            colunas = dict.fromkeys(c for n in _notas(con, tipo, vazias) for c in _colunas(n))
            if quantas := _json(z, f"json/{tipo}.json", _notas(con, tipo, vazias)):
                contas[tipo] = quantas
                _planilha(z, f"planilhas/{tipo}.csv", _notas(con, tipo, vazias), colunas, legivel)
        for nome in _outras_tabelas(con):
            _json(z, f"json/{nome}.json", (dict(x) for x in con.execute(f'SELECT * FROM "{nome}"')))
        ficha["contas"] = contas
        z.writestr(FICHA, json.dumps(ficha, ensure_ascii=False, indent=1))
        z.writestr("LEIA-ME.txt", _leia_me(ficha).encode("utf-8-sig"))
        z.write(retrato, BANCO)


def _outras_tabelas(con: sqlite3.Connection) -> list[str]:
    return [
        x["name"]
        for x in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
        if x["name"] not in FORA_DO_JSON and not x["name"].startswith(("sqlite_", "nota_busca"))
    ]


def _notas(con: sqlite3.Connection, tipo: str, vazias: set[str]) -> Iterator[dict[str, Any]]:
    """Uma a uma: o pacote de um escritório grande não pode tomar a memória do servidor."""
    for x in con.execute("SELECT * FROM nota WHERE tipo = ? ORDER BY rowid", (tipo,)):
        if x["id"] not in vazias:
            n = dict(x)
            n["campos"] = json.loads(n.pop("campos_json"))
            yield n


def _colunas(n: dict[str, Any]) -> dict[str, Any]:
    """O que a casa anota do seu jeito vira coluna, como os campos do Prumo (R-258)."""
    campos = dict(n["campos"])
    return {**campos.pop(OUTROS, {}), **campos}


def _json(z: zipfile.ZipFile, nome: str, linhas: Iterable[dict[str, Any]]) -> int:
    """Uma lista em JSON, um item por linha. Sem nenhum, o arquivo nem é criado."""
    itens = iter(linhas)
    primeiro = next(itens, None)
    if primeiro is None:
        return 0
    quantos = 0
    with z.open(nome, "w", force_zip64=True) as f:
        for x in chain([primeiro], itens):
            f.write(b",\n" if quantos else b"[\n")
            f.write(json.dumps(x, ensure_ascii=False, default=str).encode())
            quantos += 1
        f.write(b"\n]\n")
    return quantos


def celula(valor: Any) -> Any:
    """Planilha executa texto que começa com sinal: o apóstrofo o mantém como texto."""
    if isinstance(valor, list | dict):
        valor = json.dumps(valor, ensure_ascii=False)
    if isinstance(valor, str) and _FORMULA.match(valor):
        return "'" + valor
    return valor


def _planilha(
    z: zipfile.ZipFile,
    nome: str,
    notas: Iterable[dict[str, Any]],
    colunas: Iterable[str],
    legivel: dict[str, str],
) -> None:
    """CSV que o Excel em português abre com dois cliques; ids de pessoa e nota viram nomes."""
    with (
        z.open(nome, "w", force_zip64=True) as cru,
        io.TextIOWrapper(cru, encoding="utf-8-sig", newline="") as saida,
    ):
        w = csv.writer(saida, delimiter=";")
        w.writerow(["id", "titulo", "arquivada", "criada_em", *colunas, "texto"])
        for n in notas:
            campos = _colunas(n)
            valores = [campos.get(c) for c in colunas]
            valores = [legivel.get(v, v) if isinstance(v, str) else v for v in valores]
            linha = [n["id"], n["titulo"], n["arquivada"], n["criada_em"], *valores, n["corpo_md"]]
            w.writerow([celula(v) for v in linha])


def _leia_me(ficha: dict[str, Any]) -> str:
    dia = "/".join(reversed(local(ficha["gerado_em"])[:10].split("-")))
    fora = ", ".join(f"{n} de {nome}" for nome, n in ficha["particulares_de_fora"].items())
    particulares = (
        f"- Notas particulares dos colegas, que só eles veem: {fora}. Quem cuida do servidor leva\n"
        "  tudo com o comando `prumo exportar`.\n"
        if fora
        else ""
    )
    return f"""DADOS DE {ficha["escritorio"].upper()}
Gerado em {dia} por {ficha["por"]}.

ATENÇÃO: aqui estão todos os clientes e casos, inclusive os sigilosos. Guarde num lugar protegido,
não mande por e-mail e apague quando não precisar mais.

O QUE HÁ AQUI
- planilhas: uma por assunto (clientes, casos, prazos…). Abrem no Excel com dois cliques.
- json: os mesmos dados e o histórico, para outro sistema ler.
- prumo.db: o banco inteiro, pronto para outro Prumo.

O QUE NÃO VEM
- Os documentos: eles ficam no Drive do escritório. Aqui estão os links.
- Convites, senhas e conexões das IAs. No lugar novo, cada pessoa recebe outro convite.
- As configurações do servidor, como a senha do e-mail que manda os avisos.
{particulares}
PARA ABRIR EM OUTRO PRUMO
Quem cuida do servidor novo roda um destes:

  prumo restaurar --de este-arquivo.zip    (servidor só deste escritório, ainda vazio)
  prumo novo --de este-arquivo.zip         (servidor com vários escritórios)

Depois de conferir que está tudo lá, desligue o antigo: com os dois ligados, os avisos saem em dobro
e os dados se separam.
"""


# ---------------------------------------------------------------- quem levou (R-235)


def abriu(con: sqlite3.Connection, ator: Ator, para: str) -> None:
    """Uma IA de fora passou a poder ler tudo: os outros sócios ficam sabendo (R-369)."""
    con.execute(
        "INSERT INTO evento (quando, pessoa_id, via, acao, depois_json) VALUES (?, ?, ?, ?, ?)",
        (agora(), ator.pessoa_id, ator.via, LEVOU, json.dumps({"para": para})),
    )


def _registrar(banco: Path, ator: Ator | None, tamanho: int, acao: str) -> None:
    with db.transacao(banco, sem_teto=True) as con:
        con.execute(
            "INSERT INTO evento (quando, pessoa_id, via, acao, depois_json) VALUES (?, ?, ?, ?, ?)",
            (
                agora(),
                ator.pessoa_id if ator else None,
                ator.via if ator else "cli",
                acao,
                json.dumps({"tamanho": tamanho}),
            ),
        )


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Todo sócio fica sabendo, também quem levou: se não foi a pessoa, o link dela vazou."""
    if ator.papel != "socio":
        return []
    desde = (hoje() - timedelta(days=AVISAR_DIAS)).isoformat()
    x = con.execute(
        "SELECT e.quando, p.nome, json_extract(e.depois_json, '$.para') AS para "
        "FROM evento e LEFT JOIN pessoa p ON p.id = e.pessoa_id "
        "WHERE e.nota_id IS NULL AND e.acao = ? AND e.quando >= ? ORDER BY e.id DESC LIMIT 1",
        (LEVOU, desde),
    ).fetchone()
    if not x:
        return []
    fez = (
        "ligou a cópia de segurança num computador, que baixa todos os dados do escritório"
        if x["para"] == acompanhar.COPIA
        else f"liberou os dados do escritório para uma IA levar a {x['para']}"
        if x["para"]
        else "baixou todos os dados do escritório"
    )
    return [
        f"{x['nome'] or 'Quem cuida do servidor'} {fez} "
        f"({dizer_passado(local(x['quando']))}). Não foi combinado? Veja na tela Equipe quem tem "
        "acesso."
    ]


# ---------------------------------------------------------------- abrir o pacote (R-236)


def abrir(banco: Path, pacote: Path) -> dict[str, Any]:
    """Põe o banco do pacote num lugar vazio, confere e atualiza. Nunca por cima."""
    if banco.exists():
        raise Invalido(
            f"Já existe um banco em {banco}.",
            "Pare o servidor e mova o banco atual para outro nome. Não apague: ele pode ser útil.",
        )
    if not pacote.is_file():
        raise Invalido(f"Não achei o arquivo {pacote}.")
    banco.parent.mkdir(parents=True, exist_ok=True)
    solto = banco.with_name(".abrindo.db")
    copia.apagar_solto(solto)
    try:
        with zipfile.ZipFile(pacote) as z:
            ficha = json.loads(z.read(FICHA))
            if ficha.get("formato") != FORMATO:
                raise KeyError(FICHA)
            if shutil.disk_usage(banco.parent).free < z.getinfo(BANCO).file_size + 20_000_000:
                raise Invalido("Falta espaço em disco para abrir este pacote.")
            with z.open(BANCO) as a, solto.open("wb") as b:
                shutil.copyfileobj(a, b, 1024 * 1024)
        copia.conferir(solto)
        with contextlib.closing(sqlite3.connect(solto)) as con:
            if con.execute("PRAGMA user_version").fetchone()[0] > db.ultima_versao():
                raise Invalido(
                    "Este pacote veio de uma versão mais nova do Prumo.",
                    "Atualize o programa aqui e tente de novo.",
                )
        solto.replace(banco)
    except KeyError:
        raise Invalido("Este .zip não é um pacote do Prumo.") from None
    except (OSError, EOFError, ValueError, zipfile.BadZipFile, sqlite3.Error, copia.CopiaRuim) as e:
        raise Invalido(f"O pacote não abre: {e}", "Baixe-o de novo e tente outra vez.") from None
    finally:
        copia.apagar_solto(solto)
    db.migrar(banco)
    return ficha
