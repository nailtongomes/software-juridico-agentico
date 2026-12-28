"""A esteira das publicações: chega classificada, e uma pessoa valida (R-453 a R-458).

Três montes. "É com você": uma leitura só, uma data só, do nosso lado; valida-se em bloco. "Só
ciência": nada a fazer, também em bloco. "Dúvida": o resto, uma a uma, sempre com o porquê. Na
hesitação, é dúvida: errar para lá custa um minuto, e para o outro lado, um prazo.

E a conta do dia: tudo o que o diário trouxe virou trabalho, ciência, repetida ou espera alguém. O
que sobrar sem explicação é alarme.
"""

import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from prumo import contagem, fluxos, triagem
from prumo.acesso import Ator, clausula_visivel
from prumo.diario_leitor import sem_acento
from prumo.relogio import hoje

COM_VOCE, CIENCIA, DUVIDA = "com_voce", "ciencia", "duvida"
NOME = {COM_VOCE: "É com você", CIENCIA: "Só ciência", DUVIDA: "Dúvida"}
MAX_POR_OK = 20  # mais do que isto por vez, ninguém lê: só aperta (R-455)

# ---------------------------------------------------------------- de quem é o prazo

_ATIVO = re.compile(
    r"\b(?:autora?|autor[ae]s|exequentes?|requerentes?|reclamantes?|impetrantes?|promoventes?|"
    r"demandantes?)\b"
)
_PASSIVO = re.compile(
    r"\b(?:re|reus?|(?:executad|requerid|reclamad|impetrad|promovid|demandad)[oa]s?)\b"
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
        monte, porque = _monte(c, do_caso, leitura, opcoes, servem, pergunta)
        monte, porque = _com_as_ias(monte, porque, ditas, opcoes, leitura, nomes)
        trecho = " ".join(p.trecho for p in leitura.prazos if not p.recado)
        o_que = (prazo or {}).get("o_que") or next(
            (s["o_que"] for s in reversed(ditas) if s.get("o_que")), ""
        )
        return {
            "monte": monte,
            "porque": porque,
            "opcoes": opcoes,
            "o_que": o_que or _o_que_fazer(trecho or c["teor"][-1500:]) or "Providência",
            "quem": fluxos.quem_faria(con, prazo, caso_id) if prazo and caso_id else None,
            "provavel": opcoes[0]["data_fatal"] if opcoes else "",
        }

    return classificar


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


def por_monte(itens: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Cada monte na ordem de resolver: a data mais próxima, depois o que costuma ter pressa."""
    r: dict[str, list[dict[str, Any]]] = {m: [] for m in NOME}
    for x in itens:
        if x["tipo"] == "publicacao":
            r[x["monte"]].append(x)
    for lista in r.values():
        lista.sort(key=lambda x: (x["provavel"] or "9999", x["ordem"], x["data"]))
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


def alarme(itens: list[dict[str, Any]], fora: bool = False) -> list[str]:
    """Publicação parada, com a data em que o prazo dela pode vencer. `fora`: vai por e-mail, sem
    dizer de que caso."""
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
    return [f"{quantas} validação há mais de um dia útil, e nada disso está na agenda.{quando}"]


# ---------------------------------------------------------------- o que cada IA disse (R-454)


def sugerir(c: dict[str, Any], por: str, dito: dict[str, Any]) -> list[dict[str, Any]]:
    """A última palavra de cada IA."""
    outras = [s for s in c.get("sugestoes") or [] if s["por"] != por]
    return [*outras, {"por": por, **{k: v for k, v in dito.items() if v}}][-5:]
