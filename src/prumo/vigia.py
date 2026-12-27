"""Falha que ninguém vê é a pior: o vigia leva o aviso para fora do Prumo (R-164).

Os alertas já aparecem na caixa, no painel e na IA. Mas só para quem abre. Com `PRUMO_AVISO_URL`,
uma frase vai uma vez por dia ao celular ou ao grupo da equipe, até alguém resolver. Serve o ntfy
(livre, aplicativo no celular), Slack, Discord, Google Chat ou automação que receba um POST. A frase
não leva cliente, processo nem link pessoal: passa por serviço de terceiros.
"""

import sqlite3
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from prumo import avisos, conexao, contagem, copia, db, diario, fechamento, limites, pessoas, vivo
from prumo.acesso import Ator
from prumo.erros import BancoComDefeito, BancoOcupado, Invalido
from prumo.relogio import agora, hoje, local

DAS = 9  # antes disso, o computador do escritório ainda pode estar por ligar
ATE = 20
DE_NOVO = timedelta(hours=1)
CANAL = "_canal"
TARDE = 13  # hora em que prazo do dia sem comprovante vira aviso: ainda dá tempo de agir
FRASES = {
    "prazo": "Há prazo que vence hoje, ou já venceu, sem comprovante de protocolo. Abra o Prumo.",
    "diario": "As publicações não foram lidas. Abra o Prumo e toque em “Buscar publicações”.",
    "copia": "A cópia de segurança não foi feita. Avise quem cuida do servidor.",
    "copia_fora": "As cópias de segurança estão só no servidor. Avise quem cuida dele.",
    "protocolo": "Há um protocolo eletrônico sem confirmação. Abra o Prumo e confira no tribunal.",
    "espaco": "O espaço do plano está no fim. Avise quem cuida do servidor (prumo plano).",
    "disco": "O disco do servidor está no fim. Abra espaço antes que o Prumo pare de gravar.",
}
SEM_BANCO = "O banco não abre, e o Prumo está fora do ar. Avise quem cuida do servidor."
RESOLVIDO = {
    "prazo": "Nenhum prazo de hoje está sem comprovante.",
    "diario": "As publicações voltaram a ser lidas.",
    "copia": "A cópia de segurança voltou a ser feita.",
    "copia_fora": "As cópias de segurança voltaram a sair do servidor.",
    "protocolo": "Nenhum protocolo eletrônico sem confirmação.",
    "espaco": "Voltou a haver espaço no plano.",
    "disco": "Voltou a haver espaço no disco do servidor.",
}


LEMBRETES = {  # chave: a frase. Saem só se houver o que responder (R-183)
    "_abrir": "Bom dia! Pergunte à sua IA o que tem para hoje, ou abra o Prumo.",
    "_fechar": "Hora de fechar o dia: há itens de hoje sem resposta. Leva um minuto, com a sua IA "
    "ou no Prumo.",
}


def ler_lembretes(texto: str) -> dict[str, tuple[int, int]]:
    """'08:00,18:00' → a hora de abrir e a de fechar o dia."""
    if texto.strip().lower() in ("", "nenhum"):
        return {}
    try:
        horas = [datetime.strptime(h.strip(), "%H:%M") for h in texto.split(",")]
        abrir, fechar = horas
    except ValueError:
        raise Invalido("PRUMO_LEMBRETES deve ter duas horas: 08:00,18:00, ou nenhum.") from None
    return {"_abrir": (abrir.hour, abrir.minute), "_fechar": (fechar.hour, fechar.minute)}


def _da_equipe(con: sqlite3.Connection) -> list[Ator]:
    todos = (avisos.como_ator(con, p["id"]) for p in pessoas.listar(con))
    return [a for a in todos if a and a.papel != "agente"]


def _prazo_descoberto(con: sqlite3.Connection, momento: datetime) -> bool:
    """Só diz se há: nem quantos nem de quem."""
    dia = hoje().isoformat()
    ate = dia if momento.hour >= TARDE else (hoje() - timedelta(days=1)).isoformat()
    onde = f"n.tipo = 'prazo' AND {conexao.PRAZO_ABERTO} AND {conexao.campo('data_fatal')} <= :ate"
    return any(conexao.notas(con, a, onde, {"ate": ate}, limite=1) for a in _da_equipe(con))


def problemas(con: sqlite3.Connection, momento: datetime) -> list[str]:
    parado = (datetime.fromisoformat(agora()) - DE_NOVO).isoformat(timespec="seconds")
    protocolo = con.execute(
        "SELECT 1 FROM protocolo WHERE situacao = 'conferir' "
        "OR (situacao IN ('aguardando', 'em_andamento') AND mudou_em < ?)",
        (parado,),
    ).fetchone()
    ha = {
        "prazo": _prazo_descoberto(con, momento),
        "diario": diario.alertas(con),
        "copia": copia.alertas(con),
        "copia_fora": copia.alerta_fora(con),
        "protocolo": protocolo,
        "espaco": limites.no_limite(con),
        "disco": vivo.pouco_disco(db.arquivo(con)),
    }
    return [chave for chave in FRASES if ha[chave]]


def alertas(con: sqlite3.Connection) -> list[str]:
    """O próprio aviso também pode falhar: aí quem conta é a tela."""
    x = erros(con)
    if not x or limites.hospedado(con):  # aí quem hospeda é que vê, na lista dele (R-365)
        return []
    return [erro_do_aviso(e) for e in x]


def erros(con: sqlite3.Connection) -> list[str]:
    return [x["erro"] for x in con.execute("SELECT erro FROM aviso_fora WHERE chave = ?", (CANAL,))]


def erro_do_aviso(erro: str) -> str:
    return (
        f"O aviso de falhas não está saindo ({erro}). Peça a quem cuida do servidor para "
        "conferir PRUMO_AVISO_URL e rodar “prumo avisar”."
    )


def conferir_url(url: str) -> str:
    partes = urlsplit(url.strip())
    aqui = partes.hostname in ("localhost", "127.0.0.1")
    if not partes.hostname or (partes.scheme != "https" and not aqui):
        raise Invalido("PRUMO_AVISO_URL deve ser um endereço https://.")
    return url.strip()


def enviar(url: str, texto: str, transporte: httpx.BaseTransport | None = None) -> str:
    """Devolve o erro, sem o endereço: ele costuma ter senha dentro. Vazio: saiu."""
    casa = urlsplit(url).hostname or ""
    if "ntfy" in casa:
        corpo = {"content": texto.encode(), "headers": {"Content-Type": "text/plain"}}
    elif casa.endswith(("discord.com", "discordapp.com")):
        corpo = {"json": {"content": texto}}
    else:  # Slack, Google Chat, n8n e a maioria
        corpo = {"json": {"text": texto}}
    try:
        with httpx.Client(transport=transporte, timeout=15) as http:
            r = http.post(url, **corpo)
    except httpx.HTTPError as erro:
        return f"{casa} não respondeu ({type(erro).__name__})"
    return "" if r.status_code < 300 else f"{casa} respondeu {r.status_code}"


class Vigia:
    """Um passo por minuto. Cada problema é avisado uma vez por dia, e avisa quando se resolve."""

    def __init__(
        self,
        banco: Path,
        url: str,
        escritorio: str,
        dizer: Callable[[str], None] = print,
        transporte: httpx.BaseTransport | None = None,
        lembretes: str = "nenhum",
    ) -> None:
        self.lembretes, self.lembrar_apos = ler_lembretes(lembretes), None
        self.banco, self.url, self.dizer = banco, conferir_url(url), dizer
        self.escritorio, self.transporte = escritorio, transporte
        self.apos: datetime | None = None
        self.sem_banco: date | None = None

    def _lembrar(self, momento: datetime) -> None:
        """Abrir e fechar o dia, uma vez cada, em dia útil e só se houver o que responder."""
        minuto = momento.hour * 60 + momento.minute
        chaves = [c for c, (h, m) in self.lembretes.items() if 0 <= minuto - h * 60 - m < 60]
        if not chaves or (self.lembrar_apos and momento < self.lembrar_apos):
            return
        chave, dia = chaves[0], hoje()
        with db.leitura(self.banco) as con:
            x = con.execute("SELECT * FROM aviso_fora WHERE chave = ?", (chave,)).fetchone()
            if x and local(x["avisado_em"])[:10] == dia.isoformat():
                return
            if contagem.nao_util(dia, contagem.feriados_de(con, None)):
                return
            if not any(fechamento.para_fechar(con, a)["itens"] for a in _da_equipe(con)):
                return
        texto = f"Prumo, {self.escritorio}: {LEMBRETES[chave]}"
        erro = enviar(self.url, texto, self.transporte)
        with db.transacao(self.banco) as con:
            _marcar(con, CANAL if erro else chave, erro or None)
            if not erro:
                con.execute("DELETE FROM aviso_fora WHERE chave = ?", (CANAL,))
        self.lembrar_apos = momento + timedelta(minutes=10) if erro else None
        self.dizer(f"lembrete: {erro or chave.strip('_')}")

    def passo(self, momento: datetime) -> None:
        try:
            self._passo(momento)
        except sqlite3.Error as erro:  # sem o banco não há onde anotar: o aviso sai assim mesmo
            dia = momento.date()
            if self.sem_banco != dia and not isinstance(erro, BancoComDefeito | BancoOcupado):
                falhou = enviar(self.url, f"Prumo, {self.escritorio}: {SEM_BANCO}", self.transporte)
                self.sem_banco = None if falhou else dia
            raise

    def _passo(self, momento: datetime) -> None:
        self._lembrar(momento)
        if not DAS <= momento.hour < ATE or (self.apos and momento < self.apos):
            return
        with db.leitura(self.banco) as con:
            ha = problemas(con, momento)
            avisados = {
                x["chave"]: local(x["avisado_em"])[:10]
                for x in con.execute("SELECT * FROM aviso_fora")
                if x["chave"] in FRASES
            }
        dia = local(agora())[:10]
        novos = [c for c in ha if avisados.get(c) != dia]
        resolvidos = [c for c in avisados if c not in ha]
        if not novos and not resolvidos:
            return
        frases = [FRASES[c] for c in novos] + [RESOLVIDO[c] for c in resolvidos]
        erro = enviar(self.url, f"Prumo, {self.escritorio}: " + " ".join(frases), self.transporte)
        with db.transacao(self.banco) as con:
            if erro:
                _marcar(con, CANAL, erro)
            else:
                for c in novos:
                    _marcar(con, c)
                for c in (*resolvidos, CANAL):
                    con.execute("DELETE FROM aviso_fora WHERE chave = ?", (c,))
        self.apos = momento + DE_NOVO if erro else None
        self.dizer(f"aviso: {erro or ', '.join((*novos, *resolvidos))}")


def _marcar(con: sqlite3.Connection, chave: str, erro: str | None = None) -> None:
    con.execute(
        "INSERT INTO aviso_fora VALUES (?, ?, ?) ON CONFLICT (chave) DO UPDATE SET "
        "avisado_em = excluded.avisado_em, erro = excluded.erro",
        (chave, agora(), erro),
    )
