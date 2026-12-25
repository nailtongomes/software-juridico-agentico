"""Tudo num processo só: servidor, leitura do diário e cópia de segurança (D-62).

Para onde só cabe um contêiner (Sliplane e parecidos) e para o computador de alguém. No servidor
próprio, o compose separa os três.
"""

import threading
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pauta import captura, ciclos, convites, copia, correio, db, diario, pessoas, vigia
from pauta.config import Config

HORA_DOS_CICLOS = 5  # antes de alguém abrir o dia
DE_NOVO = timedelta(hours=1)


def dizer(mensagem: str) -> None:
    print(f"{datetime.now():%d/%m %H:%M} {mensagem}", flush=True)


def robos(cfg: Config) -> list[Callable[[datetime], None]]:
    """O passo de cada rotina. Horário mal escrito aparece aqui, antes de o servidor subir."""
    banco = Path(cfg.banco)
    leitor = captura.Robo(
        banco, diario.Cnj(cfg.djen_url), cfg.diario_horas, cfg.diario_tribunais, dizer
    )
    copiador = copia.Robo(banco, cfg.pasta_copias, cfg.copia_hora, dizer, cfg.mestre)
    return [leitor.passo, copiador.passo]


def _repetir(passo: Callable[[datetime], None], fuso: ZoneInfo) -> None:
    while True:
        try:
            passo(datetime.now(fuso))
        except Exception as erro:  # a rotina não pode morrer calada
            dizer(f"rotina: {erro}")
        time.sleep(60)


def ligar(cfg: Config) -> None:
    for passo in robos(cfg):
        _em_paralelo(passo, cfg)


def ligar_vigia(cfg: Config) -> None:
    """No processo do servidor, que é quem está de pé: vê também os robôs que pararam (R-164)."""
    if cfg.aviso_url:
        v = vigia.Vigia(cfg.banco, cfg.aviso_url, cfg.escritorio, dizer, lembretes=cfg.lembretes)
        _em_paralelo(v.passo, cfg)


def ligar_correio(cfg: Config) -> None:
    """Liga mesmo sem servidor de e-mail: quem já contava com o aviso precisa saber que parou."""
    _em_paralelo(correio.Carteiro(Path(cfg.banco), cfg, dizer).passo, cfg)


class DosCiclos:
    """As rotinas da casa, uma vez por dia, de madrugada; ao ligar, faz o que ficou para trás."""

    def __init__(self, banco: Path, dizer: Callable[[str], None] = print) -> None:
        self.banco, self.dizer = banco, dizer
        self.feito: date | None = None
        self.apos: datetime | None = None

    def passo(self, momento: datetime) -> None:
        if momento.hour < HORA_DOS_CICLOS or self.feito == momento.date():
            return
        if self.apos and momento < self.apos:
            return
        self.apos = momento + DE_NOVO
        try:
            n = ciclos.rodar(self.banco)
            diario.anotar_rotina(self.banco, "rotinas")
        except Exception as erro:
            self.dizer(f"rotinas: {erro}")
            diario.anotar_rotina(self.banco, "rotinas", str(erro) or type(erro).__name__)
            return
        self.feito, self.apos = momento.date(), None
        if n:
            self.dizer(f"rotinas: {n} tarefa(s) criada(s)")


def ligar_ciclos(cfg: Config) -> None:
    """As rotinas que a casa criou ("todo dia 5"): rodam onde o servidor estiver (R-274)."""
    _em_paralelo(DosCiclos(Path(cfg.banco), dizer).passo, cfg)


def _em_paralelo(passo: Callable[[datetime], None], cfg: Config) -> None:
    threading.Thread(target=_repetir, args=(passo, ZoneInfo(cfg.fuso)), daemon=True).start()


def primeiro_convite(cfg: Config) -> str | None:
    """Convite do primeiro sócio, para onde não há terminal (R-149).

    Vale enquanto ninguém tiver conectado uma IA: cada reinício faz um convite novo e o anterior
    deixa de valer. Depois disso, a variável não faz mais nada.
    """
    nome = cfg.primeiro_socio.strip()
    if not nome:
        return None
    banco = Path(cfg.banco)
    with db.leitura(banco) as con:
        if convites.conectados(con):
            return None
        socios = [p["id"] for p in pessoas.listar(con) if p["papel"] == "socio"]
    quem = socios[0] if socios else pessoas.criar_pessoa(banco, nome, "socio", None, None)["id"]
    return convites.convidar(
        banco, None, quem, escritorio=cfg.escritorio, url_publica=cfg.url_publica
    )["url"]
