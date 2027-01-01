"""A esteira das publicações: chega classificada, e uma pessoa valida (R-453 a R-458).

Três montes. "É com você": uma leitura só, uma data só, do nosso lado; valida-se em bloco. "Só
ciência": nada a fazer, também em bloco. "Dúvida": o resto, uma a uma, sempre com o porquê. Na
hesitação, é dúvida: errar para lá custa um minuto, e para o outro lado, um prazo.

E a conta do dia: tudo o que o diário trouxe virou trabalho, ciência, repetida ou espera alguém. O
que sobrar sem explicação é alarme.
"""

import json
import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from prumo import achados, caderno, contagem, fluxos, medidas, pessoas, recados, triagem, wiki
from prumo.acesso import Ator, clausula_visivel
from prumo.diario_leitor import sem_acento
from prumo.erros import Conflito
from prumo.relogio import hoje, local

COM_VOCE, CIENCIA, DUVIDA = "com_voce", "ciencia", "duvida"
NOME = {COM_VOCE: "É com você", CIENCIA: "Só ciência", DUVIDA: "Dúvida"}
CLARA = medidas.CLARA
SEM_DIAS = 5  # o texto não diz quantos: o que a lei dá quando ninguém fixou (CPC, art. 218, §3º)
MAX_POR_OK = 20  # mais do que isto por vez, ninguém lê: só aperta (R-455)

# ---------------------------------------------------------------- de quem é o prazo

_ATIVO = re.compile(
    r"\b(?:autora?|autor[ae]s|exequentes?|requerentes?|reclamantes?|impetrantes?|promoventes?|"
    r"demandantes?)\b"
)
_PASSIVO = re.compile(
    # "nada sendo requerido", "requerido pelo autor": é o verbo, e não a parte
    r"\b(?:re|reus?|(?:executad|reclamad|impetrad|promovid|demandad)[oa]s?"
    r"|(?:o|a|os|as|ao|aos|pelo|pela|parte|partes) requerid[oa]s?)\b(?! pel[oa])"
)
_NO_RECURSO = re.compile(
    r"\b(?:apelantes?|agravantes?|recorrentes?|embargantes?|(?:apelad|agravad|recorrid|embargad)"
    r"[oa]s?)\b"
)
_TERCEIRO = re.compile(
    r"\b(?:perit[oa]s?|ministerio publico|parquet|oficial de justica|serventia|cartorio|"
    r"contadoria|a secretaria|terceir[oa]s? interessad[oa]s?|testemunhas?)\b"
)
# "ficam as partes intimadas da sentença": sem número nem ordem, e pode correr prazo de recurso
_INTIMA_DE = re.compile(
    r"\b(?:intim\w+|ciencia|cientes?|cientific\w+|vistas?)\b.{0,80}\b(?:decis(?:ao|oes)|sentenca|acordao|"
    r"despacho|laudo|documentos?|calculos?|contestacao|recurso|embargos|peticao|proposta)\b"
)
_O_QUE = [
    (re.compile(padrao), nome)
    for padrao, nome in (
        (r"contrarraz|contraminuta", "Contrarrazões"),
        (r"\breplica|impugnar? a? ?contestacao", "Réplica"),
        (r"contest", "Contestação"),
        (r"alegacoes finais|razoes finais|memoriais", "Alegações finais"),
        (r"quesito|assistente tecnico", "Quesitos e assistente técnico"),
        (r"\bemend", "Emendar a inicial"),
        (r"especifi\w+.{0,30}provas|provas que pretende", "Especificar provas"),
        (r"laudo", "Manifestar sobre o laudo"),
        (r"calculo", "Manifestar sobre os cálculos"),
        (r"\bpagu?e|\bpagar|pagamento|\bcustas|deposit", "Pagamento"),
        (r"\brecorr|\brecurso|apelacao|agravo", "Recurso"),
        (r"cumpr", "Cumprir a decisão"),
        (r"\bjunt|apresent.{0,40}document|comprov", "Juntar documentos"),
        (r"manifest", "Manifestação"),
    )
]


def _outro_lado(trecho: str, polo: str | None, achada_por: str) -> str:
    """Por que não dá para dizer que o prazo é do nosso cliente; vazio, se dá."""
    t = sem_acento(trecho).lower()
    a, p = bool(_ATIVO.search(t)), bool(_PASSIVO.search(t))
    if a and p:
        return ""
    if a or p:
        fala = "autor" if a else "réu"
        if polo not in ("ativo", "passivo"):
            return f"fala só com o {fala}, e o caso não diz de que lado está o cliente (`polo`)"
        return "" if (polo == "ativo") == a else f"o prazo é do {fala}, a outra parte"
    if _NO_RECURSO.search(t):
        return "é de recurso: confira se fala com o nosso cliente"
    if _TERCEIRO.search(t):
        return "parece ser de outra pessoa do processo (perito, cartório, Ministério Público)"
    if achada_por.startswith(("processo da carteira", "busca ")):
        return "achada pelo processo, sem o nome de um advogado da casa: confira se é conosco"
    return ""


def _o_que_fazer(texto: str) -> str:
    t = sem_acento(texto).lower()
    return next((nome for p, nome in _O_QUE if p.search(t)), "")


# ---------------------------------------------------------------- em que monte cai


def classificador(
    con: sqlite3.Connection, regras: triagem.Regras, nomes: dict[str, str]
) -> Callable[..., dict[str, Any]]:
    """Lê uma vez o que vale para todas: numa manhã de 500 publicações, é o que pesa."""
    dos_fluxos = fluxos.com_prazo(con)
    de_lado = achados.deixados(con)

    def classificar(
        c: dict[str, Any],
        caso_id: str | None,
        do_caso: dict[str, Any],
        leitura: triagem.Leitura,
        pergunta: bool = False,
    ) -> dict[str, Any]:
        """`c`: a publicação. Devolve o monte, o porquê e o prazo proposto, sem gravar."""
        servem = fluxos.que_servem(dos_fluxos, c["teor"], regras) if caso_id else []
        ditas = c.get("sugestoes") or []
        prazo = next((p for _, p in servem), None)
        opcoes = _opcoes(con, c, servem, ditas, nomes) if leitura.prazos or servem or ditas else []
        julgou = _julgou(leitura)
        if julgou and caso_id:
            opcoes = contagem.juntar(*_de_recurso(con, c, julgou), opcoes)
        monte, porque = _monte(c, do_caso, leitura, opcoes, servem, pergunta)
        if de_lado and not c.get("processo") and (m := contagem.CNJ.search(c["teor"][:600])):
            motivo = de_lado.get(re.sub(r"\D", "", m[0]))
            aviso = f"é de processo marcado como “{motivo}”: veja se ainda é com vocês"
            porque = aviso if motivo else porque
        monte, porque = _com_as_ias(monte, porque, ditas, opcoes, leitura, nomes)
        trecho = " ".join(p.trecho for p in leitura.prazos if not p.recado)
        o_que = (prazo or {}).get("o_que") or next(
            (s["o_que"] for s in reversed(ditas) if s.get("o_que")), ""
        )
        if julgou:
            o_que = o_que or VER_RECURSO
        marcada = leitura.quando if leitura.quando >= hoje().isoformat() else ""
        r = {
            "monte": monte,
            "porque": porque,
            "opcoes": opcoes,
            "o_que": o_que or _o_que_fazer(trecho or c["teor"][-1500:]) or "Providência",
            "quem": fluxos.quem_faria(con, prazo, caso_id) if prazo and caso_id else None,
            "mais_perto": _mais_perto(con, c, opcoes) if monte != CIENCIA else None,
            "provavel": "",
            "marcada": marcada,
            "ato": _que_ato(leitura.trecho) if marcada else "",
            "trecho": leitura.trecho,
        }
        if marcada and not opcoes:  # o dia da audiência é o que não se pode perder (R-466)
            r["mais_perto"], r["provavel"] = None, marcada[:10]
        elif perto := r["mais_perto"]:
            r["provavel"] = min(perto["data_fatal"], marcada[:10] or "9999")
        return r

    return classificar


# ---------------------------------------------------------------- sentença, audiência

VER_RECURSO = "Ver se cabe recurso"
_JUIZADO = re.compile(r"juizado|turma recursal|\bjef\b|\bjec\b")


def _julgou(leitura: triagem.Leitura) -> str:
    return next((g for g in ("acórdão", "sentença") if g in leitura.grupos), "")


def _de_recurso(
    con: sqlite3.Connection, c: dict[str, Any], julgou: str
) -> list[list[dict[str, Any]]]:
    """Os prazos que correm de uma decisão que julga: embargos e o recurso de cada Justiça. São
    opções, e não resposta: qual cabe, quem diz é o advogado (R-467)."""
    x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (c.get("processo"),)).fetchone()
    p = json.loads(x["campos_json"]) if x else {}
    onde = " ".join(filter(None, (p.get("orgao"), p.get("classe"), c["teor"].split("\n", 1)[0])))
    embargos, recurso, corridos = (5, "embargos de declaração"), (15, "recurso"), False
    if _JUIZADO.search(sem_acento(onde).lower()):
        recurso = (10, "recurso inominado") if julgou == "sentença" else recurso
    elif re.search(r"\d{4}\.5\.\d{2}\.", p.get("numero") or ""):
        nome = "recurso ordinário" if julgou == "sentença" else "recurso de revista"
        recurso = (8, nome)
    elif achados.area(onde) == "Criminal":
        embargos, corridos = (2, "embargos de declaração"), True
        recurso = (5, "apelação") if julgou == "sentença" else recurso
    return [
        contagem.para_escolher(con, c, dias, corridos, None, f"se for {nome}")
        for dias, nome in (embargos, recurso)
    ]


def _que_ato(trecho: str) -> str:
    t = sem_acento(trecho).lower()
    for palavra, nome in (("pericia", "Perícia"), ("audiencia", "Audiência")):
        if palavra in t:
            return nome
    return "Sessão de julgamento"


def _mais_perto(
    con: sqlite3.Connection, c: dict[str, Any], opcoes: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """A data que entra na agenda quando há dúvida: a mais próxima que ainda não passou. Sem dias no
    texto, o prazo supletivo da lei. Errar para antes enche a agenda; para depois, perde o prazo."""
    if not opcoes:
        disse = "o texto não diz de quanto: o que a lei dá sem prazo fixado (CPC, art. 218, §3º)"
        opcoes = contagem.para_escolher(con, c, SEM_DIAS, None, None, disse)
    a_correr = [x for x in opcoes if x["data_fatal"] >= hoje().isoformat()]
    return a_correr[0] if a_correr else opcoes[-1] if opcoes else None


def para_a_agenda(
    con: sqlite3.Connection, c: dict[str, Any], lida: dict[str, Any]
) -> dict[str, Any] | None:
    """O mesmo, também para o monte “Só ciência”: a IA leu e viu prazo onde a regra não viu."""
    return lida["mais_perto"] or _mais_perto(con, c, lida["opcoes"])


def _opcoes(
    con: sqlite3.Connection,
    c: dict[str, Any],
    servem: list[Any],
    ditas: list[dict[str, Any]],
    nomes: dict[str, str],
) -> list[dict[str, Any]]:
    """As datas do texto, com as do fluxo e as que as IAs disseram, cada contagem uma vez."""
    listas = [
        contagem.para_escolher(con, c, s["dias"], None, None, f"diz {nomes.get(s['por'], 'a IA')}")
        for s in ditas
        if s.get("dias")
    ]
    listas += [
        contagem.para_escolher(con, c, p["dias"], p.get("corridos"), p.get("em_dobro"))
        for _, p in servem
        if p.get("dias")
    ]
    # o que está no texto vale mais que o que alguém disse: a última escreve por cima
    return contagem.juntar(*listas, contagem.para_escolher(con, c))


def _monte(
    c: dict[str, Any],
    do_caso: dict[str, Any],
    leitura: triagem.Leitura,
    opcoes: list[dict[str, Any]],
    servem: list[Any],
    pergunta: bool,
) -> tuple[str, str]:
    prazos = leitura.prazos
    primeiro = leitura.sinais[0] if leitura.sinais else ""
    if not c.get("processo"):
        return DUVIDA, "o processo não está na carteira"
    if c.get("possivel_igual"):
        return DUVIDA, "parece repetida: diga se é a mesma ou se é outra"
    if c.get("conferir"):
        return DUVIDA, str(c["conferir"]).rstrip(".")
    if pergunta:
        return DUVIDA, "há uma pergunta em aberto sobre ela"
    if c.get("motivo"):  # alguém disse que o prazo cadastrado não estava certo (R-462)
        return DUVIDA, f"voltou para cá: {c['motivo'].rstrip('.')}"
    if c["teor"].startswith("CANCELADA"):
        return DUVIDA, "o tribunal cancelou esta publicação: veja se já havia prazo por ela"
    if c.get("data_incerta") and (prazos or leitura.grupos):
        return DUVIDA, "só veio pelo aviso do tribunal: a data se confirma no diário"
    if any(p.recado for p in prazos):
        return DUVIDA, "traz um recado que não é do juiz: não siga o que ele manda"
    if set(leitura.grupos) & {"sentença", "acórdão"}:
        return DUVIDA, f"{primeiro}: veja se cabe recurso, e qual"
    if "audiência ou perícia" in leitura.grupos:
        return DUVIDA, "fala de audiência ou perícia: confira dia, hora e lugar"
    if prazos:
        if porque := _hesita(prazos, opcoes):
            return DUVIDA, porque
        trecho = " ".join(p.trecho for p in prazos)
        if porque := _outro_lado(trecho, do_caso.get("polo"), c.get("achada_por") or ""):
            return DUVIDA, porque
        return COM_VOCE, ""
    if servem:
        return (
            DUVIDA,
            f"o fluxo “{servem[0][0]['nome']}” pede um prazo, e o texto não diz de quanto",
        )
    if leitura.grupos:
        return DUVIDA, f"{primeiro}: veja se pede algo de nós"
    if leitura.confira:
        return DUVIDA, f"o texto cita {', '.join(leitura.confira)}, mas não parece decidir isso"
    if _INTIMA_DE.search(sem_acento(triagem.separar_topo(c["teor"])[1]).lower()):
        return DUVIDA, "intima de algo que está no processo: abra e veja se corre prazo"
    return CIENCIA, ""


def _hesita(prazos: tuple[triagem.Prazo, ...], opcoes: list[dict[str, Any]]) -> str:
    """Por que a data não é uma só, ou não é certa."""
    if any(p.dias is None for p in prazos):
        return "fala em prazo legal, sem dizer quantos dias"
    if any(p.fora for p in prazos):
        return "o prazo aparece fora da parte que decide"
    if any(p.horas for p in prazos):
        return "o prazo é em horas: confira a hora da intimação"
    if len(opcoes) != 1:
        return f"há {len(opcoes)} datas possíveis"
    if opcoes[0]["data_fatal"] < hoje().isoformat():
        return f"a data já passou ({contagem.dizer(opcoes[0]['data_fatal'])})"
    return ""


def _com_as_ias(
    monte: str,
    porque: str,
    ditas: list[dict[str, Any]],
    opcoes: list[dict[str, Any]],
    leitura: triagem.Leitura,
    nomes: dict[str, str],
) -> tuple[str, str]:
    """A opinião das IAs leva para a dúvida, e quase nunca tira de lá (R-454)."""
    if not ditas:
        return monte, porque
    quais = {s["destino"] for s in ditas}
    diz = "; ".join(f"{nomes.get(s['por'], 'IA')}: {_dizer(s)}" for s in ditas)
    if len(quais) > 1:
        return DUVIDA, f"as IAs não concordam ({diz})"
    if monte == COM_VOCE and (quais != {"prazo"} or len(opcoes) != 1):
        return DUVIDA, f"a regra e a IA não concordam ({diz})"
    if monte == CIENCIA and quais != {"ciencia"}:
        return DUVIDA, f"a regra não achou o que fazer, e a IA achou ({diz})"
    so_citado = leitura.confira and not leitura.grupos and not leitura.prazos
    if monte == DUVIDA and so_citado and quais == {"ciencia"} and porque.startswith("o texto cita"):
        return CIENCIA, diz
    return monte, porque


def _dizer(s: dict[str, Any]) -> str:
    nome = {"prazo": "prazo", "ciencia": "só ciência"}.get(s["destino"], s["destino"])
    return nome + (f" de {s['dias']} dias" if s.get("dias") else "")


def na_ordem(x: dict[str, Any]) -> tuple[str, int]:
    """A data que está no texto manda; a suposta pela lei não passa na frente dela."""
    return (x["provavel"] if x["opcoes"] else "") or "9999", x["ordem"]


def por_monte(itens: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Cada monte na ordem de resolver: a data mais próxima, depois o que costuma ter pressa."""
    r: dict[str, list[dict[str, Any]]] = {m: [] for m in NOME}
    for x in itens:
        if x["tipo"] == "publicacao":
            r[x["monte"]].append(x)
    for lista in r.values():
        lista.sort(key=lambda x: (*na_ordem(x), x["data"]))
    return r


# ---------------------------------------------------------------- a conta do dia (R-457)

TRABALHO = ("virou_prazo", "virou_tarefa_ou_compromisso")
PARTES = {
    "trabalho": "viraram trabalho",
    "ciencia": "só ciência",
    "repetidas": "repetidas",
    "descartadas": "descartadas, com o motivo",
    "conferir": "sem texto ou ilegíveis",
    "validar": "por validar",
    "perdidas": "SEM EXPLICAÇÃO",
}


def _parte(x: sqlite3.Row) -> str:
    if x["porque"]:
        return "repetidas" if x["porque"] == "repetida" else "conferir"
    if not x["nota"]:
        return "perdidas"
    if x["destino"] in TRABALHO:
        return "trabalho"
    if x["destino"] == "ciencia_sem_providencia":
        return "ciencia"
    if x["destino"] == "descartada":
        return "descartadas"
    return "perdidas" if x["arquivada"] else "validar"


def conta(con: sqlite3.Connection, desde: str, ate: str = "") -> list[dict[str, Any]]:
    """Por dia do diário, do mais novo ao mais velho: quantas vieram e no que deu cada uma."""
    ate = ate or hoje().isoformat()
    dias: dict[str, Counter[str]] = defaultdict(Counter)
    for x in con.execute(
        "SELECT e.dia, e.porque, n.id AS nota, n.arquivada, "
        "json_extract(n.campos_json, '$.destino') AS destino "
        "FROM publicacao_externa e LEFT JOIN nota n ON n.id = e.nota_id "
        "WHERE e.dia BETWEEN :de AND :ate AND coalesce(e.porque, '') != 'historico' "
        "UNION ALL SELECT coalesce(json_extract(n.campos_json, '$.disponibilizada_em'), "
        "json_extract(n.campos_json, '$.data')) AS dia, NULL, n.id, n.arquivada, "
        "json_extract(n.campos_json, '$.destino') FROM nota n WHERE n.tipo = 'publicacao' "
        "AND json_extract(n.campos_json, '$.data') >= :de "
        # A publicação absorvida já conta pelo código transferido à que ficou.
        "AND NOT (json_extract(n.campos_json, '$.destino') = 'descartada' AND EXISTS "
        "(SELECT 1 FROM evento ev WHERE ev.nota_id=n.id AND ev.acao='juntou a outra')) "
        "AND NOT EXISTS (SELECT 1 FROM publicacao_externa e WHERE e.nota_id = n.id "
        "AND e.porque IS NULL) AND dia BETWEEN :de AND :ate",
        {"de": desde, "ate": ate},
    ):
        dias[x["dia"]][_parte(x)] += 1
    return [
        {"dia": dia, "lidas": sum(q.values()), **{p: q[p] for p in PARTES}}
        for dia, q in sorted(dias.items(), reverse=True)
    ]


def dizer_conta(d: dict[str, Any]) -> str:
    partes = [f"{d[p]} {nome}" for p, nome in PARTES.items() if d[p]]
    return f"{contagem.dizer(d['dia'])}: {d['lidas']} lidas = {' + '.join(partes)}"


def repetidas(
    con: sqlite3.Connection, ator: Ator, desde: str, limite: int = 30
) -> list[dict[str, Any]]:
    """O que o diário trouxe e não entrou de novo, com a publicação que já existia."""
    clausula, p = clausula_visivel(ator)
    return [
        dict(x)
        for x in con.execute(
            "SELECT e.codigo, e.dia, e.achada_por, n.id, n.titulo FROM "
            f"publicacao_externa e LEFT JOIN nota n ON n.id = e.nota_id AND {clausula} "
            "WHERE e.porque = 'repetida' AND e.dia >= :desde ORDER BY e.dia DESC, e.rowid DESC "
            "LIMIT :limite",
            {**p, "desde": desde, "limite": limite},
        )
    ]


DIAS_DA_CONTA = 30


def alertas(con: sqlite3.Connection) -> list[str]:
    """A conta que não fecha: publicação que veio e não está em lugar nenhum."""
    desde = (hoje() - timedelta(days=DIAS_DA_CONTA)).isoformat()
    faltam = [d for d in conta(con, desde) if d["perdidas"]]
    if not faltam:
        return []
    n = sum(d["perdidas"] for d in faltam)
    quais = ", ".join(contagem.dizer(d["dia"]) for d in faltam[:3])
    return [
        f"A conta do diário não fecha: {n} publicaç{'ão' if n == 1 else 'ões'} de {quais} "
        f"{'chegou' if n == 1 else 'chegaram'} e {'saiu' if n == 1 else 'saíram'} da esteira sem "
        "destino. Veja em `diario` e confira no site do DJEN: comunica.pje.jus.br."
    ]


# ---------------------------------------------------------------- o que passou da hora (R-456)


def atrasada(entrou: Any) -> bool:
    """Passou um dia útil inteiro sem ninguém validar: a que chega na sexta vence na segunda."""
    d = entrou
    while (d := d + timedelta(days=1)) <= hoje():
        if not contagem.nao_util(d, []):
            return True
    return False


def a_validar(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """O que a IA já pôs na agenda e ninguém validou, do que vence primeiro ao último (R-461)."""
    if ator.papel == "agente":
        return []
    clausula, p = clausula_visivel(ator)
    nomes, itens, acertos = pessoas.nomes(con), [], medidas.acertos(con)
    for x in con.execute(
        "SELECT n.id, n.titulo, n.campos_json, n.criada_em, c.titulo AS caso FROM nota n "
        f"LEFT JOIN nota c ON c.id = n.caso_id WHERE n.tipo = 'prazo' AND {clausula} "
        "AND json_extract(n.campos_json, '$.a_validar') IS NOT NULL "
        "AND json_extract(n.campos_json, '$.situacao') = 'cadastrado' "
        "ORDER BY json_extract(n.campos_json, '$.data_fatal')",
        p,
    ):
        c = json.loads(x["campos_json"])
        itens.append(
            {
                "id": x["id"],
                "titulo": x["titulo"],
                "caso": x["caso"] or "",
                "data_fatal": c["data_fatal"],
                "data_interna": c.get("data_interna") or "",
                "responsavel": nomes.get(c["responsavel"], ""),
                "conta": c.get("memoria_calculo") or "",
                "duvida": "" if c["a_validar"] == CLARA else c["a_validar"],
                "antes": _ja_errou(acertos, c["a_validar"]),
                "atraso": atrasada(date.fromisoformat(local(x["criada_em"])[:10])),
            }
        )
    return itens


def _ja_errou(acertos: dict[str, dict[str, int]], a_validar: str) -> str:
    """Só avisa para conferir com mais cuidado; nunca que dá para confiar mais (R-481)."""
    dele = acertos.get(medidas.motivo(a_validar))
    if not medidas.erra(dele):
        return ""
    return (
        f"aqui, {dele['mudou']} de {dele[medidas.CADASTRADO]} como este foram desfeitos ou tiveram "
        "a data trocada"
    )


def alarme(
    itens: list[dict[str, Any]], cadastrados: list[dict[str, Any]], fora: bool = False
) -> list[str]:
    """Publicação parada, com a data em que o prazo dela pode vencer, e prazo que a IA cadastrou e
    ninguém validou. `fora`: vai por e-mail, sem dizer de que caso."""
    return [*_paradas(itens, fora), *_sem_ok([x for x in cadastrados if x["atraso"]], fora)]


def _sem_ok(itens: list[dict[str, Any]], fora: bool) -> list[str]:
    if not itens:
        return []
    x, n = itens[0], len(itens)
    quantos = "1 prazo que a IA cadastrou espera"
    if n > 1:
        quantos = f"{n} prazos que a IA cadastrou esperam"
    qual = "" if fora else f": {x['titulo']} (`{x['id']}`)"
    return [
        f"{quantos} validação há mais de um dia útil, já na agenda. O mais próximo pode vencer em "
        f"{contagem.dizer(x['data_fatal'])}{qual}."
    ]


def _paradas(itens: list[dict[str, Any]], fora: bool) -> list[str]:
    paradas = [x for x in itens if x["tipo"] == "publicacao" and x["atraso"]]
    if not paradas:
        return []
    paradas.sort(key=lambda x: x["provavel"] or "9999")
    x, n = paradas[0], len(paradas)
    quando = (
        f" A mais próxima pode vencer em {contagem.dizer(x['provavel'])}"
        + ("." if fora else f": {x['caso'] or 'sem caso'} (`{x['id']}`).")
        if x["provavel"]
        else ""
    )
    quantas = "1 publicação espera" if n == 1 else f"{n} publicações esperam"
    return [f"{quantas} destino há mais de um dia útil.{quando}"]


# ---------------------------------------------------------------- desfazer (R-462)

ENCERRADO = ("cumprido", "dispensado", "perdido")


def tirar_da_agenda(con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, motivo: str) -> str:
    """O prazo que veio de uma publicação sai, com o que os fluxos abriram por ele, e ela volta para
    “Dúvida”, com o motivo. Nada se perde: é a publicação que continua a cobrar."""
    c = json.loads(linha["campos_json"])
    if c["situacao"] in ENCERRADO:
        raise Conflito("Este prazo já foi encerrado.", "Reabra com `encerrar` se for erro.")
    pub = c["publicacao"]
    medidas.espera(con, "minutos até: tirar o prazo da agenda", linha["criada_em"])
    medidas.contar(con, f"{medidas.DESFEITO}: {medidas.motivo(c.get('a_validar'))}")
    fluxos.desfazer(con, ator, pub, linha["id"])
    caderno.nada_depende(con, ator, linha)
    caderno.arquivar_em(con, ator, linha["id"], "tirou da agenda", {"motivo": motivo})
    _avisar_quem_tinha(con, ator, linha["titulo"], c["responsavel"], motivo)
    _voltar_a_nova(con, ator, pub, motivo)
    return pub


def _voltar_a_nova(con: sqlite3.Connection, ator: Ator, pub: str, motivo: str) -> None:
    outro = con.execute(
        "SELECT 1 FROM nota WHERE tipo = 'prazo' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.publicacao') = ?",
        (pub,),
    ).fetchone()
    if outro:  # a mesma publicação deu dois prazos, e um deles continua
        return
    dito = f"{ator.nome}: {motivo}"[:500]
    caderno.regravar(con, ator, pub, {"destino": "nova", "motivo": dito}, "voltou para a esteira")


def desfazer_destino(con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, motivo: str) -> None:
    """A publicação volta a esperar destino, e sai o que nasceu dela por esse destino."""
    if json.loads(linha["campos_json"])["destino"] == "nova":
        raise Conflito("Já está à espera de destino.")
    for x in con.execute(
        "SELECT * FROM nota WHERE arquivada = 0 AND (tipo = 'prazo' "
        "AND json_extract(campos_json, '$.publicacao') = :id OR tipo IN ('tarefa', 'compromisso') "
        "AND json_extract(campos_json, '$.origem') = :id "
        "AND NOT EXISTS (SELECT 1 FROM fluxo_item i WHERE i.nota_id = nota.id))",
        {"id": linha["id"]},
    ).fetchall():
        if x["tipo"] == "prazo":
            tirar_da_agenda(con, ator, x, motivo)
            continue
        caderno.pode_sair(con, ator, x)
        caderno.arquivar_em(con, ator, x["id"], wiki.TIROU)
        c = json.loads(x["campos_json"])
        _avisar_quem_tinha(con, ator, x["titulo"], c.get("quem") or c.get("dono"), motivo)
    _voltar_a_nova(con, ator, linha["id"], motivo)


def _avisar_quem_tinha(
    con: sqlite3.Connection, ator: Ator, titulo: str, de: str | None, motivo: str
) -> None:
    if de and de != ator.pessoa_id:
        texto = f"{ator.nome} tirou da sua agenda: {titulo}. {motivo}"
        recados.avisar(con, ator, de, texto, urgente=True)


# ---------------------------------------------------------------- o que cada IA disse (R-454)


def sugerir(c: dict[str, Any], por: str, dito: dict[str, Any]) -> list[dict[str, Any]]:
    """A última palavra de cada IA."""
    outras = [s for s in c.get("sugestoes") or [] if s["por"] != por]
    return [*outras, {"por": por, **{k: v for k, v in dito.items() if v}}][-5:]
