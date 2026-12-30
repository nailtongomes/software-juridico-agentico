"""O que o diário conta sem IA: processos, áreas e prováveis clientes.

Tudo aqui é palpite por expressão regular, para começar arrumado (R-188). Quem confirma o cliente
é a pessoa. Do que trata cada publicação: `triagem`.
"""

import re
import sqlite3
from collections import Counter, defaultdict
from typing import Any

from prumo import partes as nomes
from prumo import pessoas
from prumo.diario_leitor import limpar, numero_do_item, oabs_do_item, sem_acento
from prumo.erros import Invalido
from prumo.pessoas import normalizar
from prumo.relogio import agora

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
# parte que não é um dos dois lados: "TERCEIRO INTERESSADO: …"
_OUTRA = re.compile(
    r"\b(?:TERCEIR[OA]S?(?: INTERESSAD[OA]S?)?|INTERESSAD[OA]S?|LITISCONSORTES?|ASSISTENTES?|"
    r"PERIT[OA]S?|VITIMAS?|CUSTOS LEGIS|FISCAL DA LEI)(?:\(A?S?\))?\s*:"
)
_ADV = re.compile(r"\bADV(?:OGAD[OA]S?|S|OGS)?\b")


def _nossa_oab(oab: str) -> re.Pattern[str]:
    uf, numero = oab.split()
    n = r"\.?".join(numero)
    return re.compile(rf"\b(?:{uf}\W{{0,3}}0*{n}|0*{n}\W{{0,3}}{uf})\b")


def _lado_no_texto(texto: str, oabs: list[str]) -> tuple[str, str] | None:
    """'A' ou 'P', e como o texto chama a parte: só se tudo o que ele diz das nossas OABs aponta
    para o mesmo lado."""
    t = " ".join(sem_acento(texto).upper().split())
    if len(t) > 2 * MAX_LETRAS:
        t = f"{t[:MAX_LETRAS]} … {t[-MAX_LETRAS:]}"
    lados, chamada = set(), ""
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
            if _OUTRA.search(antes, partes[-1].end()):
                continue
            lados.add("A" if partes[-1]["a"] else "P")
            chamada = antes[partes[-1].end() : _ADV.search(antes, partes[-1].end()).start()]
    return (lados.pop(), chamada) if len(lados) == 1 else None


def provavel_cliente(item: dict[str, Any], partes: dict[str, str], equipe: set[str]) -> str | None:
    achou = _lado_no_texto(limpar(item.get("texto")), sorted(set(oabs_do_item(item)) & equipe))
    if not achou:
        return None
    lado, chamada = achou
    dele = [n for n, polo in partes.items() if polo.upper()[:1] == lado]
    if len(dele) != 1 or nomes.orgao_que_advoga(dele[0]):
        return None
    # o texto dá nome à parte, e não é o deste destinatário: a ligação não é certa
    dito, nome = (set(re.findall(r"\w{3,}", normalizar(x))) for x in (chamada, dele[0]))
    return None if dito and not dito & nome else dele[0]


# ---------------------------------------------------------------- guardar o que se achou


def _advogados(item: dict[str, Any]) -> set[str]:
    r = set()
    for x in item.get("destinatarioadvogados") or []:
        adv = x.get("advogado") if isinstance(x, dict) else None
        r.add(normalizar(nomes.limpar((adv or {}).get("nome"))))
    return r - {""}


def _tirar_advogados(partes: dict[str, str], advogados: set[str]) -> None:
    """O diário às vezes lista o advogado como destinatário. Quem advoga em causa própria fica: do
    lado dele não há outra parte, e do outro lado há."""
    for nome in [n for n in partes if normalizar(n) in advogados]:
        gente = [(n, p) for n, p in partes.items() if normalizar(n) not in advogados]
        if any(p == partes[nome] for _, p in gente) or (len(advogados) > 1 and not gente):
            del partes[nome]


def ler_processo(item: dict[str, Any], equipe: set[str], segredo: bool) -> dict[str, Any]:
    digitos = numero_do_item(item)
    numero = str(item.get("numeroprocessocommascara") or "").strip()
    if len(digitos) == 20:
        d = digitos
        numero = f"{d[:7]}-{d[7:9]}.{d[9:13]}.{d[13]}.{d[14:16]}.{d[16:]}"
    partes = {
        nomes.limpar(x.get("nome")): str(x.get("polo") or "").strip()
        for x in item.get("destinatarios") or []
    }
    partes.pop("", None)
    dos_autos = _advogados(item)
    _tirar_advogados(partes, dos_autos)
    advogados = set(oabs_do_item(item))
    # um só destinatário e só advogados nossos: a parte é o cliente. Fora disso, quem diz é a pessoa
    certo = (
        len(partes) == 1
        and bool(advogados)
        and advogados <= equipe
        # o advogado como única parte: causa própria ou erro do diário, e só a pessoa sabe (R-484)
        and not any(normalizar(n) in dos_autos or nomes.orgao_que_advoga(n) for n in partes)
    )
    return {
        "numero": numero,
        "tribunal": str(item.get("siglaTribunal") or "").strip(),
        "orgao": nomes.acertar_caixa(str(item.get("nomeOrgao") or "").strip()),
        "classe": nomes.acertar_caixa(str(item.get("nomeClasse") or "").strip()),
        "partes": nomes.juntar(list(partes.items())[:10]),
        "cliente": next(iter(partes)) if certo else None,
        "provavel": None if certo else provavel_cliente(item, partes, equipe),
        "sigiloso": int(segredo),
    }


def anotar(con: sqlite3.Connection, p: dict[str, Any]) -> None:
    if not p["numero"]:
        return
    # um processo com dois advogados nossos é um só, e os dois ficam nele (R-215)
    ja = con.execute("SELECT oabs FROM processo_achado WHERE numero = ?", (p["numero"],)).fetchone()
    todas = [*(ja["oabs"].split(";") if ja else []), *p.get("oabs", []), p["oab"]]
    p = {**p, "oabs": ";".join(dict.fromkeys(filter(None, todas)))}
    con.execute(
        "INSERT INTO processo_achado (numero, tribunal, orgao, classe, partes, cliente, provavel, "
        "oab, oabs, sigiloso, primeira, ultima, publicacoes) VALUES (:numero, :tribunal, "
        ":orgao, :classe, :partes, :cliente, :provavel, :oab, :oabs, :sigiloso, :dia, :dia, 1) "
        "ON CONFLICT (numero) DO UPDATE SET "
        "orgao = CASE WHEN :dia > ultima THEN :orgao ELSE orgao END, "
        "oab = CASE WHEN :dia > ultima THEN :oab ELSE oab END, "
        "oabs = :oabs, "
        "partes = CASE WHEN length(:partes) > length(partes) THEN :partes ELSE partes END, "
        "cliente = coalesce(cliente, :cliente), provavel = coalesce(provavel, :provavel), "
        "sigiloso = max(sigiloso, :sigiloso), primeira = min(primeira, :dia), "
        "ultima = max(ultima, :dia), publicacoes = publicacoes + 1",
        p,
    )


# ---------------------------------------------------------------- quem é o cliente


CONTRARIA, CLIENTE, ANTIGO, SUBSTABELECIDO, IGNORADO = range(5)  # `parte_dita.cliente`
DE_LADO = {
    ANTIGO: "cliente antigo",
    SUBSTABELECIDO: "substabelecido",
    IGNORADO: "não acompanhar",
}
RESPOSTAS = {
    "clientes": CLIENTE,
    "contrarias": CONTRARIA,
    "antigos": ANTIGO,
    "substabelecidos": SUBSTABELECIDO,
    "ignorar": IGNORADO,
}


def nomes_de(partes: str | None) -> list[str]:
    return [n for n, _ in nomes.separar(partes)]


def _chave(dito: str) -> str:
    """Nome ou número de processo: o que alguém disse vale para um ou para o outro."""
    numero = re.sub(r"\D", "", dito)
    return numero if len(numero) == 20 else normalizar(nomes.limpar(dito))


def resolver(con: sqlite3.Connection, desde: str) -> list[dict[str, Any]]:
    """Cada processo achado, com o cliente certo, o provável ou nenhum, e por quê.

    `de_lado`: por que a pessoa não quer acompanhar, e `foi_cliente`, se foi (R-485). `da_casa`:
    alguém da equipe aparece como parte, e só a pessoa sabe se é causa própria (R-484)."""
    dito = {
        _chave(x["nome"]): x["cliente"] for x in con.execute("SELECT nome, cliente FROM parte_dita")
    }
    equipe = {normalizar(p["nome"]) for p in pessoas.listar(con)}
    linhas = [
        dict(x)
        for x in con.execute(
            "SELECT * FROM processo_achado WHERE ultima >= ? ORDER BY ultima DESC", (desde,)
        )
    ]
    for x in linhas:  # o que foi lido antes da limpeza também sai limpo
        x["partes"] = nomes.juntar(nomes.separar(x["partes"]))
        x["orgao"] = nomes.acertar_caixa(x["orgao"] or "")
        x["classe"] = nomes.acertar_caixa(x["classe"] or "")
        for campo in ("cliente", "provavel"):
            nome = nomes.limpar(x[campo])
            sabe = dito.get(normalizar(nome)) == CLIENTE
            fora = normalizar(nome) in equipe or nomes.orgao_que_advoga(nome)
            x[campo] = nome if nome and (sabe or not fora) else None
    certos = {normalizar(x["cliente"]) for x in linhas if x["cliente"]}
    certos = {n for n in certos if dito.get(n, CLIENTE) == CLIENTE}
    certos |= {n for n, sim in dito.items() if sim == CLIENTE}
    for x in linhas:
        todos = nomes_de(x["partes"])
        podem = [
            n
            for n in todos
            if dito.get(normalizar(n)) == CLIENTE
            or (
                normalizar(n) not in dito
                and normalizar(n) not in equipe
                and not nomes.orgao_que_advoga(n)
            )
        ]
        sao = [n for n in todos if dito.get(normalizar(n)) == CLIENTE]
        x["da_casa"] = [n for n in todos if normalizar(n) in equipe and normalizar(n) not in dito]
        x["de_lado"] = _de_lado(x, todos, dito, bool(sao))
        x["foi_cliente"] = next(
            (n for n in todos if dito.get(normalizar(n)) in (ANTIGO, SUBSTABELECIDO)), None
        )
        achado, porque = None, ""
        contrarias = [n for n in todos if dito.get(normalizar(n)) == CONTRARIA]
        if sao:
            x["cliente"] = sao[0]
        elif x["cliente"] and dito.get(normalizar(x["cliente"]), CLIENTE) != CLIENTE:
            x["cliente"] = None  # a pessoa disse que é a parte contrária, ou que já não é cliente
        elif (
            contrarias
            and not x["cliente"]
            and len(podem) == 1
            and len(todos) == len(contrarias) + 1
        ):
            x["cliente"] = podem[0]  # tirando a parte contrária, só sobrou uma
        if not x["cliente"] and not x["da_casa"]:
            conhecidos = [n for n in podem if normalizar(n) in certos]
            if x["provavel"] in podem:
                achado, porque = x["provavel"], "a sua OAB aparece como advogado desta parte"
            elif len(conhecidos) == 1:
                achado, porque = conhecidos[0], "já é seu cliente em outro processo"
            elif len(podem) == 1 and any(nomes.acusa(n) for n in todos):
                achado, porque = podem[0], "do outro lado está o Ministério Público"
        x["provavel"], x["porque"] = achado, porque
        x["area"] = area(x["tribunal"], x["orgao"], x["classe"], x["partes"])
    return linhas


def _de_lado(x: dict[str, Any], todos: list[str], dito: dict[str, int], tem_cliente: bool) -> str:
    """O número do processo vale mais que o nome; um cliente de hoje no processo, também."""
    do_numero = dito.get(re.sub(r"\D", "", x["numero"] or ""))
    if do_numero is not None:
        return DE_LADO.get(do_numero, "")
    if tem_cliente:
        return ""
    return next((DE_LADO[d] for n in todos if (d := dito.get(normalizar(n))) in DE_LADO), "")


def deixados(con: sqlite3.Connection) -> dict[str, str]:
    """Número → por que não se acompanha. A publicação nova dele chega como as outras, com o aviso
    (R-485): esquecer é pior do que olhar à toa."""
    if not con.execute("SELECT 1 FROM parte_dita WHERE cliente >= ?", (ANTIGO,)).fetchone():
        return {}
    return {re.sub(r"\D", "", x["numero"]): x["de_lado"] for x in resolver(con, "") if x["de_lado"]}


def perguntas(linhas: list[dict[str, Any]]) -> dict[str, Any]:
    """Poucas perguntas que resolvem muitos processos: por nome, do que mais se repete."""
    provaveis: dict[str, dict[str, Any]] = {}
    da_casa: Counter[str] = Counter()
    for x in linhas:
        if x["cliente"]:
            continue
        da_casa.update(x["da_casa"])
        if x["provavel"]:
            p = provaveis.setdefault(x["provavel"], {"porque": x["porque"], "processos": 0})
            p["processos"] += 1
    faltam = {
        x["numero"]: x
        for x in linhas
        if not x["cliente"] and not x["provavel"] and not x["da_casa"]
    }
    de_quem: dict[str, set[str]] = defaultdict(set)
    for x in faltam.values():
        for n in nomes_de(x["partes"]):
            if not nomes.orgao_que_advoga(n):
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
        "da_casa": [{"nome": n, "processos": q} for n, q in da_casa.most_common()],
        "quem": quem,
        "sem_resposta": len(faltam),
        "sem_partes": sum(1 for x in faltam.values() if not x["partes"]),
        "areas": Counter(x["area"] or "sem área clara" for x in linhas).most_common(),
    }


def responder(
    con: sqlite3.Connection, pessoa_id: str, desde: str, respostas: dict[str, Any]
) -> dict[str, Any]:
    """Guarda o que a pessoa disse de cada nome, ou de um processo só. A última resposta vale, e
    `desfazer` volta a perguntar."""
    if sobra := set(respostas) - {*RESPOSTAS, "provaveis", "desfazer"}:
        raise Invalido(
            f"Não conheço: {', '.join(sorted(sobra))}.",
            f"Em `trazer`: {', '.join(RESPOSTAS)}, numeros e desfazer (listas), motivo, "
            "provaveis true.",
        )
    linhas, todas = resolver(con, desde), resolver(con, "")
    existem = {normalizar(n) for x in todas for n in nomes_de(x["partes"])}
    existem |= {re.sub(r"\D", "", x["numero"]) for x in todas}
    ditos: dict[str, int] = {}
    if respostas.get("provaveis") is True:
        ditos |= {
            normalizar(x["provavel"]): CLIENTE
            for x in linhas
            if not x["cliente"] and x["provavel"] and not x["de_lado"]
        }
    volta = [_conhecido(n, existem) for n in lista_de(respostas, "desfazer")]
    for chave, valor in RESPOSTAS.items():
        for n in lista_de(respostas, chave):
            k = _conhecido(n, existem)
            if k.isdigit() and valor in (CLIENTE, CONTRARIA):
                raise Invalido(
                    f"Em `{chave}` vai o nome da parte, e não o número.",
                    "O número serve em antigos, substabelecidos, ignorar e numeros.",
                )
            ditos[k] = valor
    for k in volta:
        for x in con.execute("SELECT nome FROM parte_dita").fetchall():
            if _chave(x["nome"]) == k:
                con.execute("DELETE FROM parte_dita WHERE nome = ?", (x["nome"],))
    con.executemany(
        "INSERT INTO parte_dita VALUES (?, ?, ?, ?) ON CONFLICT (nome) DO UPDATE SET "
        "cliente = excluded.cliente, dita_por = excluded.dita_por, dita_em = excluded.dita_em",
        [(n, v, pessoa_id, agora()) for n, v in ditos.items()],
    )
    return {"ditos": ditos, "volta": volta}


def lista_de(respostas: dict[str, Any], chave: str) -> list[str]:
    nomes_ditos = respostas.get(chave) or []
    if not isinstance(nomes_ditos, list) or not all(isinstance(n, str) for n in nomes_ditos):
        raise Invalido(f"`{chave}` é uma lista de nomes.")
    return nomes_ditos


def _conhecido(dito: str, existem: set[str]) -> str:
    if (k := _chave(dito)) not in existem:
        raise Invalido(
            f"Não achei “{dito}” nas publicações.",
            "Copie o nome ou o número como veio em `diario` com `processos`.",
        )
    return k
