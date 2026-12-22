"""Falha que ninguém vê é a pior: o vigia leva o aviso para fora do Pauta (R-164).

Os alertas já aparecem na caixa, no painel e na IA. Mas só para quem abre. Com `PAUTA_AVISO_URL`,
uma frase vai uma vez por dia ao celular ou ao grupo da equipe, até alguém resolver. Serve o ntfy
(livre, aplicativo no celular), Slack, Discord, Google Chat ou automação que receba um POST. A frase
não leva cliente, processo nem link pessoal: passa por serviço de terceiros.
"""

import sqlite3
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from pauta import copia, db, diario
from pauta.erros import Invalido
from pauta.relogio import agora, local

DAS = 9  # antes disso, o computador do escritório ainda pode estar por ligar
ATE = 20
DE_NOVO = timedelta(hours=1)
CANAL = "_canal"
FRASES = {
    "diario": "As publicações não foram lidas. Abra o Pauta e toque em “Buscar publicações”.",
    "copia": "A cópia de segurança não foi feita. Avise quem cuida do servidor.",
    "copia_fora": "As cópias de segurança estão só no servidor. Avise quem cuida dele.",
    "protocolo": "Há um protocolo eletrônico sem confirmação. Abra o Pauta e confira no tribunal.",
}
RESOLVIDO = {
    "diario": "As publicações voltaram a ser lidas.",
    "copia": "A cópia de segurança voltou a ser feita.",
    "copia_fora": "As cópias de segurança voltaram a sair do servidor.",
    "protocolo": "Nenhum protocolo eletrônico sem confirmação.",
}


def problemas(con: sqlite3.Connection) -> list[str]:
    parado = (datetime.fromisoformat(agora()) - DE_NOVO).isoformat(timespec="seconds")
    protocolo = con.execute(
        "SELECT 1 FROM protocolo WHERE situacao = 'conferir' "
        "OR (situacao IN ('aguardando', 'em_andamento') AND mudou_em < ?)",
        (parado,),
    ).fetchone()
    ha = {
        "diario": diario.alertas(con),
        "copia": copia.alertas(con),
        "copia_fora": copia.alerta_fora(con),
        "protocolo": protocolo,
    }
    return [chave for chave in FRASES if ha[chave]]


def alertas(con: sqlite3.Connection) -> list[str]:
    """O próprio aviso também pode falhar: aí quem conta é a tela."""
    x = con.execute("SELECT erro FROM aviso_fora WHERE chave = ?", (CANAL,)).fetchone()
    if not x:
        return []
    return [
        f"O aviso de falhas não está saindo ({x['erro']}). Peça a quem cuida do servidor para "
        "conferir PAUTA_AVISO_URL e rodar “pauta avisar”."
    ]


def conferir_url(url: str) -> str:
    partes = urlsplit(url.strip())
    aqui = partes.hostname in ("localhost", "127.0.0.1")
    if not partes.hostname or (partes.scheme != "https" and not aqui):
        raise Invalido("PAUTA_AVISO_URL deve ser um endereço https://.")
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
    ) -> None:
        self.banco, self.url, self.dizer = banco, conferir_url(url), dizer
        self.escritorio, self.transporte = escritorio, transporte
        self.apos: datetime | None = None

    def passo(self, momento: datetime) -> None:
        if not DAS <= momento.hour < ATE or (self.apos and momento < self.apos):
            return
        with db.leitura(self.banco) as con:
            ha = problemas(con)
            avisados = {
                x["chave"]: local(x["avisado_em"])[:10]
                for x in con.execute("SELECT * FROM aviso_fora WHERE chave != ?", (CANAL,))
            }
        dia = local(agora())[:10]
        novos = [c for c in ha if avisados.get(c) != dia]
        resolvidos = [c for c in avisados if c not in ha]
        if not novos and not resolvidos:
            return
        frases = [FRASES[c] for c in novos] + [RESOLVIDO[c] for c in resolvidos]
        erro = enviar(self.url, f"Pauta, {self.escritorio}: " + " ".join(frases), self.transporte)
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
