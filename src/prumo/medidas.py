"""Anotar onde o Prumo erra, demora ou deixa gente parada (R-471, R-472). `producao.py` lê.

Só entram números e nomes que o próprio Prumo escreveu: ferramenta, monte, motivo da dúvida, lugar
do defeito no programa. O que a pessoa ou o tribunal escreveu não entra, nem aparado.
"""

import re
import sqlite3
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

from prumo import __version__, db
from prumo.relogio import agora, hoje

# o motivo da dúvida, sem o que variou: fluxo, regra e IA têm nome dado pelo escritório
DUVIDAS = (
    ("voltou para cá", "voltou: a data não servia"),  # antes de todos: traz o motivo que alguém deu
    ("não está na carteira", "fora da carteira"),
    ("parece repetida", "parece repetida"),
    ("pergunta em aberto", "pergunta em aberto"),
    ("cancelou esta publicação", "cancelada pelo tribunal"),
    ("a data se confirma no diário", "só pelo aviso do tribunal"),
    ("recado que não é do juiz", "recado estranho no texto"),
    ("veja se cabe recurso", "sentença ou acórdão"),
    ("audiência ou perícia", "audiência ou perícia"),
    ("prazo legal", "prazo legal, sem número"),
    ("fora da parte que decide", "prazo fora do dispositivo"),
    ("prazo é em horas", "prazo em horas"),
    ("datas possíveis", "mais de uma data"),
    ("a data já passou", "a data já passou"),
    ("de que lado está o cliente", "falta o lado do cliente"),
    ("a outra parte", "prazo da outra parte"),
    ("é de recurso", "recurso: de quem?"),
    ("outra pessoa do processo", "de terceiro"),
    ("sem o nome de um advogado", "achada sem advogado da casa"),
    ("pede um prazo, e o texto", "fluxo sem prazo no texto"),
    ("veja se pede algo", "não sei se pede algo"),
    ("o texto cita", "só cita"),
    ("abra e veja se corre", "intima de algo nos autos"),
    ("não concordam", "regra e IA não concordam"),
    ("a IA achou", "regra e IA não concordam"),
)


DUVIDA = "duvida"


def duvida(porque: str) -> str:
    return next((nome for trecho, nome in DUVIDAS if trecho in porque), "outro motivo")


# ---------------------------------------------------------------- anotar


def contar(con: sqlite3.Connection, nome: str, quanto: int = 0) -> None:
    """`nome` é sempre escrito pelo Prumo. Dentro da transação de quem chama."""
    con.execute(
        "INSERT INTO medida (dia, nome, vezes, soma, pior) VALUES (?, ?, 1, ?, ?) "
        "ON CONFLICT (dia, nome) DO UPDATE SET vezes = vezes + 1, soma = soma + excluded.soma, "
        "pior = max(pior, excluded.pior)",
        (hoje().isoformat(), nome, quanto, quanto),
    )


def espera(con: sqlite3.Connection, nome: str, desde: str) -> None:
    """Quantos minutos se passaram até alguém fazer isto."""
    passou = datetime.fromisoformat(agora()) - datetime.fromisoformat(desde)
    contar(con, nome, max(1, round(passou.total_seconds() / 60)))


def da_triagem(con: sqlite3.Connection, lida: dict[str, Any], destino: str, via: str) -> None:
    contar(con, f"monte: {lida['monte']}")
    if lida["monte"] == DUVIDA:
        contar(con, f"dúvida: {duvida(lida['porque'])}")
    contar(con, f"destino: {destino}, {'pela IA' if via == 'ia' else 'na tela'}")


# ---------------------------------------------------------------- aprender com o desfeito (R-481)

CLARA = "a IA cadastrou pela publicação"  # o prazo que entrou sem dúvida nenhuma
SEM_DUVIDA, JA_VALIDADO = "sem dúvida", "já validado"
CADASTRADO, DESFEITO, TROCADA = "cadastrado", "desfeito", "data trocada"
AVISAR_COM, AVISAR_SE = 3, 0.3  # vezes, e que parte do total


def motivo(a_validar: str | None) -> str:
    if not a_validar:
        return JA_VALIDADO
    return SEM_DUVIDA if a_validar == CLARA else duvida(a_validar)


def acertos(con: sqlite3.Connection, desde: str = "") -> dict[str, dict[str, int]]:
    """Por motivo: quantos prazos a IA cadastrou, e quantos alguém desfez ou trocou a data."""
    r: dict[str, dict[str, int]] = {}
    for x in con.execute(
        "SELECT nome, sum(vezes) AS vezes FROM medida WHERE dia >= ? GROUP BY nome", (desde,)
    ):
        que, _, porque = x["nome"].partition(": ")
        if que in (CADASTRADO, DESFEITO, TROCADA):
            dele = r.setdefault(porque, {CADASTRADO: 0, "mudou": 0})
            dele[CADASTRADO if que == CADASTRADO else "mudou"] += x["vezes"]
    return r


def erra(dele: dict[str, int] | None) -> bool:
    return bool(
        dele
        and dele["mudou"] >= AVISAR_COM
        and dele["mudou"] >= AVISAR_SE * max(1, dele[CADASTRADO])
    )


# ---------------------------------------------------------------- os defeitos (R-472)

_onde_guardar: list[Path] = []  # o banco de quem hospeda; vazio: só o registro do servidor


def guardar_defeitos_em(caminho: Path) -> None:
    _onde_guardar[:] = [caminho]


def _lugar(erro: BaseException) -> str:
    """Arquivo, linha e função do Prumo onde o defeito nasceu."""
    dele = [q for q in traceback.extract_tb(erro.__traceback__) if "/prumo/" in q.filename]
    if not dele:
        return "fora do Prumo"
    q = dele[-1]
    return f"{Path(q.filename).name}:{q.lineno} {q.name}"


def defeito(erro: BaseException, onde: str, codigo: str) -> None:
    """Só o tipo do erro e o lugar no programa: a mensagem pode trazer dado de alguém."""
    if not _onde_guardar:
        return
    pedido = re.sub(r"/[^/\s]*\d[^/\s]*", "/…", onde)[:80]
    dados = (hoje().isoformat(), __version__, _lugar(erro), type(erro).__name__, pedido, codigo)
    try:
        with db.transacao(_onde_guardar[0], espera=db.ANOTACAO, sem_teto=True) as con:
            con.execute(
                "INSERT INTO defeito (dia, versao, lugar, tipo, pedido, codigo, vezes) "
                "VALUES (?, ?, ?, ?, ?, ?, 1) ON CONFLICT (dia, versao, lugar, tipo, pedido) "
                "DO UPDATE SET vezes = vezes + 1, codigo = excluded.codigo",
                dados,
            )
    except Exception:  # a medida não pode virar outro defeito; o registro do servidor já o tem
        return
