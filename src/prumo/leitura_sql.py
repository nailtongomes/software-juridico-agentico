"""SQL livre para a IA de fora montar a exportação que o outro sistema pede (R-366 a R-368).

A pergunta nunca toca no banco do escritório. O que aquele endereço pode ver é copiado, a cada
pergunta, para um banco provisório com nomes simples, e o SQL roda lá. O que não pode sair não está
lá: não há consulta, por mais esperta, que o alcance.
"""

import contextlib
import csv
import io
import json
import re
import sqlite3
import threading
import time
from collections.abc import Iterator
from typing import Any

from prumo import catalogo, levar
from prumo.acesso import Ator, clausula_visivel, sem_sigilo
from prumo.erros import Conflito, Invalido
from prumo.relogio import local

TIPOS = (
    "cliente",
    "contato",
    "caso",
    "processo",
    "prazo",
    "tarefa",
    "compromisso",
    "contrato",
    "valor",
    "risco",
    "publicacao",
    "documento",
    "noticia",
    "lead",
    "conhecimento",
    "nota",
)
OUTRAS = {
    "andamento": ("processo", "data", "texto", "fonte"),
    "ligacao": ("contato", "com", "papel"),
    "equipe": ("id", "nome", "oab", "papel"),
}
COMUNS = ("id", "titulo", "caso", catalogo.OUTROS, "texto", "criada_em", "mudada_em")
MAX_SQL = 20_000
MAX_LINHAS, MAX_LETRAS = 20_000, 10_000_000
SEGUNDOS = 5
_vagas = threading.BoundedSemaphore(2)
_PODE = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
}

# o caso da nota é daquele cliente
_DO_CLIENTE = (
    "EXISTS (SELECT 1 FROM nota k WHERE k.id = {a}.caso_id "
    "AND json_extract(k.campos_json, '$.cliente') = :cliente)"
)

_LIGADOS = (
    "SELECT v.origem_id AS contato, v.destino_id AS com, v.rotulo FROM vinculo v "
    "JOIN nota c ON c.id = v.origem_id AND c.tipo = 'contato' UNION "
    "SELECT v.destino_id, v.origem_id, v.rotulo FROM vinculo v "
    "JOIN nota c ON c.id = v.destino_id AND c.tipo = 'contato'"
)


def colunas(tipo: str) -> list[str]:
    """Os campos do tipo e mais o que toda nota tem, sem repetir nome."""
    campos = [c for c in catalogo.tipo(tipo).schema["properties"] if c != "sigiloso"]
    comuns = [c for c in COMUNS if not (tipo == "caso" and c == "caso")]
    return ["id", *campos, *(c for c in comuns if c != "id" and c not in campos)]


def esquema() -> list[str]:
    """Uma linha por tabela, para a IA."""
    return [
        *(f"- `{t}`: {', '.join(colunas(t))}" for t in TIPOS),
        *(f"- `{t}`: {', '.join(c)}" for t, c in OUTRAS.items()),
    ]


def sigilosos(con: sqlite3.Connection, socio: Ator, cliente: str = "") -> int:
    """Quantos casos ficam de fora: a pessoa precisa saber, para levar à mão."""
    clausula, p = clausula_visivel(socio)
    return con.execute(
        f"SELECT count(*) AS n FROM nota n WHERE n.tipo = 'caso' AND n.sigiloso = 1 AND {clausula} "
        "AND (:cliente = '' OR json_extract(n.campos_json, '$.cliente') = :cliente)",
        {**p, "cliente": cliente},
    ).fetchone()["n"]


def perguntar(
    con: sqlite3.Connection, socio: Ator, sql: str, cliente: str = ""
) -> dict[str, list[Any]]:
    """Responde um SELECT. `cliente`: só o que é dele, quando o sistema é o de um cliente."""
    sql = (sql or "").strip()
    if not sql:
        raise Invalido("Falta o `sql`.", "Ex.: SELECT nome, cpf_cnpj FROM cliente")
    if len(sql) > MAX_SQL:
        raise Invalido(f"O SQL passa de {MAX_SQL} letras.")
    if not _vagas.acquire(timeout=10):
        raise Conflito("Há outras consultas rodando.", "Espere um minuto e tente de novo.")
    try:
        # sem nome: um arquivo provisório que o SQLite apaga sozinho e que não enche a memória
        with contextlib.closing(sqlite3.connect("")) as solto:
            _encher(solto, con, socio, sql, cliente)
            return _rodar(solto, sql)
    finally:
        _vagas.release()


# ---------------------------------------------------------------- o que vai para o provisório


def _encher(
    solto: sqlite3.Connection, con: sqlite3.Connection, socio: Ator, sql: str, cliente: str
) -> None:
    solto.execute("PRAGMA journal_mode = OFF")
    ditas = set(re.findall(r"\w+", sql.lower()))
    for tabela in (*TIPOS, *OUTRAS):
        cols = colunas(tabela) if tabela in TIPOS else OUTRAS[tabela]
        solto.execute(f"CREATE TABLE {tabela} ({', '.join(f'"{c}"' for c in cols)})")
        if tabela not in ditas:  # vazia, só para o erro de digitação aparecer como erro
            continue
        linhas = (
            _notas(con, socio, tabela, cols, cliente)
            if tabela in TIPOS
            else _outras(con, socio, tabela, cliente)
        )
        solto.executemany(f"INSERT INTO {tabela} VALUES ({', '.join('?' * len(cols))})", linhas)
    solto.commit()


def _alcance(socio: Ator, a: str, cliente: str) -> tuple[str, dict[str, str]]:
    """Do escritório, sem nota particular, sem caso sigiloso e, se for o caso, de um cliente só."""
    clausula, p = clausula_visivel(socio, a)
    regra = f"{clausula} AND {a}.visibilidade = 'escritorio' AND {sem_sigilo(a)}"
    if cliente:
        regra += (
            f" AND ({a}.id = :cliente OR {_DO_CLIENTE.format(a=a)} OR ({a}.caso_id IS NULL "
            f"AND json_extract({a}.campos_json, '$.cliente') = :cliente))"
        )
    return regra, {**p, "cliente": cliente}


def _dos_contatos(socio: Ator, cliente: str) -> tuple[str, dict[str, str]]:
    """O contato vai pelas ligações dele: a parte contrária de um caso sigiloso também é sigilo."""
    regra, p = _alcance(socio, "n", "")
    aberta, _ = _alcance(socio, "m", cliente)
    de_caso = f"SELECT l.contato FROM ({_LIGADOS}) l JOIN nota m ON m.id = l.com WHERE m.caso_id"
    passa = f"n.id IN ({de_caso} IS NOT NULL AND {aberta})"
    if not cliente:
        passa = f"({passa} OR n.id NOT IN ({de_caso} IS NOT NULL))"
    return f"{regra} AND {passa}", {**p, "cliente": cliente}


def _notas(
    con: sqlite3.Connection, socio: Ator, tipo: str, cols: list[str], cliente: str
) -> Iterator[list[Any]]:
    regra, p = _dos_contatos(socio, cliente) if tipo == "contato" else _alcance(socio, "n", cliente)
    for x in con.execute(
        "SELECT n.id, n.titulo, n.caso_id, n.corpo_md, n.campos_json, n.criada_em, "
        f"n.atualizada_em FROM nota n WHERE n.tipo = :tipo AND {regra} ORDER BY n.criada_em, n.id",
        {**p, "tipo": tipo},
    ):
        linha = {
            "id": x["id"],
            "titulo": x["titulo"],
            "caso": x["caso_id"],
            "texto": x["corpo_md"],
            "criada_em": local(x["criada_em"]),
            "mudada_em": local(x["atualizada_em"]),
            **json.loads(x["campos_json"]),
        }
        yield [_simples(linha.get(c)) for c in cols]


def _outras(
    con: sqlite3.Connection, socio: Ator, tabela: str, cliente: str
) -> Iterator[tuple[Any, ...]]:
    if tabela == "equipe":
        sql, p = "SELECT id, nome, oab, papel FROM pessoa WHERE ativo = 1 ORDER BY nome", {}
    elif tabela == "andamento":
        regra, p = _alcance(socio, "n", cliente)
        sql = (
            "SELECT a.processo_id, a.data, a.texto, a.fonte FROM andamento a "
            f"JOIN nota n ON n.id = a.processo_id WHERE {regra} ORDER BY a.data, a.id"
        )
    else:
        dele, p = _dos_contatos(socio, cliente)
        delas, _ = _alcance(socio, "o", cliente)
        sql = (
            f"SELECT l.contato, l.com, l.rotulo FROM ({_LIGADOS}) l "
            "JOIN nota n ON n.id = l.contato JOIN nota o ON o.id = l.com "
            f"WHERE {dele} AND {delas} ORDER BY 1, 2"
        )
    return (tuple(x) for x in con.execute(sql, p))


def _simples(v: Any) -> Any:
    return json.dumps(v, ensure_ascii=False) if isinstance(v, list | dict) else v


# ---------------------------------------------------------------- a pergunta


def _rodar(solto: sqlite3.Connection, sql: str) -> dict[str, list[Any]]:
    solto.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
    solto.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 100)
    solto.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
    solto.set_authorizer(
        lambda acao, _a, funcao, *_: (
            sqlite3.SQLITE_OK
            if acao in _PODE and (funcao or "").lower() != "load_extension"
            else sqlite3.SQLITE_DENY
        )
    )
    fim = time.monotonic() + SEGUNDOS
    solto.set_progress_handler(lambda: time.monotonic() > fim, 10_000)
    linhas: list[list[Any]] = []
    letras = 0
    try:
        cursor = solto.execute(sql)
        for x in cursor:
            linhas.append([y.decode("utf-8", "replace") if isinstance(y, bytes) else y for y in x])
            letras += sum(len(y) for y in linhas[-1] if isinstance(y, str))
            if len(linhas) > MAX_LINHAS or letras > MAX_LETRAS:
                raise Invalido(  # cortar calado faria a pessoa achar que levou tudo
                    f"A resposta passa de {MAX_LINHAS} linhas ou de {MAX_LETRAS // 1_000_000} MB.",
                    "Divida: ORDER BY id LIMIT 5000 OFFSET 0, depois 5000, e assim por diante.",
                )
    except (sqlite3.Error, sqlite3.Warning, UnicodeError) as erro:
        raise _explicar(erro) from None
    if cursor.description is None:
        raise Invalido("Só leitura: mande um SELECT.", regra="R-366")
    return {"colunas": [c[0] for c in cursor.description], "linhas": linhas}


def em_csv(d: dict[str, list[Any]], separador: str = ";") -> bytes:
    """Ponto e vírgula é o que o Excel em português lê; vírgula, o que alguns sistemas pedem."""
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=separador, lineterminator="\r\n")
    w.writerow([levar.celula(c) for c in d["colunas"]])
    w.writerows([levar.celula(y) for y in x] for x in d["linhas"])
    # só o Excel precisa da marca no começo; num sistema, ela suja o nome da primeira coluna (R-408)
    return saida.getvalue().encode("utf-8-sig" if separador == ";" else "utf-8")


def _explicar(erro: Exception) -> Invalido:
    dito = str(erro)
    if "interrupted" in dito:
        return Invalido(
            f"A consulta passou de {SEGUNDOS} segundos.", "Junte menos tabelas ou use LIMIT."
        )
    if "not authorized" in dito or "prohibited" in dito:
        return Invalido("Só leitura: mande um SELECT.", regra="R-366")
    if "one statement" in dito:
        return Invalido("Mande um SELECT por vez.")
    return Invalido(
        f"O SQL não rodou: {dito}.",
        "É SQLite. As tabelas e colunas estão no começo deste endereço.",
    )
