"""O que cabe em cada escritório, para o uso de um não derrubar o servidor de todos (R-244 a R-251).

Duas camadas. As travas de tamanho e de ritmo valem para todos, inclusive para quem hospeda o
próprio Prumo: protegem de uma IA em laço. A cota de espaço, de pessoas e de chamadas por dia é do
plano, guardado no banco do escritório, onde nenhuma ferramenta, tela ou IA dele alcança.
"""

import sqlite3
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from prumo import db
from prumo.acesso import VIAS_DA_IA, Ator
from prumo.erros import Devagar, Invalido, SemEspaco
from prumo.relogio import agora, hoje

MB = db.MB


class Plano(NamedTuple):
    nome: str
    banco_mb: int  # 0, em qualquer coluna: sem limite
    pessoas: int
    por_minuto: int  # chamadas da IA de cada pessoa
    por_dia: int  # chamadas das IAs do escritório inteiro


PLANOS = {
    "proprio": Plano("proprio", 0, 0, 300, 0),
    "teste": Plano("teste", 200, 10, 60, 3_000),
    "assinatura": Plano("assinatura", 2_000, 20, 120, 20_000),
}


ROTULOS = {"teste": "Teste", "assinatura": "Assinatura", "proprio": "Sem limites"}


def plano_em(con: sqlite3.Connection) -> Plano:
    x = con.execute(f"SELECT {', '.join(Plano._fields)} FROM plano").fetchone()
    return Plano(*x) if x else PLANOS["proprio"]


def plano(banco: Path) -> Plano:
    with db.leitura(banco) as con:
        return plano_em(con)


def definir(banco: Path, nome: str, **ajustes: int | None) -> Plano:
    """Guarda os números, e não só o nome: se o padrão mudar, o combinado com o escritório fica."""
    if nome not in PLANOS:
        raise Invalido(f"Não há plano '{nome}'.", f"Planos: {', '.join(PLANOS)}.")
    novo = PLANOS[nome]._replace(**{k: v for k, v in ajustes.items() if v is not None})
    if min(novo[1:]) < 0:
        raise Invalido("Limite não pode ser negativo.", "Para tirar o limite, use 0.")
    with db.transacao(banco, sem_teto=True) as con:
        con.execute(
            "INSERT OR REPLACE INTO plano (unico, nome, banco_mb, pessoas, por_minuto, por_dia, "
            "desde) VALUES (1, ?, ?, ?, ?, ?, ?)",
            (*novo, agora()),
        )
    return novo


# ---------------------------------------------------------------- espaço (R-245)

AVISAR = 0.8  # da cota: hora de falar com quem cuida do servidor
# agenda, tarefa e pedido ainda entram com a cota estourada, até o fim da reserva (db.RESERVA)
ESSENCIAIS = ("publicacao", "prazo", "compromisso", "tarefa", "pedido", "ausencia")
CURTO = 5_000  # letras: um texto deste tamanho ainda entra na reserva, se for do essencial


# estes não param nunca: passam da reserva, e só a falta de disco no servidor os segura (R-458)
NUNCA_RECUSA = ("publicacao", "prazo")


def sem_recusa(con: sqlite3.Connection) -> None:
    """Tira o teto desta gravação, e só dela."""
    con.execute("PRAGMA max_page_count = 4294967294")


def usado(con: sqlite3.Connection) -> int:
    livres = con.execute("PRAGMA freelist_count").fetchone()[0]
    paginas = con.execute("PRAGMA page_count").fetchone()[0]
    return (paginas - livres) * con.execute("PRAGMA page_size").fetchone()[0]


def _parte(con: sqlite3.Connection) -> tuple[float, int, int]:
    """(quanto da cota foi usado, MB usados, MB da cota)."""
    cota, tem = plano_em(con).banco_mb, usado(con)
    return (tem / (cota * MB) if cota else 0.0), round(tem / MB), cota


def exigir_espaco(con: sqlite3.Connection, tipo: str = "", letras: int = 0) -> None:
    if tipo in NUNCA_RECUSA or (tipo in ESSENCIAIS and letras <= CURTO):
        return
    parte, tem, cota = _parte(con)
    if parte >= 1:
        raise SemEspaco(
            f"O espaço deste escritório acabou ({tem} de {cota} MB). Prazo, agenda, tarefa e "
            "pedido ainda entram; texto novo e importação, não.",
            "Avise a pessoa: quem cuida do servidor pode aumentar o plano.",
            regra="R-245",
        )


def hospedado(con: sqlite3.Connection) -> bool:
    """O servidor é de outra pessoa: o escritório tem um plano, e quem hospeda vê as falhas."""
    return bool(con.execute("SELECT 1 FROM plano").fetchone())


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    parte, tem, cota = _parte(con)
    quem = "com quem cuida do servidor"
    if hospedado(con):  # o que a pessoa consegue fazer: pedir (R-365)
        quem = "com quem hospeda, pela sua IA: “pede mais espaço para o Prumo”"
    # uma gravação pede vários pedaços de uma vez: ela já falha pouco antes do fim
    if cota and usado(con) + MB >= cota * MB * db.RESERVA:
        return [
            f"PAROU: o espaço do Prumo acabou ({tem} de {cota} MB). Só publicação e prazo ainda "
            f"entram; agenda, tarefa e o resto, não. Fale agora {quem}."
        ]
    if parte >= 1:
        return [
            f"O espaço do Prumo acabou ({tem} de {cota} MB). Publicações, prazos e agenda ainda "
            f"entram, por pouco tempo. Fale hoje {quem}."
        ]
    if parte >= AVISAR and ator.papel in ("socio", "controladoria"):
        return [f"O Prumo já usa {parte:.0%} do espaço do plano ({tem} de {cota} MB). Fale {quem}."]
    return []


def no_limite(con: sqlite3.Connection) -> bool:
    return _parte(con)[0] >= AVISAR


# ---------------------------------------------------------------- tamanho de cada nota (R-246)

TITULO = 500
CAMPOS = 60_000
CORPO = 100_000  # umas 40 páginas: acima disso é arquivo, e arquivo mora no Drive (R-198)
DO_SERVICO = 500_000  # teor de publicação e peça entregue, que os serviços já limitam


def exigir_tamanho(titulo: str, campos: str, corpo: str, servico: bool = False) -> None:
    folga = DO_SERVICO // CORPO if servico else 1
    for o_que, texto, teto, saida in (
        ("título", titulo, TITULO, "Resuma e ponha o detalhe em `corpo_md`."),
        ("conjunto de campos", campos, CAMPOS, "Ponha o texto longo em `corpo_md`."),
        ("texto", corpo, CORPO, "Guarde o arquivo no Drive e anote o resumo com o `link`."),
    ):
        if len(texto) > teto * folga:
            raise Invalido(
                f"O {o_que} tem {len(texto)} letras; cabem {teto * folga}. Nada foi gravado.",
                saida,
                regra="R-246",
            )


# ---------------------------------------------------------------- pessoas (R-247)


def exigir_vaga(con: sqlite3.Connection, novas: int = 1) -> None:
    cabem = plano_em(con).pessoas
    n = con.execute(
        "SELECT count(*) AS n FROM pessoa WHERE ativo = 1 AND papel != 'agente'"
    ).fetchone()["n"]
    if cabem and n + novas > cabem:
        raise Invalido(
            f"O plano deste escritório é para {cabem} pessoas, e já há {n}.",
            "Tire quem saiu, na tela Equipe, ou fale com quem cuida do servidor.",
            regra="R-247",
        )


# ---------------------------------------------------------------- ritmo (R-248)


class Freio:
    """Conta na memória: um processo por servidor, e reiniciar só devolve o que se gastou."""

    MUITOS = 10_000

    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self.relogio, self._trava = relogio, threading.Lock()
        self._baldes: dict[str, tuple[float, float]] = {}
        self._parados: set[str] = set()
        self._dia, self._no_dia = hoje(), 0

    def cabe(self, quem: str, por_minuto: int) -> bool:
        with self._trava:
            return self._cabe(quem, por_minuto)

    def _cabe(self, quem: str, por_minuto: int) -> bool:
        if not por_minuto:
            return True
        momento = self.relogio()
        if len(self._baldes) >= self.MUITOS:  # quem não aparece há um minuto está de balde cheio
            self._baldes = {k: v for k, v in self._baldes.items() if momento - v[1] < 60}
        tinha, quando = self._baldes.get(quem, (float(por_minuto), momento))
        tem = min(por_minuto, tinha + (momento - quando) * por_minuto / 60)
        self._baldes[quem] = (tem - 1 if tem >= 1 else tem, momento)
        return tem >= 1

    def exigir(self, quem: str, p: Plano) -> None:
        """Uma chamada da IA. O prazo não fica preso: as telas não passam por aqui."""
        with self._trava:
            if self._dia != hoje():
                self._dia, self._no_dia = hoje(), 0
            if p.por_dia and self._no_dia >= p.por_dia:
                motivo = Devagar(
                    f"As IAs do escritório já fizeram as {p.por_dia} chamadas de hoje.",
                    "Pare e avise a pessoa. As telas continuam funcionando, e amanhã volta. "
                    "Quem cuida do servidor pode aumentar o plano.",
                    regra="R-248",
                )
            elif not self._cabe(quem, p.por_minuto):
                motivo = Devagar(
                    f"São chamadas demais: até {p.por_minuto} por minuto.",
                    "Espere um minuto. Para muitos itens de uma vez, use `importar` ou `arrumar`.",
                    regra="R-248",
                )
            else:
                self._no_dia += 1
                self._parados.discard(quem)
                return
            motivo.primeira = quem not in self._parados  # a mesma recusa em laço conta uma vez
            self._parados.add(quem)
        raise motivo


# ---------------------------------------------------------------- mudança em massa (R-249)

SEGUIDAS, JANELA = 40, timedelta(minutes=10)


def exigir_calma(con: sqlite3.Connection, ator: Ator) -> None:
    """Uma IA que entendeu errado muda o escritório inteiro em minutos. Aqui ela para e pergunta."""
    if ator.via not in VIAS_DA_IA:
        return
    desde = (datetime.fromisoformat(agora()) - JANELA).isoformat(timespec="seconds")
    n = con.execute(
        "SELECT count(*) AS n FROM (SELECT * FROM evento ORDER BY id DESC LIMIT 2000) "
        "WHERE pessoa_id = ? AND via = ? AND quando > ? "
        "AND (acao = 'atualizou' OR acao LIKE 'marcou como %')",
        (ator.pessoa_id, ator.via, desde),
    ).fetchone()["n"]
    if n >= SEGUIDAS:
        raise Devagar(
            f"Já foram {n} mudanças em 10 minutos. Parei para a pessoa conferir.",
            "Mostre a ela o que mudou, com `painel` e `relatorio` "
            '{"tipo": "historico"}. Mudança em muitas notas é '
            "pelo `arrumar`: mostra antes e se desfaz de uma vez. Engano numa nota: `decidir`, "
            "com o id dela e `desfazer`.",
            regra="R-249",
        )


# ---------------------------------------------------------------- faxina (R-251)

GUARDAR = timedelta(days=90)
ESPERA = timedelta(days=30)  # dado de cliente que ninguém gravou não mora aqui (R-371)
AVISO = timedelta(days=7)


def faxina(banco: Path) -> int:
    """Tira chaves vencidas há mais de 90 dias, contagem de mais de um ano e linha de arquivo que
    ninguém gravou em 30 dias. Nota e histórico, nunca."""
    velho, parada = (
        (datetime.fromisoformat(agora()) - x).isoformat(timespec="seconds")
        for x in (GUARDAR, ESPERA)
    )
    with db.transacao(banco, sem_teto=True) as con:
        antes = con.total_changes
        con.execute("DELETE FROM codigo_acesso WHERE expira_em < ?", (velho,))
        con.execute("DELETE FROM autorizacao WHERE expira_em < ?", (velho,))
        con.execute("DELETE FROM renovacao WHERE expira_em < ?", (velho,))
        con.execute("DELETE FROM token WHERE expira_em < :v OR revogado_em < :v", {"v": velho})
        con.execute(
            "DELETE FROM link WHERE (expira_em < :v OR revogado_em < :v) "
            "AND hash NOT IN (SELECT convite FROM codigo_acesso) "
            # a do sistema fica: é ela que diz qual era, se a pessoa pedir de novo (R-372)
            "AND json_extract(parametros, '$.sistema') IS NULL",
            {"v": velho},
        )
        con.execute(
            "DELETE FROM importacao_linha WHERE importacao_id IN "
            "(SELECT id FROM importacao WHERE coalesce(gravada_em, criada_em) < ?)",
            (parada,),
        )
        con.execute(
            "UPDATE importacao SET situacao = 'descartada', conferencia = NULL "
            "WHERE situacao = 'espera' AND criada_em < ?",
            (parada,),
        )
        con.execute(
            "DELETE FROM uso_mcp WHERE dia < ?", ((hoje() - timedelta(days=400)).isoformat(),)
        )
        con.execute(
            "DELETE FROM medida WHERE dia < ?", ((hoje() - timedelta(days=400)).isoformat(),)
        )
        return con.total_changes - antes


# ---------------------------------------------------------------- para quem cuida do servidor


def situacao(banco: Path) -> dict[str, Any]:
    with db.leitura(banco) as con:
        dias = (hoje() - timedelta(days=29)).isoformat()
        return {
            "plano": plano_em(con),
            "usado": usado(con),
            "pessoas": con.execute(
                "SELECT count(*) FROM pessoa WHERE ativo = 1 AND papel != 'agente'"
            ).fetchone()[0],
            "chamadas": con.execute(
                "SELECT coalesce(sum(vezes), 0) FROM uso_mcp WHERE dia >= ?", (dias,)
            ).fetchone()[0],
            "ultimo": con.execute("SELECT max(ultimo_uso) FROM token").fetchone()[0],
        }


def de(tem: float, teto: int) -> str:
    return f"{tem:.0f}/{teto}" if teto else f"{tem:.0f}"


def como_texto(nome: str, banco: Path) -> str:
    s = situacao(banco)
    p = s["plano"]
    return (
        f"{nome}: plano {p.nome}, {de(s['usado'] / MB, p.banco_mb)} MB, "
        f"{de(s['pessoas'], p.pessoas)} pessoas, {s['chamadas']} chamadas em 30 dias, "
        f"último uso {(s['ultimo'] or '—')[:10]}."
    )
