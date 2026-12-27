"""Tudo num processo só: servidor, leitura do diário e cópia de segurança (D-62).

É assim no contêiner (`TEMIS_ROTINAS=1`, que o compose já liga) e no computador de alguém.
"""

import os
import threading
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from temis import (
    captura,
    convites,
    copia,
    correio,
    db,
    diario,
    escritorios,
    espera,
    fluxos,
    pessoas,
    provisao,
    vigia,
)
from temis.config import Config

HORA_DOS_FLUXOS = 5  # antes de alguém abrir o dia
DE_NOVO = timedelta(hours=1)


def dizer(mensagem: str) -> None:
    print(f"{datetime.now():%d/%m %H:%M} {mensagem}", flush=True)


# Quem devolve um tempo diz: enquanto o banco não mudar, só me chame de novo depois disto
Passo = Callable[[datetime], timedelta | None]
NADA = timedelta.max


def dizer_de(cfg: Config) -> Callable[[str], None]:
    """No registro do servidor, cada linha conta de qual escritório é."""
    if not cfg.escritorios:
        return dizer
    codigo = Path(cfg.banco).parent.name
    return lambda mensagem: dizer(f"{codigo}: {mensagem}")


def leitor(cfg: Config) -> Passo:
    cnj = diario.Cnj(cfg.djen_url)
    return captura.Robo(
        Path(cfg.banco), cnj, cfg.diario_horas, cfg.diario_tribunais, dizer_de(cfg)
    ).passo


def copiador(cfg: Config) -> Passo:
    return copia.Robo(Path(cfg.banco), cfg.pasta_copias, cfg.copia_hora, dizer_de(cfg)).passo


def carteiro(cfg: Config) -> Passo:
    return correio.Carteiro(Path(cfg.banco), cfg, dizer_de(cfg)).passo


def dos_fluxos(cfg: Config) -> Passo:
    return DosFluxos(Path(cfg.banco), dizer_de(cfg)).passo


def das_esperas(cfg: Config) -> Passo:
    """A mudança grande que ninguém segurou acontece na hora marcada (R-387)."""
    banco, dizer = Path(cfg.banco), dizer_de(cfg)

    def passo(_: datetime) -> timedelta | None:
        if n := espera.vencer(banco):
            dizer(f"mudança grande: {n} contagem(ns) no fim")
        return None if espera.contando(banco) else NADA

    return passo


def _como_esta(banco: Path) -> tuple[tuple[int, int] | None, ...]:
    """Muda quando alguém grava. Olhar o arquivo custa mil vezes menos que abrir o banco."""
    r = []
    for x in (str(banco), f"{banco}-wal"):
        try:
            s = os.stat(x)
            r.append((s.st_mtime_ns, s.st_size) if s.st_size else None)
        except FileNotFoundError:
            r.append(None)
    return tuple(r)


class EmCada:
    """O mesmo passo em cada escritório, um por vez. O que falha num não para os outros, e quem
    chegou com o servidor no ar entra na volta seguinte (R-291).

    Com milhares deles, quase nenhum tem o que fazer neste minuto: o passo que disse isso dorme até
    o banco mudar. E entre um e outro há uma folga, para quem está usando passar na frente (R-412).
    """

    FOLGA, TETO_DA_FOLGA = 4, 0.1  # vezes o que o passo levou, até este tanto de segundos

    def __init__(
        self, cfg: Config, criar: Callable[[Config], Passo], ate_suspensos: bool = False
    ) -> None:
        self.cfg, self.criar, self.ate_suspensos = cfg, criar, ate_suspensos
        self.passos: dict[str, Passo] = {}
        self.dito: dict[str, str] = {}  # o mesmo erro, a cada minuto, encheria o registro
        self.quietos: dict[str, tuple[Any, datetime | None]] = {}

    def passo(self, momento: datetime) -> None:
        quais = [
            c
            for c in escritorios.codigos(self.cfg)
            if self.ate_suspensos or not escritorios.suspenso(self.cfg, c)
        ]
        for codigo in quais:
            esta = _como_esta(self.cfg.escritorios / codigo / escritorios.BANCO)
            antes, ate = self.quietos.get(codigo, (None, None))
            if antes == esta and (ate is None or momento < ate):
                continue
            self.quietos.pop(codigo, None)
            comeco = time.perf_counter()
            try:
                if codigo not in self.passos:
                    dele = escritorios.config_de(self.cfg, codigo)
                    copia.atualizar(Path(dele.banco), dele.pasta_copias)
                    self.passos[codigo] = self.criar(dele)
                if quieto := self.passos[codigo](momento):
                    self.quietos[codigo] = (esta, None if quieto == NADA else momento + quieto)
                self.dito.pop(codigo, None)
            except Exception as erro:
                if self.dito.get(codigo) != str(erro):
                    dizer(f"{codigo}: {erro}")
                self.dito[codigo] = str(erro)
            time.sleep(min(self.FOLGA * (time.perf_counter() - comeco), self.TETO_DA_FOLGA))
        for codigo in set(self.passos) - set(quais):
            del self.passos[codigo]
            self.quietos.pop(codigo, None)


def para_todos(cfg: Config, criar: Callable[[Config], Passo], ate_suspensos: bool = False) -> Passo:
    """Num servidor de um escritório, o passo dele; no de vários, o de cada um. O horário mal
    escrito aparece aqui, antes de o servidor subir."""
    dele = criar(cfg)
    return EmCada(cfg, criar, ate_suspensos).passo if cfg.escritorios else dele


def passos_da_copia(cfg: Config) -> list[Passo]:
    """As cópias dos escritórios e, de quem hospeda, a do banco mestre."""
    passos = [para_todos(cfg, copiador, ate_suspensos=True)]
    if cfg.mestre:
        passos.append(
            copia.RoboDoMestre(cfg.mestre, pasta_do_mestre(cfg), cfg.copia_hora, dizer).passo
        )
    return passos


def pasta_do_mestre(cfg: Config) -> Path:
    return cfg.copias or (cfg.escritorios / "copias" if cfg.escritorios else cfg.pasta_copias)


def _repetir(passo: Passo, fuso: ZoneInfo) -> None:
    while True:
        try:
            passo(datetime.now(fuso))
        except Exception as erro:  # a rotina não pode morrer calada
            dizer(f"rotina: {erro}")
        time.sleep(60)


def ligar(cfg: Config) -> None:
    for passo in (para_todos(cfg, leitor), *passos_da_copia(cfg)):
        _em_paralelo(passo, cfg)


def ligar_vigia(cfg: Config) -> None:
    """No processo do servidor, que é quem está de pé: vê também os robôs que pararam (R-164). Com
    vários escritórios, o prazo de cada um é assunto dele: a quem hospeda, só o do servidor."""
    if cfg.aviso_url and cfg.escritorios:
        _em_paralelo(escritorios.Zelador(cfg, dizer).passo, cfg)
    elif cfg.aviso_url:
        v = vigia.Vigia(cfg.banco, cfg.aviso_url, cfg.escritorio, dizer, lembretes=cfg.lembretes)
        _em_paralelo(v.passo, cfg)


def ligar_correio(cfg: Config) -> None:
    """Liga mesmo sem servidor de e-mail: quem já contava com o aviso precisa saber que parou."""
    _em_paralelo(para_todos(cfg, carteiro), cfg)


class DosFluxos:
    """Os fluxos por data e por silêncio e a fotografia do mês, de madrugada; ao ligar,
    faz o que ficou para trás."""

    def __init__(self, banco: Path, dizer: Callable[[str], None] = print) -> None:
        self.banco, self.dizer = banco, dizer
        self.feito: date | None = None
        self.apos: datetime | None = None

    def passo(self, momento: datetime) -> None:
        if momento.hour < HORA_DOS_FLUXOS or self.feito == momento.date():
            return
        if self.apos and momento < self.apos:
            return
        self.apos = momento + DE_NOVO
        try:
            meses = provisao.fechar_meses(self.banco)
            n = fluxos.rodar(self.banco)
            diario.anotar_rotina(self.banco, "rotinas")
        except Exception as erro:
            self.dizer(f"fluxos: {erro}")
            diario.anotar_rotina(self.banco, "rotinas", str(erro) or type(erro).__name__)
            return
        self.feito, self.apos = momento.date(), None
        if meses:
            self.dizer(f"risco: fotografia de {', '.join(meses)}")
        if n:
            self.dizer(f"fluxos: {n} tarefa(s) criada(s)")


def ligar_fluxos(cfg: Config) -> None:
    """O que o escritório criou ("todo dia 5"): rodam onde o servidor estiver (R-274)."""
    _em_paralelo(para_todos(cfg, dos_fluxos), cfg)
    _em_paralelo(para_todos(cfg, das_esperas), cfg)


def _em_paralelo(passo: Passo, cfg: Config) -> None:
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
