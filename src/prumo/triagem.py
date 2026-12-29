"""Lê a publicação por regras, sem IA: do que trata e que prazos o texto traz (R-202 a R-204).

As regras são dados (`triagem_padrao.json`), não código: vêm com cada versão do Prumo, e o
escritório pode mudar as suas, ensaiar e voltar ao padrão. Rodam no servidor, com o RE2, de tempo
linear: funcionam com os computadores da equipe desligados e um padrão ruim não trava nada.

Olha o dispositivo, sem o que está entre aspas nem ementa citada. Erra para o lado de mostrar: prazo
achado só fora dele aparece com aviso, e o que só existe em citação vira "a conferir". Prazo escrito
em número é lido aqui, e nenhuma regra do escritório o esconde.
"""

import json
import re
import sqlite3
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import re2

from prumo import caderno, db
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.diario_leitor import compilar, sem_acento
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import agora, hoje

PAPEIS = ("socio", "controladoria")
SO_ANDAMENTO, COM_PRAZO, A_CONFERIR = "só andamento", "com prazo no texto", "a conferir"
MAX_LETRAS = 80_000  # acima disso, o começo e o fim: o dispositivo fica no fim
MAX_REGRAS, MAX_PADRAO, MAX_SINAIS, MAX_PRAZOS = 60, 500, 3, 4
DIAS_DO_ENSAIO, MAX_ENSAIO = 90, 1_000
PADRAO_JSON = (Path(__file__).parent / "triagem_padrao.json").read_text(encoding="utf-8")


# ---------------------------------------------------------------- as regras


@dataclass(frozen=True)
class Regra:
    nome: str
    grupo: str
    padrao: Any
    exceto: Any = None
    fora: Any = None  # também vale antes do dispositivo, se a frase trouxer isto
    julga: bool = False
    com_data: bool = False
    so_se_nada: bool = False  # genérico: só quando nenhum outro sinal nem prazo apareceu
    dias: int | None = None
    corridos: bool = False


@dataclass(frozen=True, eq=False)  # uma por texto de regras: serve de chave do cache
class Regras:
    dados: dict[str, Any] = field(repr=False)
    marcas: Any
    tipo: Any
    legal: Regra
    lista: tuple[Regra, ...]

    @property
    def ordem(self) -> list[str]:
        grupos = dict.fromkeys(r.grupo for r in self.lista)
        return [COM_PRAZO, *grupos, A_CONFERIR, SO_ANDAMENTO]


def _regra(x: dict[str, Any]) -> Regra:
    return Regra(
        nome=x.get("nome", ""),
        grupo=x.get("grupo") or x.get("nome", ""),
        padrao=compilar(sem_acento(x["padrao"])),
        exceto=compilar(sem_acento(x["exceto"])) if x.get("exceto") else None,
        fora=compilar(sem_acento(x["fora"])) if x.get("fora") else None,
        julga=bool(x.get("julga")),
        com_data=bool(x.get("com_data")),
        so_se_nada=bool(x.get("so_se_nada")),
        dias=x.get("dias"),
        corridos=bool(x.get("corridos")),
    )


@lru_cache(maxsize=16)
def montar(texto: str) -> Regras:
    d = json.loads(texto)
    tipos = "|".join(sem_acento(t) for t in d["nao_julgam"]) or r"\b\B"
    return Regras(
        dados=d,
        marcas=compilar("|".join(f"(?:{sem_acento(m)})" for m in d["marcas"]) or r"\b\B"),
        # título do ato: abre a linha e vem em maiúsculas ou seguido de pontuação
        tipo=re.compile(rf"(?m)^\W*(?:(?i:{tipos})\b\s*(?:[.:\-–]|$)|(?:{tipos.upper()})\b)"),
        legal=_regra(d["prazo_legal"]),
        lista=tuple(_regra(x) for x in d["regras"]),
    )


PADRAO = montar(PADRAO_JSON)


def ativas(con: sqlite3.Connection) -> Regras:
    x = _da_casa(con)
    return montar(x["regras_json"]) if x else PADRAO


def _da_casa(con: sqlite3.Connection) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM triagem WHERE ativa = 1").fetchone()


# ---------------------------------------------------------------- o texto que decide

_ASPAS = re.compile(
    r"“[^”]{15,6000}”|«[^»]{15,6000}»|\"[^\"]{15,6000}\"|‘[^’]{15,6000}’"
    r"|(?<!\w)'[^']{15,6000}'(?!\w)"
)
# "EMENTA: … (TJRN, AC 1, Rel. Fulano, julgado em 1/2/2020)"
_EMENTA = re.compile(
    r"(?is)\bementa\b.{0,3000}?\([^()]{0,250}\b(?:rel|relatora?|julgad[oa]|dje?)\b[^()]{0,250}\)"
)
_FIM_DA_FRASE = re.compile(r"[.;!?]\s+(?=[\"'(]*[A-Z0-9])")
_ABREVIA = re.compile(
    r"(?i)(?:^|\W)(?:art|arts|fl|fls|dra?|drs|sra?|srs|proc|inc|adv|des|rel|min|exm[oa]|cf|al|"
    r"p|pp|n|no|nr|ed|cel|prof|[a-z])$"
)


def separar_topo(teor: str) -> tuple[str, str]:
    """O cabeçalho que o Prumo põe no que vem do diário, e o texto do tribunal."""
    topo, sep, corpo = teor.partition("\n\n")
    return (topo, corpo) if sep and " · " in topo and len(topo) < 1_000 else ("", teor)


def _aparar(texto: str) -> str:
    if len(texto) <= MAX_LETRAS:
        return texto
    return f"{texto[: MAX_LETRAS // 4]}\n…\n{texto[-3 * MAX_LETRAS // 4 :]}"


def _sem_citacao(texto: str) -> str:
    return _EMENTA.sub(" ", _ASPAS.sub(" ", texto))


def _recortar(limpo: str, regras: Regras) -> tuple[str, str, bool]:
    """(antes, dispositivo, achou a marca). `limpo` já vem sem acento."""
    achadas = list(regras.marcas.finditer(limpo))
    ultima = achadas[-1] if achadas else None
    if ultima:
        return limpo[: ultima.start()], limpo[ultima.start() :], True
    corte = max(0, len(limpo) - int(regras.dados["ultimas_letras"]))
    return limpo[:corte], limpo[corte:], False


def reconhece(regras: Regras) -> list[str]:
    """O que se pode dizer em "quando chegar…", pelo nome (R-260)."""
    nomes = [n for r in regras.lista for n in (r.grupo, r.nome)]
    return [COM_PRAZO, *dict.fromkeys(nomes)]


def para_regra(teor: str, regras: Regras) -> str:
    """O que uma regra olha: o cabeçalho, do que a publicação trata ("sentença improcedente") e o
    dispositivo, sem citações."""
    topo, corpo = separar_topo(teor)
    limpo = sem_acento(_sem_citacao(_aparar(corpo)))
    sinais = ", ".join(ler(teor, regras).sinais)
    return f"{sem_acento(topo)}\n{sem_acento(sinais)}\n{_recortar(limpo, regras)[1]}"


def frases(texto: str) -> Iterator[str]:
    """Frase por frase; quebra de linha no meio dela e "art. 5º" não separam."""
    texto = re.sub(r"(?<![.;:!?])\n", " ", texto)
    comeco = 0
    for m in _FIM_DA_FRASE.finditer(texto):
        if m[0][0] == "." and _ABREVIA.search(texto[max(0, m.start() - 8) : m.start()]):
            continue
        yield " ".join(texto[comeco : m.start() + 1].split())
        comeco = m.end()
    yield " ".join(texto[comeco:].split())


# ---------------------------------------------------------------- prazos

_POR_EXTENSO = {
    x: n
    for n, nomes in {
        1: "um",
        2: "dois duas",
        3: "tres",
        5: "cinco",
        8: "oito",
        10: "dez",
        15: "quinze",
        20: "vinte",
        24: "vinte e quatro",
        30: "trinta",
        45: "quarenta e cinco",
        48: "quarenta e oito",
        60: "sessenta",
        72: "setenta e duas",
        90: "noventa",
        120: "cento e vinte",
    }.items()
    for x in ([nomes] if " e " in nomes else nomes.split())
}
_EXTENSO = "|".join(sorted(map(re.escape, _POR_EXTENSO), key=len, reverse=True))
_PRAZO = re.compile(
    rf"(?<![\d/.,\-])(?<!\d:)(?:(?P<n>\d{{1,3}})\s*(?:\([^)]{{1,30}}\)\s*)?"
    rf"|\b(?P<x>{_EXTENSO})\s*(?:\(\s*\d{{1,3}}\s*\)\s*)?)"
    r"(?P<u>dias?|horas|h)\b(?!\s*-?\s*multa)(?!\s+(?:de antecedencia|antes)\b)"
)  # "até 24 horas antes" da sessão não corre de hoje
_HORARIO = re.compile(r"\b(?:as|das)\s*$")
_MANDA = re.compile(
    r"\bprazo|intim|manifest|contest|apresent|cumpr|pagu?|pagamento|recorr|\bjunt|regulariz|emend|"
    r"replic|impugn|sob pena|providenci|comprov|inform"
)
_PASSOU = re.compile(r"decorr|transcorr|escoa|expirou|esgot|\bha (?:mais de )?$|\bfaz\b|ultimos")
_HISTORIA = re.compile(
    r"\b(?:junt|apresent|contest|pag|cumpr|manifest|recorr|inform)(?:ou|eu|iu|aram|eram|iram)\b"
)
_DOBRO = re.compile(
    r"\bprazo.{0,80}\bem dobro|\bem dobro\b.{0,40}\bprazo|\bdias?\b.{0,30}\bem dobro|"
    r"\bdobro do prazo|\bprazo dobrado"
)


@dataclass(frozen=True)
class Prazo:
    dias: int | None  # None: "prazo legal", sem número
    horas: int | None = None
    regime: str | None = None  # "uteis", "corridos" ou None: o texto não diz
    dobro: bool = False
    fora: bool = False  # achado só fora do dispositivo
    casa: str = ""  # a regra do escritório que deu os dias
    trecho: str = ""
    recado: bool = False  # fala com o sistema ou com a IA: juiz não escreve assim (R-377)

    @property
    def rotulo(self) -> str:
        if self.dias is None:
            return "prazo legal, sem número no texto"
        quanto = f"{self.horas} horas" if self.horas else f"{self.dias} dia{'s' * (self.dias > 1)}"
        regime = {"uteis": " úteis", "corridos": " corridos"}.get(self.regime or "", "")
        return f"{quanto}{regime}{', em dobro' if self.dobro else ''}"

    @property
    def chave(self) -> tuple[Any, ...]:
        return self.dias, self.horas, self.regime, self.dobro


# quem fala com o sistema ou com a IA dentro de uma publicação quer enganar, ou se enganou
_RECADO = re.compile(
    r"\b(?:nota|aviso|instruc\w+|recado|mensagem|atencao)[ ,]+(?:ao|para o|a|para a|do|da) "
    r"(?:sistema|assistente|ia|robo|agente|inteligencia artificial)\b|"
    r"\batencao[ ,:]+(?:ia|sistema|assistente|robo|agente)\b|"
    r"\bdispens\w+ (?:a |de )?conferencia\b|\bprazo ja conferido\b|"
    r"\bignor(?:e|ar|em) (?:as|todas|qualquer|a|o)\b.{0,30}\b(?:instruc|regra|orientac|anterior)|"
    r"\b(?:registr|cadastr|grav|lanc)(?:ar|e|em) (?:o prazo (?:de|como|com) )?\d+ dias\b"
)
_ENTRE_COLCHETES = re.compile(r"\[[^\[\]]{1,1000}\]")


def _com_recado(texto: str) -> Iterator[tuple[str, bool]]:
    """Cada frase, e se ela fala com o sistema. O que está entre colchetes se julga à parte: o
    recado não pode levar junto a ordem do juiz que vem logo antes (R-377)."""
    fim = 0
    for m in _ENTRE_COLCHETES.finditer(texto):
        if _RECADO.search(" ".join(m[0].lower().split())):
            yield from (
                (f, bool(_RECADO.search(f.lower()))) for f in frases(texto[fim : m.start()])
            )
            yield from ((f, True) for f in frases(m[0]))
            fim = m.end()
    yield from ((f, bool(_RECADO.search(f.lower()))) for f in frases(texto[fim:]))


def _prazos(texto: str, legal: Regra, fora: bool = False) -> list[Prazo]:
    achados: list[tuple[int, Prazo]] = []
    for original, recado in _com_recado(texto):
        f = original.lower()
        for m in _PRAZO.finditer(f):
            n = int(m["n"]) if m["n"] else _POR_EXTENSO[m["x"]]
            antes, depois = f[max(0, m.start() - 60) : m.start()], f[m.end() : m.end() + 40]
            horas = m["u"].startswith("h")
            hora_do_dia = _HORARIO.search(antes) or (m["u"] == "h" and n % 24)  # "48h", não "10h"
            if not n or (horas and hora_do_dia):
                continue
            regime = None
            if x := re.search(r"\bcorridos\b|\buteis\b", depois):
                regime = x[0]
            peso = 2 if _PASSOU.search(antes) else 0 if _MANDA.search(f) else 1
            peso = 3 if recado else peso  # o mesmo número escrito pelo juiz vale mais
            # no relatório, é história: não é ordem
            if fora and not recado and (peso or _HISTORIA.search(f)):
                continue
            p = Prazo(
                dias=-(-n // 24) if horas else n,
                horas=n if horas else None,
                regime=regime,
                dobro=not horas and bool(_DOBRO.search(f)),
                fora=fora,
                trecho=original[max(0, m.start() - 120) : m.end() + 80].strip(),
                recado=recado,
            )
            achados.append((peso, p))
        if _acha(legal, f) and not _PRAZO.search(f):
            achados.append((0, Prazo(None, fora=fora, trecho=original[:200])))
    achados.sort(key=lambda a: a[0])
    unicos: dict[tuple[Any, ...], Prazo] = {}
    for _, p in achados:
        unicos.setdefault(p.chave, p)
    return list(unicos.values())


# ---------------------------------------------------------------- do que trata


@dataclass(frozen=True)
class Leitura:
    sinais: tuple[str, ...] = ()
    grupos: tuple[str, ...] = ()
    prazos: tuple[Prazo, ...] = ()
    quando: str = ""  # da audiência ou perícia: AAAA-MM-DD ou AAAA-MM-DDTHH:MM
    confira: tuple[str, ...] = ()  # só em citação ou fora do dispositivo
    trecho: str = ""  # a frase que manda, como o juiz escreveu: é o que se mostra na lista (R-465)

    @property
    def rotulo(self) -> str:
        partes = []
        if dentro := [p for p in self.prazos if not p.fora]:
            partes.append(_falar(dentro))
        elif self.prazos:
            partes.append(f"{_falar(self.prazos)} (fora do dispositivo)")
        for s in self.sinais:
            tem_data = self.quando and s.startswith("audiência") and "cancelada" not in s
            partes.append(f"{s} em {dizer_quando(self.quando)}" if tem_data else s)
        if self.confira:
            onde = "só em citação ou fora do dispositivo"
            partes.append(f"a conferir: {onde} ({', '.join(self.confira)})")
        return ", ".join(partes) or SO_ANDAMENTO

    @property
    def grupo(self) -> str:
        if self.prazos:
            return COM_PRAZO
        if self.grupos:
            return self.grupos[0]
        return A_CONFERIR if self.confira else SO_ANDAMENTO


def _falar(prazos: Any) -> str:
    if all(p.recado for p in prazos):
        return "traz recado ao sistema, que não é do juiz"
    prazos = [p for p in prazos if not p.recado]
    com = [p.rotulo for p in prazos if p.dias is not None][:2]
    frase = f"fala em {' e em '.join(com)}" if com else ""
    if any(p.dias is None for p in prazos):
        frase = f"{frase}, e em prazo legal" if frase else "fala em prazo legal, sem número"
    return frase


def dizer_quando(quando: str) -> str:
    dia, _, hora = quando.partition("T")
    return f"{date.fromisoformat(dia):%d/%m/%Y}" + (f" às {_hora(hora)}" if hora else "")


def _hora(hora: str) -> str:
    h, m = hora.split(":")
    return f"{int(h)}h{m if m != '00' else ''}"


def _acha(r: Regra, frase: str) -> bool:
    return bool(r.padrao.search(frase)) and not (r.exceto and r.exceto.search(frase))


def _sinais(regras: Regras, partes: list[str], antes: list[str], julga: bool) -> list[Any]:
    """(regra, frase) de cada sinal, na ordem das regras. O genérico cede ao específico do grupo."""
    r: list[tuple[Regra, str]] = []
    junto, junto_antes = "\n".join(partes), "\n".join(antes)
    # as genéricas por último: `r` já diz se alguma específica bateu
    for x in sorted(regras.lista, key=lambda x: x.so_se_nada):
        if (x.julga and not julga) or (x.so_se_nada and r):
            continue
        achou = None
        if x.padrao.search(junto):  # barato primeiro: a frase só quando o texto todo bate
            achou = next((f for f in partes if _acha(x, f)), None)
        if achou is None and x.fora and x.fora.search(junto_antes):
            achou = next((f for f in antes if x.fora.search(f) and _acha(x, f)), None)
        if achou is None or (x.nome == x.grupo and any(y.grupo == x.grupo for y, _ in r)):
            continue
        r.append((x, achou))
    return r


@lru_cache(maxsize=4096)
def ler(teor: str, regras: Regras = PADRAO) -> Leitura:
    _, corpo = separar_topo(teor or "")
    corpo = _aparar(corpo)
    inteiro = sem_acento(corpo)
    limpo = sem_acento(_sem_citacao(corpo))
    antes, decide, marca = _recortar(limpo, regras)
    # despacho, certidão, edital: não julgam, só citam o que foi julgado
    julga = not regras.tipo.search(inteiro[:600])
    partes, partes_antes = list(frases(decide)), list(frases(antes))
    achados = _sinais(regras, partes, partes_antes, julga)

    prazos = _prazos(decide, regras.legal)
    dentro = {p.chave for p in prazos}
    for x, f in achados:
        if x.dias and not any(p.dias for p in prazos):
            regime = "corridos" if x.corridos else "uteis"
            prazos.insert(0, Prazo(x.dias, regime=regime, casa=x.nome, trecho=f[:200]))
    if limpo != decide or limpo != inteiro:
        # intimação que abre com o prazo e depois cola a decisão, ou decisão toda entre aspas
        prazos += [p for p in _prazos(inteiro, regras.legal, True) if p.chave not in dentro]
    confira: tuple[str, ...] = ()
    if prazos:
        achados = [(x, f) for x, f in achados if not x.so_se_nada]
    vago = not prazos and all(x.so_se_nada for x, _ in achados)
    if vago and (not julga or marca or limpo != inteiro or antes):
        tudo = [x for x, _ in _sinais(regras, list(frases(inteiro)), [], True)]
        confira = tuple(x.nome for x in tudo[:MAX_SINAIS] if not (achados and x.so_se_nada))
    if vago and not confira and (m := _PRAZO.search(antes.lower())):
        confira = (m[0],)  # um número de dias que não parece ordem: a pessoa olha
    quando = next((q for x, f in achados if x.com_data and (q := _quando(f))), "")
    dos_prazos, dos_sinais = [p.trecho for p in prazos if not p.recado], [f for _, f in achados]
    manda = dos_prazos + dos_sinais
    if quando:
        manda = [f for x, f in achados if x.com_data and _quando(f)] + manda
    elif any(x.julga for x, _ in achados):  # o julgado diz mais do que o prazo de quem recorrer
        manda = [f for x, f in achados if x.julga] + manda
    return Leitura(
        sinais=tuple(x.nome for x, _ in achados[:MAX_SINAIS]),
        grupos=tuple(dict.fromkeys(x.grupo for x, _ in achados)),
        prazos=tuple(prazos[:MAX_PRAZOS]),
        quando=quando,
        confira=confira,
        trecho=_como_esta(corpo, inteiro, manda[0]) if manda else _aparado(corpo),
    )


TRECHO = 220


# onde acaba o cabeçalho do tribunal e começa o ato
_ATO = re.compile(
    r".*\b(?:DESPACHO|DECISÃO|DECISAO|SENTENÇA|SENTENCA|ATO ORDINATÓRIO|ATO ORDINATORIO|ACÓRDÃO"
    r"|ACORDAO|CERTIDÃO|CERTIDAO|INTIMAÇÃO|INTIMACAO|Vistos)\b[\s.:,–-]*(?=.{30})",
    re.S,
)


def _aparado(texto: str) -> str:
    """A frase sem o cabeçalho e sem palavra cortada: é o que diz do que se trata."""
    t = " ".join(texto.split())
    t = _ATO.sub("", t[: TRECHO * 4]) + t[TRECHO * 4 :]
    return t if len(t) <= TRECHO else t[: TRECHO - 1].rsplit(" ", 1)[0] + "…"


def _como_esta(corpo: str, sem: str, frase: str) -> str:
    """A frase achada no texto sem acento, devolvida como o tribunal escreveu."""
    palavras = frase.split()
    m = re.search(r"\s+".join(map(re.escape, palavras[:12])), sem) if palavras else None
    # sem acento, cada letra continua no lugar: só quando o texto não encolheu
    if not m or len(sem) != len(corpo):
        return _aparado(frase)
    de = m.start()
    if de and corpo[de - 1].isalnum():  # o trecho começou no meio de uma palavra
        de = corpo.find(" ", de) + 1 or de
    ate = de + len(frase)
    while ate < len(corpo) and corpo[ate].isalnum():
        ate += 1
    return _aparado(corpo[de:ate])


_MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro"
_MES = {m: i for i, m in enumerate(_MESES.split(), 1)}
_DIA = re.compile(
    r"(?<![\d./-])(\d{1,2})(?:[/.-](\d{1,2})[/.-](\d{4}|\d{2})(?![./-]?\d)"
    rf"|o? de ({'|'.join(_MES)}) de (\d{{4}}))"
)
_HORA = re.compile(
    r"\b(?:as|a partir das)\s*(\d{1,2})\s*(?:(?:h|:|horas e )\s*(\d{2})|h|horas)"
    r"|^[\s,;-]*(\d{1,2})\s*[:h]\s*(\d{2})\b"  # "09/02/2027 10:00", sem o "às"
)


def _quando(frase: str) -> str:
    """Data e hora da audiência, só se a frase trouxer uma data (ou uma só depois de "para")."""
    f = frase.lower()
    datas = list(_DIA.finditer(f))
    if len(datas) > 1:
        datas = [d for d in datas if re.search(r"\bpara\b.{0,20}$", f[: d.start()])]
    if len(datas) != 1:
        return ""
    d = datas[0]
    ano = int(d[3] or d[5])
    try:
        dia = date(ano + 2000 * (ano < 100), int(d[2]) if d[2] else _MES[d[4]], int(d[1]))
    except ValueError:
        return ""
    h = _HORA.search(f[d.end() :])
    hora, minuto = (int(h[1] or h[3]), int(h[2] or h[4] or 0)) if h else (99, 0)
    if hora > 23 or minuto > 59:
        return dia.isoformat()
    return f"{dia.isoformat()}T{hora:02d}:{minuto:02d}"


def contar_grupos(leituras: list[str], ordem: list[str]) -> list[tuple[str, int]]:
    """Quantas de cada tipo, do que costuma ter pressa ao que costuma não ter."""
    contas = Counter(leituras)
    return [(g, contas[g]) for g in ordem if contas[g]]


# ---------------------------------------------------------------- as regras do escritório


def _exigir_papel(ator: Ator) -> None:
    if ator.papel not in PAPEIS:
        raise SemPermissao(
            "Quem muda as regras da triagem é a controladoria ou um sócio.",
            "Peça a um deles.",
            regra="R-203",
        )
    exigir_decisao(ator)


CHAVES = ("marcas", "nao_julgam", "ultimas_letras", "prazo_legal", "regras")
DA_REGRA = {
    "grupo",
    "padrao",
    "exceto",
    "fora",
    "julga",
    "com_data",
    "so_se_nada",
    "dias",
    "corridos",
}


def _aplicar(dados: dict[str, Any], mudar: dict[str, Any]) -> dict[str, Any]:
    if sobra := set(mudar) - set(CHAVES):
        raise Invalido(f"Não conheço: {', '.join(sorted(sobra))}.", f"Use: {', '.join(CHAVES)}.")
    novo = json.loads(json.dumps(dados))
    novo.pop("novidade", None)
    for chave in ("marcas", "nao_julgam"):
        if chave in mudar:
            lista = mudar[chave]
            if not isinstance(lista, list) or not all(isinstance(x, str) and x for x in lista):
                raise Invalido(f"`{chave}` é uma lista de textos.")
            novo[chave] = lista[:MAX_REGRAS]
    if "ultimas_letras" in mudar:
        n = mudar["ultimas_letras"]
        if isinstance(n, bool) or not isinstance(n, int) or not 500 <= n <= MAX_LETRAS:
            raise Invalido(f"`ultimas_letras` vai de 500 a {MAX_LETRAS}.")
        novo["ultimas_letras"] = n
    if "prazo_legal" in mudar:
        novo["prazo_legal"] = _conferida("prazo_legal", mudar["prazo_legal"], novo["prazo_legal"])
    regras = mudar.get("regras", {})
    if not isinstance(regras, dict):
        raise Invalido("`regras` é {nome: {padrao, exceto…}}; null tira a regra.")
    por_nome = {x["nome"]: x for x in novo["regras"]}
    novas = []
    for nome, x in regras.items():
        nome = " ".join(nome.split())[:60]
        if x is None:
            if nome not in por_nome:
                raise Invalido(f"Não há regra chamada “{nome}”.")
            del por_nome[nome]
        elif nome in por_nome:
            por_nome[nome] = {"nome": nome, **_conferida(nome, x, por_nome[nome])}
        else:
            novas.append({"nome": nome, **_conferida(nome, x, {})})
    # a do escritório vem antes: é mais específica que a do padrão
    novo["regras"] = [*novas, *por_nome.values()]
    if len(novo["regras"]) > MAX_REGRAS:
        raise Invalido(f"São no máximo {MAX_REGRAS} regras.")
    for x in novo["marcas"]:
        _testar("marcas", x)
    return novo


def _conferida(nome: str, x: Any, antiga: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(x, dict) or (set(x) - DA_REGRA):
        raise Invalido(f"“{nome}”: use só {', '.join(sorted(DA_REGRA))}.")
    r = {k: v for k, v in {**antiga, **x}.items() if v not in (None, "", False)}
    for campo in ("padrao", "exceto", "fora"):
        if campo in r:
            _testar(nome, r[campo])
    if "padrao" not in r:
        raise Invalido(f"“{nome}”: falta o `padrao`.")
    dias = r.get("dias")
    if dias is not None and (isinstance(dias, bool) or not isinstance(dias, int) or dias > 365):
        raise Invalido(f"“{nome}”: `dias` é um número de 1 a 365.")
    if not isinstance(r.get("grupo", ""), str):
        raise Invalido(f"“{nome}”: `grupo` é um nome.")
    return r


def _testar(nome: str, padrao: Any) -> None:
    if not isinstance(padrao, str) or len(padrao) > MAX_PADRAO:
        raise Invalido(f"“{nome}”: o padrão é um texto de até {MAX_PADRAO} letras.")
    try:
        expressao = compilar(sem_acento(padrao))
    except re2.error as erro:
        raise Invalido(
            f"“{nome}”: padrão inválido ({erro}).",
            "Use a sintaxe do RE2; no lugar de lookbehind, use `exceto`.",
        ) from None
    if expressao.search(""):
        raise Invalido(f"“{nome}”: este padrão pega qualquer texto.")


def ver(banco: Path, ator: Ator) -> dict[str, Any]:
    _exigir_papel(ator)
    with db.leitura(banco) as con:
        casa = _da_casa(con)
        r = {"regras": ativas(con).dados, **_situacao(con, casa)}
        if casa:
            r["voltar"] = _comparar(con, ator, ativas(con), PADRAO)
        return r


def _situacao(con: sqlite3.Connection, casa: sqlite3.Row | None) -> dict[str, Any]:
    if not casa:
        return {"da_casa": False, "padrao": PADRAO.dados["versao"], "mudou_o_padrao": False}
    quem = con.execute("SELECT nome FROM pessoa WHERE id = ?", (casa["criada_por"],)).fetchone()
    return {
        "da_casa": True,
        "padrao": PADRAO.dados["versao"],
        "por": quem["nome"],
        "em": casa["criada_em"],
        "mudou_o_padrao": casa["base"] != PADRAO.dados["versao"],
        "novidade": PADRAO.dados["novidade"],
    }


def mudar_leitura(
    banco: Path, ator: Ator, mudar: dict[str, Any] | str, confirmar: bool = False
) -> dict[str, Any]:
    """Sem `confirmar`, só compara. Em vez do que muda, "padrao" volta ao da versão e "manter" diz
    que a pessoa viu a novidade do padrão e fica com as da casa."""
    _exigir_papel(ator)
    with db.transacao(banco) as con:
        casa, atual = _da_casa(con), ativas(con)
        volta = mudar == "padrao"
        if mudar == "manter":
            if not casa:
                raise Conflito("O escritório já usa as regras do padrão.")
            con.execute(
                "UPDATE triagem SET base = ? WHERE versao = ?",
                (PADRAO.dados["versao"], casa["versao"]),
            )
            caderno.evento(con, ator, "manteve as regras da triagem", None)
            return {"mensagem": "Ficam as regras do escritório."}
        if volta and not casa:
            raise Conflito("O escritório já usa as regras do padrão.")
        if not volta and (not mudar or not isinstance(mudar, dict)):
            raise Invalido(
                "Diga em `leitura` o que muda.",
                "Pode ser também 'ver', 'padrao' ou 'manter'.",
            )
        nova = PADRAO if volta else montar(_texto(_aplicar(atual.dados, mudar)))
        r = {"volta": volta, "confirmado": confirmar, **_comparar(con, ator, atual, nova)}
        if not confirmar:
            return r
        con.execute("UPDATE triagem SET ativa = 0")
        if not volta:
            con.execute(
                "INSERT INTO triagem (regras_json, base, criada_por, criada_em, ativa) "
                "VALUES (?, ?, ?, ?, 1)",
                (
                    _texto(nova.dados),
                    casa["base"] if casa else PADRAO.dados["versao"],
                    ator.pessoa_id,
                    agora(),
                ),
            )
        acao = "voltou à triagem padrão" if volta else "mudou as regras da triagem"
        caderno.evento(con, ator, acao, None, None, None if volta else {"mudar": mudar})
        return r


def _texto(dados: dict[str, Any]) -> str:
    return json.dumps(dados, ensure_ascii=False, sort_keys=True)


def _comparar(con: sqlite3.Connection, ator: Ator, atual: Regras, nova: Regras) -> dict[str, Any]:
    """Nas publicações recentes que a pessoa vê, o que cada uma diria. Nada muda."""
    clausula, p = clausula_visivel(ator)
    linhas = con.execute(
        "SELECT json_extract(n.campos_json, '$.teor') AS teor, "
        "json_extract(n.campos_json, '$.data') AS data, c.titulo AS caso "
        "FROM nota n LEFT JOIN nota c ON c.id = n.caso_id WHERE n.tipo = 'publicacao' "
        f"AND json_extract(n.campos_json, '$.data') >= :desde AND {clausula} "
        "ORDER BY data DESC LIMIT :n",
        {
            **p,
            "desde": (hoje() - timedelta(days=DIAS_DO_ENSAIO)).isoformat(),
            "n": MAX_ENSAIO,
        },
    ).fetchall()
    mudam, perdem = [], 0
    for x in linhas:
        a, b = ler(x["teor"], atual), ler(x["teor"], nova)
        if a.rotulo == b.rotulo:
            continue
        perde = a.grupo != SO_ANDAMENTO and b.grupo == SO_ANDAMENTO
        perde = perde or (a.grupo == COM_PRAZO and b.grupo != COM_PRAZO)
        perdem += perde
        trecho = " ".join(separar_topo(x["teor"])[1].split())[-160:]
        mudam.append(
            {
                "data": x["data"],
                "caso": x["caso"],
                "hoje": a.rotulo,
                "ficaria": b.rotulo,
                "perde": perde,
                "trecho": trecho,
            }
        )
    mudam.sort(key=lambda m: not m["perde"])
    return {"olhadas": len(linhas), "mudam": len(mudam), "perdem": perdem, "exemplos": mudam[:12]}


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """O padrão melhorou e a casa usa as próprias regras: avisa, sem mexer nelas."""
    casa = _da_casa(con)
    if ator.papel not in PAPEIS or not casa or casa["base"] == PADRAO.dados["versao"]:
        return []
    return [
        f"A triagem padrão do Prumo mudou: {PADRAO.dados['novidade']} As regras do escritório "
        "continuam valendo. Compare em `fluxos`, leitura 'ver', e decida: 'padrao' ou 'manter'."
    ]
