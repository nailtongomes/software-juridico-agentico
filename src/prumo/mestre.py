"""O banco mestre: os pedidos de todos os escritórios chegam a quem faz o Prumo (R-287, R-288).

É um arquivo à parte, de quem hospeda. Guarda o que a pessoa escreveu e mandou, de qual escritório
e em que versão, e os perfis que ela publica para outros advogados (`rede.py`); nunca caso, cliente
ou publicação. Se ele parar, os escritórios continuam: o pedido fica guardado lá e a resposta é
gravada no banco do escritório, onde a pessoa a lê.
"""

import hashlib
import hmac
import json
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from prumo import db
from prumo.erros import Invalido, NaoEncontrado
from prumo.ids import novo_id
from prumo.relogio import agora, hoje, local

ANDAMENTOS = {
    "novo": "Novo",
    "vou_fazer": "Vou fazer",
    "nao_vou": "Não vou fazer",
    "pronto": "Pronto",
}
ABERTOS = ("novo", "vou_fazer")
SEM_USO = timedelta(days=90)
ESQUEMA = """
CREATE TABLE pedido (
    id          TEXT PRIMARY KEY,
    banco       TEXT NOT NULL,              -- o arquivo do escritório, para onde volta a resposta
    chamado     TEXT NOT NULL,              -- o id do pedido lá
    escritorio  TEXT NOT NULL,
    pessoa      TEXT NOT NULL,
    papel       TEXT NOT NULL,
    tipo        TEXT NOT NULL,              -- erro, ideia ou receita
    titulo      TEXT NOT NULL,
    texto       TEXT NOT NULL,
    versao      TEXT NOT NULL,
    chegou_em   TEXT NOT NULL,
    junto_de    TEXT REFERENCES pedido(id), -- é o mesmo que outro
    andamento   TEXT NOT NULL DEFAULT 'novo',
    resposta    TEXT,
    na_versao   TEXT,
    mudou_em    TEXT,
    entregue    INTEGER NOT NULL DEFAULT 1, -- 0: a resposta não chegou ao escritório
    UNIQUE (banco, chamado)
);
CREATE TABLE chave (
    hash        TEXT PRIMARY KEY,
    criada_em   TEXT NOT NULL,
    usada_em    TEXT NOT NULL
);
"""

# quem criou a própria conta, ou espera a vez (R-293): o cadastro, e nada do escritório por dentro
CONTAS = """
CREATE TABLE conta (
    id          TEXT PRIMARY KEY,
    nome        TEXT NOT NULL,
    escritorio  TEXT NOT NULL,
    oab         TEXT UNIQUE,
    email       TEXT UNIQUE,
    estado      TEXT NOT NULL,              -- criando, criada ou espera
    codigo      TEXT,                       -- do escritório, depois de criado
    por         TEXT NOT NULL,              -- tela, ia ou login
    termos      TEXT NOT NULL,              -- a versão que a pessoa aceitou
    pediu_em    TEXT NOT NULL,
    comecou_em  TEXT,                       -- parado em criando: o servidor caiu no meio
    liberada_em TEXT
)
"""

# quem oferece serviço a outros advogados (R-428)
REDE = """
CREATE TABLE perfil (
    id          TEXT PRIMARY KEY,
    banco       TEXT NOT NULL,              -- o arquivo do escritório de quem publicou
    dono        TEXT NOT NULL,              -- a pessoa, ou "casa"
    pessoa      TEXT NOT NULL,              -- quem publicou
    dados       TEXT NOT NULL,              -- o que aparece
    busca       TEXT NOT NULL,              -- o mesmo, em palavras sem acento
    laboratorio INTEGER NOT NULL DEFAULT 0, -- escritório inventado só vê e é visto por outro igual
    codigo      TEXT NOT NULL UNIQUE,       -- do link público
    criado_em   TEXT NOT NULL,
    vale_desde  TEXT NOT NULL,              -- a última vez que a pessoa disse que ainda vale
    lembrado_em TEXT,
    UNIQUE (banco, dono)
)
"""
SEM_RECADO = "DROP TABLE IF EXISTS recado; DROP TABLE IF EXISTS bloqueio"  # D-292
# a chave que só lê números, e onde o programa falhou (R-471, R-472)
MEDIDAS = """
CREATE TABLE chave_das_medidas (
    hash        TEXT PRIMARY KEY,
    criada_em   TEXT NOT NULL,
    usada_em    TEXT NOT NULL
);
CREATE TABLE defeito (
    dia     TEXT NOT NULL,
    versao  TEXT NOT NULL,
    lugar   TEXT NOT NULL,              -- arquivo, linha e função do Prumo
    tipo    TEXT NOT NULL,              -- o tipo do erro, sem a mensagem
    pedido  TEXT NOT NULL,              -- a rota ou a função, sem ids
    codigo  TEXT NOT NULL,              -- o último, o mesmo do registro do servidor
    vezes   INTEGER NOT NULL,
    PRIMARY KEY (dia, versao, lugar, tipo, pedido)
)
"""
# o teste com até 50 contas: o código do dia, as consultas ao DJEN por máquina, o teste cego por
# link e as diretrizes (R-474 a R-482)
DO_TESTE = """
DROP TABLE chave_das_medidas;
CREATE TABLE segredo (
    para        TEXT PRIMARY KEY,           -- medidas: de onde sai o código de cada dia
    valor       TEXT NOT NULL
);
CREATE TABLE consulta (
    dia         TEXT NOT NULL,
    quem        TEXT NOT NULL,              -- máquina 1, máquina 2… ou este servidor
    resultado   TEXT NOT NULL,
    vezes       INTEGER NOT NULL,
    ms          INTEGER NOT NULL,
    PRIMARY KEY (dia, quem, resultado)
);
CREATE TABLE teste (
    n           INTEGER PRIMARY KEY AUTOINCREMENT,
    hash        TEXT NOT NULL UNIQUE,       -- da chave que vai no link
    ia          TEXT NOT NULL,              -- quem vai fazer
    curto       INTEGER NOT NULL,
    semente     TEXT NOT NULL,              -- a mesma semente dá os mesmos nomes e situações
    codigo      TEXT NOT NULL,              -- do escritório com equipe
    pedido      TEXT NOT NULL,              -- o texto que ela lê, com as chaves dos inventados
    versao      TEXT NOT NULL,
    criado_em   TEXT NOT NULL,
    vale_ate    TEXT NOT NULL,
    abriu_em    TEXT,
    relatorio   TEXT,
    entregou_em TEXT,
    lido_em     TEXT,                       -- quem avalia já buscou os dados
    limpo_em    TEXT
);
ALTER TABLE conta ADD COLUMN teste INTEGER REFERENCES teste(n);
CREATE TABLE diretriz (
    n           INTEGER PRIMARY KEY AUTOINCREMENT,
    assunto     TEXT NOT NULL,              -- o da wiki, ou geral
    tribunal    TEXT NOT NULL,              -- a sigla, ou vazio
    texto       TEXT NOT NULL,
    fonte       TEXT NOT NULL,
    desde       TEXT NOT NULL,
    vale_ate    TEXT,
    criada_em   TEXT NOT NULL
)
"""
# o que quem hospeda mudou nas listas de todos (R-518). O padrão mora no código
DAS_LISTAS = """
CREATE TABLE padrao (
    lista       TEXT NOT NULL,
    item        TEXT NOT NULL,
    entrou      INTEGER NOT NULL,           -- 0: saiu do padrão
    criado_em   TEXT NOT NULL,
    PRIMARY KEY (lista, item)
)
"""
ESQUEMAS = (ESQUEMA, CONTAS, REDE, SEM_RECADO, MEDIDAS, DO_TESTE, DAS_LISTAS)


def migrar(caminho: Path) -> None:
    con = db.conectar(caminho)
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] == len(ESQUEMAS):
            return
        con.execute("BEGIN IMMEDIATE")
        versao = con.execute("PRAGMA user_version").fetchone()[0]
        for n, esquema in enumerate(ESQUEMAS, 1):
            if versao < n:
                for comando in esquema.split(";"):
                    con.execute(comando)
                con.execute(f"PRAGMA user_version = {n}")
        con.execute("COMMIT")
    finally:
        con.close()


# ---------------------------------------------------------------- a chave de quem cuida


def _hash(chave: str) -> str:
    return hashlib.sha256(chave.encode()).hexdigest()


def nova_chave(caminho: Path, cortar: bool = False) -> str:
    """O endereço secreto de quem cuida. `cortar`: os anteriores deixam de valer."""
    migrar(caminho)
    chave, momento = secrets.token_urlsafe(24), agora()
    with db.transacao(caminho, sem_teto=True) as con:
        if cortar:
            con.execute("DELETE FROM chave")
        con.execute("INSERT INTO chave VALUES (?, ?, ?)", (_hash(chave), momento, momento))
    return chave


def tem_chave(caminho: Path) -> bool:
    with db.leitura(caminho) as con:
        return bool(con.execute("SELECT 1 FROM chave").fetchone())


def exigir_chave(caminho: Path, chave: str) -> None:
    """Vale enquanto se usa: 90 dias parada, vence."""
    limite = (datetime.fromisoformat(agora()) - SEM_USO).isoformat(timespec="seconds")
    with db.transacao(caminho, sem_teto=True) as con:
        cur = con.execute(
            "UPDATE chave SET usada_em = ? WHERE hash = ? AND usada_em > ?",
            (agora(), _hash(chave), limite),
        )
    if not cur.rowcount:
        raise NaoEncontrado(
            "Este endereço não vale mais.", "No servidor, o comando “prumo mestre” mostra outro."
        )


# ---------------------------------------------------------------- o código do dia (R-476)

ATE_AS = 6  # o código de ontem ainda abre até esta hora: quem lê de madrugada não fica de fora


def _do_dia(segredo: str, dia: date) -> str:
    return hmac.new(segredo.encode(), f"medidas {dia}".encode(), "sha256").hexdigest()[:32]


def codigo_do_dia(caminho: Path, trocar: bool = False) -> str:
    """Muda sozinho todo dia, e só lê. `trocar`: o de hoje deixa de valer agora."""
    migrar(caminho)
    with db.transacao(caminho, sem_teto=True) as con:
        if trocar:
            con.execute("DELETE FROM segredo WHERE para = 'medidas'")
        con.execute(
            "INSERT OR IGNORE INTO segredo VALUES ('medidas', ?)", (secrets.token_urlsafe(32),)
        )
        segredo = con.execute("SELECT valor FROM segredo WHERE para = 'medidas'").fetchone()[0]
    return _do_dia(segredo, hoje())


def exigir_codigo_do_dia(caminho: Path, codigo: str) -> None:
    with db.leitura(caminho) as con:
        x = con.execute("SELECT valor FROM segredo WHERE para = 'medidas'").fetchone()
    dias = [hoje()]
    if int(local(agora())[11:13]) < ATE_AS:
        dias.append(hoje() - timedelta(days=1))
    certo = x and any(
        hmac.compare_digest(codigo.encode(), _do_dia(x["valor"], d).encode()) for d in dias
    )
    if not certo:
        raise NaoEncontrado(
            "Este código não vale, ou era de outro dia.",
            "O de hoje está na página dos pedidos, ou em: prumo medidas",
        )


# ---------------------------------------------------------------- receber


def receber(caminho: Path, banco: Path, escritorio: str, dados: dict[str, str]) -> None:
    """Do escritório para cá. Mandar de novo não duplica."""
    migrar(caminho)
    with db.transacao(caminho, sem_teto=True) as con:
        con.execute(
            "INSERT OR IGNORE INTO pedido (id, banco, escritorio, chegou_em, chamado, pessoa, "
            "papel, tipo, titulo, texto, versao) VALUES (:id, :banco, :escritorio, :agora, "
            ":chamado, :pessoa, :papel, :tipo, :titulo, :texto, :versao)",
            {
                **dados,
                "id": novo_id("pdo"),
                "banco": str(Path(banco).resolve()),
                "escritorio": escritorio,
                "agora": agora(),
            },
        )


def esquecer(caminho: Path, codigo: str, banco: Path) -> None:
    """O escritório foi apagado: sai o cadastro, e o pedido que ele fez fica sem nome (R-343)."""
    if not caminho.exists():
        return
    migrar(caminho)
    with db.transacao(caminho, sem_teto=True) as con:
        con.execute("DELETE FROM conta WHERE codigo = ?", (codigo,))
        con.execute("DELETE FROM perfil WHERE banco = ?", (str(banco),))
        con.execute(
            "UPDATE pedido SET pessoa = '', escritorio = 'Escritório encerrado', entregue = 1 "
            "WHERE banco = ?",
            (str(banco),),
        )


# ---------------------------------------------------------------- acompanhar


def ver(caminho: Path, andamento: str = "") -> dict[str, Any]:
    """Os pedidos, com os iguais debaixo do primeiro: o que mais gente pediu vem antes.

    `andamento` vazio: os que faltam resolver."""
    if andamento and andamento not in (*ANDAMENTOS, "todos"):
        raise Invalido(f"Use {', '.join(ANDAMENTOS)} ou todos.")
    _reenviar(caminho)
    with db.leitura(caminho) as con:
        linhas = [dict(x) for x in con.execute("SELECT * FROM pedido ORDER BY chegou_em, rowid")]
    grupos: dict[str, dict[str, Any]] = {}
    for x in linhas:
        if not x["junto_de"]:
            grupos[x["id"]] = {**x, "iguais": []}
    for x in linhas:
        if x["junto_de"]:
            grupos[x["junto_de"]]["iguais"].append(x)
    quais = (
        ABERTOS if not andamento else tuple(ANDAMENTOS) if andamento == "todos" else (andamento,)
    )
    itens = [g for g in grupos.values() if g["andamento"] in quais]
    for g in itens:
        g["escritorios"] = len({x["banco"] for x in (g, *g["iguais"])})
        g["presos"] = sum(not x["entregue"] for x in (g, *g["iguais"]))
    itens.sort(key=lambda g: (g["andamento"] != "novo", -g["escritorios"], g["chegou_em"]))
    contas = {a: sum(g["andamento"] == a for g in grupos.values()) for a in ANDAMENTOS}
    return {"itens": itens, "contas": contas, "andamento": andamento}


def _um(con: sqlite3.Connection, ident: str) -> sqlite3.Row:
    x = con.execute("SELECT * FROM pedido WHERE id = ?", (ident,)).fetchone()
    if not x:
        raise NaoEncontrado(f"Não achei o pedido {ident}.", "Veja a lista de novo.")
    if x["junto_de"]:
        return _um(con, x["junto_de"])
    return x


def responder(
    caminho: Path, ident: str, andamento: str, resposta: str = "", na_versao: str = ""
) -> dict[str, Any]:
    """Diz a todos que pediram o mesmo no que deu."""
    resposta, na_versao = resposta.strip(), na_versao.strip()
    if andamento not in ANDAMENTOS or andamento == "novo":
        raise Invalido("Use vou_fazer, nao_vou ou pronto.")
    if andamento == "nao_vou" and not resposta:
        raise Invalido("Falta o motivo.", "Quem pediu lê: diga por quê, em uma frase.")
    if len(resposta) > 2000 or len(na_versao) > 30:
        raise Invalido("A resposta vai até 2.000 letras, e a versão, até 30.")
    with db.transacao(caminho, sem_teto=True) as con:
        x = _um(con, ident)
        cur = con.execute(
            "UPDATE pedido SET andamento = ?, resposta = ?, na_versao = ?, mudou_em = ?, "
            "entregue = 0 WHERE id = ? OR junto_de = ?",
            (andamento, resposta or None, na_versao or None, agora(), x["id"], x["id"]),
        )
        n = cur.rowcount
    presos = _reenviar(caminho)
    falta = f" {presos} resposta(s) ainda não chegaram; tento de novo sozinho." if presos else ""
    return {
        "id": x["id"],
        "mensagem": f"{ANDAMENTOS[andamento]}. Aviso {n} pessoa(s) que pediram.{falta}",
    }


def juntar(caminho: Path, fica: str, saem: list[str]) -> dict[str, Any]:
    """São o mesmo pedido: contam juntos e recebem a mesma resposta."""
    with db.transacao(caminho, sem_teto=True) as con:
        principal = _um(con, fica)
        outros = {_um(con, i)["id"] for i in saem} - {principal["id"]}
        if not outros:
            raise Invalido("Falta dizer quais são o mesmo pedido.")
        for i in outros:
            con.execute(
                "UPDATE pedido SET junto_de = ?, andamento = ?, resposta = ?, na_versao = ?, "
                "mudou_em = ?, entregue = ? WHERE id = ? OR junto_de = ?",
                (
                    principal["id"],
                    *(principal[c] for c in ("andamento", "resposta", "na_versao")),
                    agora(),
                    int(principal["andamento"] == "novo"),
                    *(i, i),
                ),
            )
    _reenviar(caminho)
    return {"id": principal["id"], "mensagem": f"Juntei {len(outros)} a “{principal['titulo']}”."}


def separar(caminho: Path, ident: str) -> dict[str, Any]:
    """Juntou errado: volta a ser um pedido à parte."""
    with db.transacao(caminho, sem_teto=True) as con:
        cur = con.execute(
            "UPDATE pedido SET junto_de = NULL WHERE id = ? AND junto_de IS NOT NULL", (ident,)
        )
    if not cur.rowcount:
        raise Invalido("Este pedido não está junto de outro.")
    return {"id": ident, "mensagem": "Separado."}


# ---------------------------------------------------------------- a resposta volta


def _reenviar(caminho: Path) -> int:
    """Grava a resposta no banco de cada escritório. Devolve quantas não chegaram."""
    with db.leitura(caminho) as con:
        faltam = con.execute("SELECT * FROM pedido WHERE entregue = 0").fetchall()
    foram = [x["id"] for x in faltam if _entregar(x)]
    if foram:
        with db.transacao(caminho, sem_teto=True) as con:
            con.execute(
                "UPDATE pedido SET entregue = 1 WHERE id IN (SELECT value FROM json_each(?))",
                (json.dumps(foram),),
            )
    return len(faltam) - len(foram)


def _entregar(x: sqlite3.Row) -> bool:
    banco = Path(x["banco"])
    if not banco.exists():  # conectar criaria um banco vazio no lugar
        return False
    try:
        with db.transacao(banco, sem_teto=True) as con:
            cur = con.execute(
                "UPDATE chamado SET andamento = ?, resposta = ?, na_versao = ?, "
                "respondido_em = ?, visto_em = NULL WHERE id = ?",
                (x["andamento"], x["resposta"], x["na_versao"], agora(), x["chamado"]),
            )
            return bool(cur.rowcount)
    except sqlite3.Error:
        return False
