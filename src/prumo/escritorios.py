"""Vários escritórios num endereço só, um banco para cada (R-289 a R-292).

A pasta é o cadastro: cada escritório é uma subpasta com o nome do seu código e o seu banco dentro.
Não há lista central de que eles dependam. Nada aqui lê caso, cliente ou publicação.
"""

import shutil
import sqlite3
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from prumo import (
    chaves,
    convites,
    copia,
    db,
    laboratorio,
    levar,
    limites,
    mestre,
    pessoas,
    vigia,
    vivo,
)
from prumo.config import Config
from prumo.erros import Conflito, ErroPrumo, Invalido, NaoEncontrado
from prumo.relogio import agora, local

BANCO = levar.BANCO
ENTRADA = "entrada.db"  # onde a IA bate antes de se saber de qual escritório a pessoa é
SUSPENSO = "suspenso.txt"  # na pasta do escritório: vale na hora, para o servidor e o terminal
_NAO_ABRE = "O banco não abre"


def codigos(cfg: Config) -> list[str]:
    pasta = cfg.escritorios
    if not pasta or not pasta.is_dir():
        return []
    return sorted(
        x.name for x in pasta.iterdir() if chaves.CODIGO.fullmatch(x.name) and (x / BANCO).is_file()
    )


def existe(cfg: Config, codigo: str) -> bool:
    return bool(chaves.CODIGO.fullmatch(codigo)) and (cfg.escritorios / codigo / BANCO).is_file()


def suspenso(cfg: Config, codigo: str) -> str:
    """O motivo, ou vazio. Suspenso, ninguém de lá entra; os dados e as cópias ficam (R-296)."""
    try:
        return (cfg.escritorios / codigo / SUSPENSO).read_text("utf-8").strip() or "sem motivo"
    except FileNotFoundError:
        return ""


def suspender(cfg: Config, codigo: str, motivo: str) -> dict[str, Any]:
    if not existe(cfg, codigo):
        raise NaoEncontrado(f"Não há escritório '{codigo}'.")
    if not (motivo := " ".join(motivo.split())[:300]):
        raise Invalido("Falta o motivo.", "O escritório vai lê-lo ao tentar entrar.")
    (cfg.escritorios / codigo / SUSPENSO).write_text(motivo, "utf-8")
    return {"mensagem": f"{codigo} está suspenso. Ninguém de lá entra, e nada foi apagado."}


def reativar(cfg: Config, codigo: str) -> dict[str, Any]:
    if not suspenso(cfg, codigo):
        raise Invalido(f"{codigo} não está suspenso.")
    (cfg.escritorios / codigo / SUSPENSO).unlink(missing_ok=True)
    return {"mensagem": f"{codigo} voltou. As conexões de antes continuam valendo."}


def config_de(cfg: Config, codigo: str) -> Config:
    """As configurações do servidor, com o que é só deste escritório."""
    if not existe(cfg, codigo):
        raise NaoEncontrado(f"Não há escritório '{codigo}'.", "Veja: prumo escritorios")
    pasta = cfg.escritorios / codigo
    with db.leitura(pasta / BANCO) as con:
        x = con.execute("SELECT codigo, nome FROM casa").fetchone()
    if not x or x["codigo"] != codigo:  # pasta copiada ou renomeada: as chaves não abririam aqui
        raise Invalido(
            f"A pasta {codigo} tem o banco de outro escritório ({x['codigo'] if x else 'nenhum'}).",
            "Dê a ela o nome certo, ou traga os dados com: prumo novo --de pacote.zip",
        )
    modelo = pasta / "modelo.docx"
    return cfg.model_copy(
        update={
            "banco": pasta / BANCO,
            "escritorio": x["nome"],
            "copias": cfg.copias / codigo if cfg.copias else pasta / "copias",
            "modelo_peca": modelo if modelo.is_file() else None,
            "primeiro_socio": "",
        }
    )


# ---------------------------------------------------------------- apagar


def apagar(cfg: Config, codigo: str, nome: str = "") -> dict[str, Any]:
    """Banco, cópias daqui e cadastro, sem volta (R-343). Pede o nome por extenso e a suspensão
    antes: um código trocado não pode custar o escritório de outra pessoa."""
    if not cfg.escritorios or not existe(cfg, codigo):
        raise NaoEncontrado(f"Não há escritório '{codigo}'.", "Veja: prumo escritorios")
    pasta = cfg.escritorios / codigo
    banco = (pasta / BANCO).resolve()
    copias = cfg.copias / codigo if cfg.copias else pasta / "copias"
    try:
        dele = config_de(cfg, codigo).escritorio
    except (sqlite3.Error, ErroPrumo):  # o banco quebrou: vale o código no lugar do nome
        dele = codigo
    if not suspenso(cfg, codigo):
        raise Conflito(
            f"{dele} está em uso.",
            "Suspenda antes, na tela Escritórios. Se ele quiser os dados: "
            f"prumo --em {codigo} exportar --para {codigo}.zip",
        )
    if nome != dele:
        n = len([x for x in copias.iterdir() if x.is_file()]) if copias.is_dir() else 0
        raise Invalido(
            f"Isto apaga {dele} para sempre: o banco, {n} cópias neste servidor e o cadastro.",
            f'Para confirmar: prumo apagar {codigo} --nome "{dele}"',
        )
    fora = cfg.escritorios / f".apagar-{codigo}"
    pasta.rename(fora)  # some para o servidor de uma vez, mesmo que apagar demore
    mestre.esquecer(cfg.mestre, codigo, banco)
    for alvo in (fora, copias):  # as cópias podem estar dentro da pasta, e aí já se foram
        try:
            if alvo.is_dir():
                shutil.rmtree(alvo)
        except OSError as erro:
            raise Conflito(
                f"{dele} saiu do ar, mas sobrou uma parte em {alvo}: {erro}.", "Apague-a à mão."
            ) from None
    return {
        "mensagem": f"{dele} ({codigo}) foi apagado deste servidor.",
        "falta": f"Se há cópia fora do servidor, apague lá a pasta {codigo}.",
    }


# ---------------------------------------------------------------- criar


def criar(
    cfg: Config,
    escritorio: str = "",
    socio: str = "",
    email: str | None = None,
    oab: str | None = None,
    plano: str = "teste",
    pacote: Path | None = None,
    de_laboratorio: bool = False,
    trocas: dict[str, str] | None = None,
) -> dict[str, Any]:
    """O banco pronto e o convite de um sócio. Já atende: não é preciso reiniciar nada.

    `de_laboratorio`: com a equipe inventada, para testar e limpar em produção (R-350). `trocas`: os
    nomes que o teste cego sorteou para ela (R-478)."""
    if not cfg.escritorios:
        raise Invalido(
            "Este servidor é de um escritório só.",
            "Para ter vários, preencha PRUMO_ESCRITORIOS (docs/varios-escritorios.md).",
        )
    escritorio, socio = " ".join(escritorio.split())[:80], " ".join(socio.split())
    if de_laboratorio:
        if pacote or socio:
            raise Invalido(
                "O laboratório nasce com a equipe inventada: não recebe pacote nem sócio.",
                "Use: prumo novo --laboratorio",
                regra="R-350",
            )
        escritorio = escritorio or laboratorio.NOME
    if not pacote and not de_laboratorio and not (escritorio and socio):
        raise Invalido("Faltam o nome do escritório e o do primeiro sócio.")
    if plano not in limites.PLANOS:
        raise Invalido(f"Não há plano '{plano}'.", f"Planos: {', '.join(limites.PLANOS)}.")
    onde = cfg.escritorios
    onde.mkdir(parents=True, exist_ok=True)
    # monta à parte e só então põe no lugar: não sobra escritório pela metade
    with tempfile.TemporaryDirectory(prefix=".novo-", dir=onde) as solta:
        obra = Path(solta) / "obra"
        banco = obra / BANCO
        if pacote:
            ficha = levar.abrir(banco, pacote)
            escritorio = escritorio or str(ficha.get("escritorio") or "Escritório")[:80]
            quem = _um_socio(banco, socio)
        else:
            db.migrar(banco)
        if not pacote and not de_laboratorio:
            quem = pessoas.criar_pessoa(banco, socio, "socio", email or None, oab)["id"]
        codigo = _livre(onde)
        with db.transacao(banco) as con:
            con.execute(
                "INSERT OR REPLACE INTO casa (unico, codigo, nome, criada_em) VALUES (1, ?, ?, ?)",
                (codigo, escritorio, agora()),
            )
        conexoes = {}
        if de_laboratorio:
            conexoes = laboratorio.montar(banco, trocas)
            quem = _um_socio(banco, "")
        limites.definir(banco, plano)  # o pacote veio de fora: não é ele que diz o plano
        convite = convites.convidar(
            banco, None, quem, escritorio=escritorio, url_publica=cfg.url_publica
        )
        try:
            obra.rename(onde / codigo)
        except OSError:
            raise Conflito("Não consegui criar agora.", "Tente de novo.") from None
    return {
        "codigo": codigo,
        "escritorio": escritorio,
        "socio": convite["nome"],
        "convite": convite["url"],
        "recado": convite["mensagem"],
        "conexoes": conexoes,
        "mensagem": f"{escritorio} está pronto, com o código {codigo}.",
    }


def _livre(onde: Path) -> str:
    while (onde / (codigo := chaves.novo_escritorio())).exists():
        pass
    return codigo


def _um_socio(banco: Path, nome: str) -> str:
    with db.leitura(banco) as con:
        if nome:
            return pessoas.resolver(con, nome)
        socios = [p["id"] for p in pessoas.listar(con) if p["papel"] == "socio"]
    if not socios:
        raise Invalido("O pacote não tem sócio ativo.", "Diga quem convidar com --socio.")
    return socios[0]


def convite_de_novo(cfg: Config, codigo: str) -> dict[str, Any]:
    """O primeiro convite se perdeu. Depois que alguém entrou, quem convida é o sócio: um convite
    feito aqui abriria os casos do escritório a quem hospeda (R-292)."""
    dele = config_de(cfg, codigo)
    with db.leitura(dele.banco) as con:
        if convites.ja_entraram(con):
            raise Invalido(
                f"{dele.escritorio} já está em uso.",
                "Quem convida agora é um sócio, na tela Equipe.",
                regra="R-292",
            )
    quem = _um_socio(dele.banco, "")
    c = convites.convidar(
        dele.banco, None, quem, escritorio=dele.escritorio, url_publica=cfg.url_publica
    )
    return {
        "codigo": codigo,
        "convite": c["url"],
        "recado": c["mensagem"],
        "mensagem": f"Convite novo de {c['nome']}. O anterior deixou de valer.",
    }


def mudar_plano(cfg: Config, codigo: str, plano: str, **ajustes: int | None) -> dict[str, Any]:
    dele = config_de(cfg, codigo)
    p = limites.definir(dele.banco, plano, **ajustes)
    return {"codigo": codigo, "mensagem": f"{dele.escritorio} agora está no plano {p.nome}."}


# ---------------------------------------------------------------- acompanhar


def estragados(cfg: Config) -> list[str]:
    """Visto só pelo começo do arquivo: rápido o bastante para toda subida."""
    ruins = []
    for codigo in codigos(cfg):
        try:
            if db.versao_escrita(cfg.escritorios / codigo / BANCO) is None:
                ruins.append(codigo)
        except OSError:
            ruins.append(codigo)
    return ruins


def preparar(cfg: Config) -> dict[str, str]:
    """Atualiza o banco de todos (`prumo migrar`). O que falhar fica para trás sozinho (R-291)."""
    falhas = {}
    for codigo in codigos(cfg):
        try:
            dele = config_de(cfg, codigo)
            copia.atualizar(Path(dele.banco), dele.pasta_copias)
        except (sqlite3.Error, OSError, ErroPrumo) as erro:
            falhas[codigo] = _curto(erro)
    return falhas


def preparar_entrada(cfg: Config) -> Path:
    """Só guarda pedidos de conexão que duram minutos: com defeito, começa outro."""
    banco = cfg.escritorios / ENTRADA
    try:
        db.migrar(banco)
        with db.leitura(banco) as con:
            if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("quick_check")
    except sqlite3.DatabaseError:
        ruim = banco.with_name(f"entrada-com-defeito-{datetime.now():%Y%m%d%H%M%S}.db")
        banco.rename(ruim)
        for resto in ("-wal", "-shm"):
            Path(f"{banco}{resto}").unlink(missing_ok=True)
        db.migrar(banco)
    return banco


def _curto(erro: Exception) -> str:
    return erro.mensagem if isinstance(erro, ErroPrumo) else f"{_NAO_ABRE} ({erro})"


def listar(cfg: Config) -> dict[str, Any]:
    """Nome, plano, uso e falhas de cada um, lidos na hora. Com defeito vem antes."""
    itens, so_aqui, ensaiada, fora = [], False, False, True
    for codigo in codigos(cfg):
        x: dict[str, Any] = {"codigo": codigo, "nome": codigo, "falhas": []}
        try:
            banco = cfg.escritorios / codigo / BANCO
            x["nome"] = config_de(cfg, codigo).escritorio
            x["suspenso"] = suspenso(cfg, codigo)
            x["laboratorio"] = bool(laboratorio.grupo(banco))
            x |= limites.situacao(banco)
            with db.leitura(banco) as con:
                x["desde"] = con.execute("SELECT criada_em FROM casa").fetchone()["criada_em"]
                x["comecou"] = convites.ja_entraram(con)
                x["falhas"] = [
                    *copia.alertas(con),
                    *(vigia.erro_do_aviso(e) for e in vigia.erros(con)),
                    *(["O espaço do plano está no fim."] if limites.no_limite(con) else []),
                ]
                so_aqui = so_aqui or bool(copia.alerta_fora(con))
                guardada = copia.situacao(con)
                ensaiada = ensaiada or bool(guardada["ensaiada_em"])
                fora = fora and bool(guardada["fora_em"])
        except (sqlite3.Error, OSError, ErroPrumo) as erro:
            x["falhas"] = [_curto(erro)]
        itens.append(x)
    itens.sort(key=lambda x: (not x["falhas"], x["nome"].lower()))
    return {
        "itens": itens,
        "com_falha": sum(bool(x["falhas"]) for x in itens),
        "copias_so_aqui": so_aqui,
        "ensaiada": ensaiada,
        "copias_fora": fora and not so_aqui,  # medido; sem cópia nenhuma, não se sabe
    }


def como_texto(d: dict[str, Any]) -> str:
    if not d["itens"]:
        return "Nenhum escritório ainda."
    linhas = [
        f"{'Código':7} {'Escritório':26} {'Plano':11} {'Espaço (MB)':>12} {'Pessoas':>8} "
        f"{'Chamadas em 30 dias':>20}  Último uso"
    ]
    for x in d["itens"]:
        if p := x.get("plano"):
            linhas.append(
                f"{x['codigo']:7} {x['nome'][:26]:26} {p.nome:11} "
                f"{limites.de(x['usado'] / limites.MB, p.banco_mb):>12} "
                f"{limites.de(x['pessoas'], p.pessoas):>8} {x['chamadas']:>20}  "
                f"{(x['ultimo'] or '—')[:10]}"
            )
        else:
            linhas.append(f"{x['codigo']:7} {x['nome'][:26]}")
        if x.get("laboratorio"):
            linhas.append("        laboratório: dados inventados, que as IAs de teste podem apagar")
        if x.get("suspenso"):
            linhas.append(f"        suspenso: {x['suspenso']}")
        linhas += [f"        atenção: {f}" for f in x["falhas"]]
    if d["copias_so_aqui"]:
        linhas.append("\natenção: as cópias de segurança estão só neste servidor.")
    return "\n".join(linhas)


class Zelador:
    """Uma vez por dia, conta a quem hospeda quantos escritórios pedem atenção. Só o código sai: o
    aviso passa por serviço de terceiros."""

    def __init__(
        self,
        cfg: Config,
        dizer: Callable[[str], None] = print,
        enviar: Callable[[str, str], str] = vigia.enviar,
    ) -> None:
        self.cfg, self.dizer, self.enviar = cfg, dizer, enviar
        self.url = vigia.conferir_url(cfg.aviso_url)
        self.feito, self.apos = "", None

    def passo(self, momento: datetime) -> None:
        dia = local(agora())[:10]
        if not vigia.DAS <= momento.hour < vigia.ATE or self.feito == dia:
            return
        if self.apos and momento < self.apos:
            return
        self.apos = momento + vigia.DE_NOVO
        d = listar(self.cfg)
        ruins = [x["codigo"] for x in d["itens"] if x["falhas"]]
        frases = []
        if ruins:
            frases.append(f"{len(ruins)} de {len(d['itens'])} pedem atenção: {', '.join(ruins)}.")
        if d["copias_so_aqui"]:
            frases.append("As cópias de segurança estão só no servidor.")
        if vivo.pouco_disco(self.cfg.escritorios / ENTRADA):
            frases.append("O disco do servidor está no fim.")
        if not frases:
            return  # olha de novo daqui a uma hora
        erro = self.enviar(self.url, f"Prumo, escritórios: {' '.join(frases)}")
        self.feito = "" if erro else dia
        self.dizer(f"aviso: {erro or ' '.join(frases)}")
