"""O que o diário conta sem IA: processos, áreas, prováveis clientes e tipo de publicação.

Tudo aqui é palpite por expressão regular, para começar arrumado (R-188, R-189). Quem confirma o
cliente é a pessoa; data de prazo nunca sai daqui.
"""

import re
import sqlite3
from collections import Counter, defaultdict
from functools import lru_cache
from typing import Any

from pauta.diario_leitor import limpar, numero_do_item, oabs_do_item, sem_acento
from pauta.erros import Invalido
from pauta.pessoas import normalizar
from pauta.relogio import agora

MAX_PERGUNTAS = 12
MAX_LETRAS = 20_000  # do teor: o que decide está no começo ou no fim

# ---------------------------------------------------------------- áreas

AREAS = [
    (area, re.compile(padrao, re.I))
    for area, padrao in (
        ("Trabalhista", r"\bTRT|\bTST\b|vara do trabalho|trabalhista"),
        ("Previdenciário", r"previdenc|\bINSS\b|seguro social|aposentadoria|auxilio.doenca"),
        ("Tributário", r"execucao fiscal|tributari|execucoes fiscais"),
        ("Criminal", r"crimina|\bjuri\b|acao penal|execucao penal|inquerito|habeas"),
        ("Família e sucessões", r"famil|sucess|divorcio|alimentos|inventario|arrolamento|guarda"),
        ("Empresarial", r"falencia|recuperacao judicial|empresaria"),
        ("Fazenda Pública", r"fazenda publica|mandado de seguranca|municipio de|estado d[oe] "),
        ("Cível", r"civel|civil|juizado|consumidor|monitoria|execucao de titulo"),
    )
]


def area(*textos: str | None) -> str:
    junto = sem_acento(" ".join(filter(None, textos)))
    return next((nome for nome, p in AREAS if p.search(junto)), "")


# ---------------------------------------------------------------- que publicação é esta

SINAIS = [
    (nome, re.compile(padrao))
    for nome, padrao in (
        (
            "audiência ou perícia",
            r"(?:audiencia|pericia)[^.]{0,90}(?:design|marcad|agendad|dia \d)",
        ),
        ("acórdão", r"\bacordam\b|\bacordao\b|(?:negar|dar)(?:am)?[- ][^.]{0,20}provimento"),
        ("sentença", r"\bjulgo\b|\bsentenca\b[^.]{0,40}proced|extingo o processo|\bhomologo\b"),
        ("pagamento", r"\balvara\b|\brpv\b|precatorio"),
        ("decisão", r"\b(?:in)?defiro\b|tutela de urgencia|concedo"),
        (
            "fim do processo",
            r"arquivem|arquivamento|transit(?:o|ou|ada) em julgado|baixa definitiva",
        ),
    )
]
_PRAZO = re.compile(r"\b(\d{1,3})\s*(?:\([^)]{1,30}\)\s*)?(dias|horas)\b")
SO_ANDAMENTO = "só andamento"


@lru_cache(maxsize=4096)
def sinal(teor: str) -> str:
    """Do que parece tratar, em poucas palavras. Ajuda a escolher por onde começar, e só."""
    t = sem_acento(teor[:MAX_LETRAS]).lower()
    ditos = [nome for nome, p in SINAIS if p.search(t)][:1]
    if x := _PRAZO.search(t):
        ditos.insert(0, f"fala em {int(x[1])} {x[2]}")
    return ", ".join(ditos) or SO_ANDAMENTO


def grupo(teor: str) -> str:
    s = sinal(teor)
    return "com prazo no texto" if s.startswith("fala em") else s


ORDEM = ["com prazo no texto", *(nome for nome, _ in SINAIS), SO_ANDAMENTO]


def separar(teores: list[str]) -> list[tuple[str, int]]:
    """Quantas de cada tipo, do que costuma ter pressa ao que costuma não ter."""
    contas = Counter(grupo(t or "") for t in teores)
    return [(g, contas[g]) for g in ORDEM if contas[g]]


def pressa(teor: str) -> int:
    return ORDEM.index(grupo(teor or ""))


# ---------------------------------------------------------------- de que lado estamos

_ATIVO = "AUTOR|AUTORA|EXEQUENTE|REQUERENTE|RECLAMANTE|IMPETRANTE|EMBARGANTE|APELANTE|AGRAVANTE"
_ATIVO += "|RECORRENTE|POLO ATIVO"
_PASSIVO = "REU|RE|EXECUTAD[OA]|REQUERID[OA]|RECLAMAD[OA]|IMPETRAD[OA]|EMBARGAD[OA]|APELAD[OA]"
_PASSIVO += "|AGRAVAD[OA]|RECORRID[OA]|POLO PASSIVO"
_LADO = rf"(?:(?P<a>{_ATIVO})|(?P<p>{_PASSIVO}))S?"
_ADVOGADO = r"ADVOGAD[OA]S?(?:\(A?S?\))?"
# "ADVOGADO do(a) AUTOR: FULANO - RN2002"
_ADV_DO = re.compile(rf"\b{_ADVOGADO}\s+D[OA]S?(?:\(A?S?\))?\s+{_LADO}\b")
# "AUTOR: MARIA ADVOGADO(A): FULANO (OAB RN002002)"
_PARTE = re.compile(rf"\b{_LADO}(?:\(A?S?\))?\s*:")
_ADV = re.compile(r"\bADV(?:OGAD[OA]S?|S|OGS)?\b")


def _nossa_oab(oab: str) -> re.Pattern[str]:
    uf, numero = oab.split()
    n = r"\.?".join(numero)
    return re.compile(rf"\b(?:{uf}\W{{0,3}}0*{n}|0*{n}\W{{0,3}}{uf})\b")


def _lado_no_texto(texto: str, oabs: list[str]) -> str | None:
    """'A' ou 'P', só se tudo que o texto diz sobre as nossas OABs aponta para o mesmo lado."""
    t = " ".join(sem_acento(texto).upper().split())
    if len(t) > 2 * MAX_LETRAS:
        t = f"{t[:MAX_LETRAS]} … {t[-MAX_LETRAS:]}"
    lados = set()
    for oab in oabs:
        for nos in _nossa_oab(oab).finditer(t):
            antes = t[: nos.start()][-1500:]
            do = list(_ADV_DO.finditer(antes))
            if do and not _PARTE.search(re.sub(r"\S+\s*:$", "", antes[do[-1].end() + 1 :])):
                lados.add("A" if do[-1]["a"] else "P")
                continue
            partes = [p for p in _PARTE.finditer(antes)]
            if not partes or not _ADV.search(antes, partes[-1].end()):
                continue
            # "Apelante: A - Apelado: B - Advs: …" lista todos juntos: não diz de quem é cada um
            if len(partes) > 1 and not _ADV.search(antes, partes[-2].end(), partes[-1].start()):
                continue
            lados.add("A" if partes[-1]["a"] else "P")
    return lados.pop() if len(lados) == 1 else None


def provavel_cliente(item: dict[str, Any], partes: dict[str, str], equipe: set[str]) -> str | None:
    lado = _lado_no_texto(limpar(item.get("texto")), sorted(set(oabs_do_item(item)) & equipe))
    dele = [n for n, polo in partes.items() if polo.upper()[:1] == lado] if lado else []
    return dele[0] if len(dele) == 1 else None


# ---------------------------------------------------------------- guardar o que se achou


def ler_processo(item: dict[str, Any], equipe: set[str], segredo: bool) -> dict[str, Any]:
    digitos = numero_do_item(item)
    numero = str(item.get("numeroprocessocommascara") or "").strip()
    if len(digitos) == 20:
        d = digitos
        numero = f"{d[:7]}-{d[7:9]}.{d[9:13]}.{d[13]}.{d[14:16]}.{d[16:]}"
    partes = {
        str(x.get("nome") or "").strip(): str(x.get("polo") or "").strip()
        for x in item.get("destinatarios") or []
    }
    partes.pop("", None)
    advogados = set(oabs_do_item(item))
    # um só destinatário e só advogados nossos: a parte é o cliente. Fora disso, quem diz é a pessoa
    certo = len(partes) == 1 and advogados and advogados <= equipe
    return {
        "numero": numero,
        "tribunal": str(item.get("siglaTribunal") or "").strip(),
        "orgao": str(item.get("nomeOrgao") or "").strip(),
        "classe": str(item.get("nomeClasse") or "").strip(),
        "partes": "; ".join(f"{n} ({p})" if p else n for n, p in list(partes.items())[:10]),
        "cliente": next(iter(partes)) if certo else None,
        "provavel": None if certo else provavel_cliente(item, partes, equipe),
        "sigiloso": int(segredo),
    }


def anotar(con: sqlite3.Connection, p: dict[str, Any]) -> None:
    if not p["numero"]:
        return
    con.execute(
        "INSERT INTO processo_achado (numero, tribunal, orgao, classe, partes, cliente, provavel, "
        "oab, sigiloso, primeira, ultima, publicacoes) VALUES (:numero, :tribunal, :orgao, "
        ":classe, :partes, :cliente, :provavel, :oab, :sigiloso, :dia, :dia, 1) "
        "ON CONFLICT (numero) DO UPDATE SET "
        "orgao = CASE WHEN :dia > ultima THEN :orgao ELSE orgao END, "
        "oab = CASE WHEN :dia > ultima THEN :oab ELSE oab END, "
        "partes = CASE WHEN length(:partes) > length(partes) THEN :partes ELSE partes END, "
        "cliente = coalesce(cliente, :cliente), provavel = coalesce(provavel, :provavel), "
        "sigiloso = max(sigiloso, :sigiloso), primeira = min(primeira, :dia), "
        "ultima = max(ultima, :dia), publicacoes = publicacoes + 1",
        p,
    )


# ---------------------------------------------------------------- quem é o cliente


def nomes_de(partes: str | None) -> list[str]:
    return [re.sub(r" \(\w{1,3}\)$", "", x) for x in (partes or "").split("; ") if x]


def resolver(con: sqlite3.Connection, desde: str) -> list[dict[str, Any]]:
    """Cada processo achado, com o cliente certo, o provável ou nenhum, e por quê."""
    dito = {x["nome"]: x["cliente"] for x in con.execute("SELECT nome, cliente FROM parte_dita")}
    linhas = [
        dict(x)
        for x in con.execute(
            "SELECT * FROM processo_achado WHERE ultima >= ? ORDER BY ultima DESC", (desde,)
        )
    ]
    certos = {normalizar(x["cliente"]) for x in linhas if x["cliente"]}
    certos |= {n for n, sim in dito.items() if sim}
    for x in linhas:
        nomes = nomes_de(x["partes"])
        sao = [n for n in nomes if dito.get(normalizar(n)) == 1]
        podem = [n for n in nomes if dito.get(normalizar(n)) != 0]
        achado, porque = None, ""
        if sao:
            x["cliente"] = sao[0]
        elif x["cliente"] and dito.get(normalizar(x["cliente"])) == 0:
            x["cliente"] = None  # a pessoa disse que é a parte contrária
        elif not x["cliente"] and len(nomes) > 1 and len(podem) == 1:
            x["cliente"] = podem[0]  # tirando a parte contrária, só sobrou uma
        if not x["cliente"]:
            conhecidos = [n for n in podem if normalizar(n) in certos]
            if x["provavel"] in podem:
                achado, porque = x["provavel"], "a sua OAB aparece como advogado desta parte"
            elif len(conhecidos) == 1:
                achado, porque = conhecidos[0], "já é seu cliente em outro processo"
        x["provavel"], x["porque"] = achado, porque
        x["area"] = area(x["tribunal"], x["orgao"], x["classe"], x["partes"])
    return linhas


def perguntas(linhas: list[dict[str, Any]]) -> dict[str, Any]:
    """Poucas perguntas que resolvem muitos processos: por nome, do que mais se repete."""
    provaveis: dict[str, dict[str, Any]] = {}
    for x in linhas:
        if not x["cliente"] and x["provavel"]:
            p = provaveis.setdefault(x["provavel"], {"porque": x["porque"], "processos": 0})
            p["processos"] += 1
    faltam = {x["numero"]: x for x in linhas if not x["cliente"] and not x["provavel"]}
    de_quem: dict[str, set[str]] = defaultdict(set)
    for x in faltam.values():
        for n in nomes_de(x["partes"]):
            de_quem[n].add(x["numero"])
    abertos, quem = set(faltam), []
    while len(quem) < MAX_PERGUNTAS and abertos:
        nome = max(de_quem, key=lambda n: (len(de_quem[n] & abertos), n), default=None)
        if not nome or not (dele := de_quem[nome] & abertos):
            break
        outros = Counter(n for i in dele for n in nomes_de(faltam[i]["partes"]) if n != nome)
        quem.append({"nome": nome, "processos": len(dele), "contra": [n for n in outros][:3]})
        abertos -= dele
    return {
        "provaveis": sorted(
            ({"nome": n, **p} for n, p in provaveis.items()), key=lambda p: -p["processos"]
        ),
        "quem": quem,
        "sem_resposta": len(faltam),
        "sem_partes": sum(1 for x in faltam.values() if not x["partes"]),
        "areas": Counter(x["area"] or "sem área clara" for x in linhas).most_common(),
    }


def responder(
    con: sqlite3.Connection, pessoa_id: str, desde: str, respostas: dict[str, Any]
) -> None:
    """Guarda o que a pessoa disse de cada nome. Vale para todos os processos em que ele aparece."""
    sobra = set(respostas) - {"clientes", "contrarias", "provaveis"}
    if sobra:
        raise Invalido(
            f"Não conheço: {', '.join(sorted(sobra))}.",
            "Em `ajustes`: clientes [nomes], contrarias [nomes], provaveis true.",
        )
    linhas = resolver(con, desde)
    existem = {normalizar(n) for x in linhas for n in nomes_de(x["partes"])}
    ditos: dict[str, int] = {}
    if respostas.get("provaveis") is True:
        ditos |= {
            normalizar(x["provavel"]): 1 for x in linhas if not x["cliente"] and x["provavel"]
        }
    for chave, valor in (("clientes", 1), ("contrarias", 0)):
        nomes = respostas.get(chave) or []
        if not isinstance(nomes, list) or not all(isinstance(n, str) for n in nomes):
            raise Invalido(f"`{chave}` é uma lista de nomes.")
        for n in nomes:
            if normalizar(n) not in existem:
                raise Invalido(
                    f"Não achei “{n}” nas publicações.",
                    "Copie o nome como veio em `processos_do_diario`.",
                )
            ditos[normalizar(n)] = valor
    con.executemany(
        "INSERT INTO parte_dita VALUES (?, ?, ?, ?) ON CONFLICT (nome) DO UPDATE SET "
        "cliente = excluded.cliente, dita_por = excluded.dita_por, dita_em = excluded.dita_em",
        [(n, v, pessoa_id, agora()) for n, v in ditos.items()],
    )
