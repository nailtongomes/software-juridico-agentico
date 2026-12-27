"""Quanto tempo o trabalho leva, onde ele espera e quanto cada cliente exige (R-351 a R-355).

Duas medidas que não se misturam. O tempo de calendário sai do histórico: quando alguém pegou,
quando entregou, quando conferiram. Diz onde o trabalho espera, e nunca quantas horas alguém
trabalhou. As horas são só as que a pessoa disse. O valor por hora usa só estas.
"""

import json
import sqlite3
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from statistics import median
from typing import TYPE_CHECKING, Any

from temis import dinheiro
from temis.acesso import Ator, clausula_visivel
from temis.erros import SemPermissao
from temis.pessoas import normalizar
from temis.relogio import agora, hoje, local

if TYPE_CHECKING:
    from temis.relatorios import Leitura

FOLGA = 7  # dias: tarefa para daqui a mais que isto pode esperar, e não é gargalo
REPETIDO = 3  # vezes no período para um trabalho ganhar linha própria
MAX_REPETIDOS = 8

ETAPAS = ("Data por conferir", "Ninguém começou", "Fazendo", "Esperando conferência")
ETAPAS += ("Aprovado, falta protocolar", "Travado")
_DA_SITUACAO = {
    "cadastrado": ETAPAS[0],
    "conferido": ETAPAS[1],
    "a_fazer": ETAPAS[1],
    "em_elaboracao": ETAPAS[2],
    "fazendo": ETAPAS[2],
    "minuta_em_revisao": ETAPAS[3],
    "aguardando": ETAPAS[3],
}
ONDE_ESPERA = ("Etapa", "Itens", "Espera típica", "O mais antigo", "Qual")
QUANTO_LEVA = (
    *("Trabalho", "Concluídos", "Até alguém pegar", "Fazendo", "Esperando conferência"),
    *("Devoluções", "Horas previstas e feitas", "Sem horas"),
)
# o que decide vem primeiro: no celular, as últimas colunas pedem para arrastar
CLIENTES = ("Cliente", "Trabalhos", "Horas")
DO_SOCIO = ("Por hora", "Honorários do período")
DETALHE = (
    *("Sem horas", "Horas previstas", "Tarefas", "Prazos", "Minutas prontas", "Pedidos"),
    *("Documentos cobrados", "Chegadas", "Compromissos", "A conferir"),
)
SEM_CLIENTE = "Sem cliente (trabalho interno)"


# ---------------------------------------------------------------- horas


def horas(v: float) -> str:
    """1.5 → '1,5 h'; zero não se escreve."""
    return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " h" if v else ""


def dias(v: float) -> str:
    if v < 1:
        return "até 1 dia"
    return "1 dia" if round(v) == 1 else f"{round(v)} dias"


def conferir(ator: Ator, novos: dict[str, Any], antigos: dict[str, Any]) -> None:
    """Hora trabalhada é de gente: IA que trabalha sozinha não informa (R-351)."""
    if ator.papel == "agente" and novos.get("horas") != antigos.get("horas"):
        raise SemPermissao(
            "Horas são de quem trabalhou, e uma IA não conta as dela.",
            "Mande sem `horas`.",
            regra="R-351",
        )


def perguntar(
    con: sqlite3.Connection, ator: Ator, cliente: str, caso_id: str | None, campos: dict[str, Any]
) -> str:
    """Uma pergunta ao concluir, e só onde a resposta serve: cliente com contrato (R-352)."""
    if ator.papel == "agente" or "horas" in campos or not cliente:
        return ""
    for x in con.execute(
        "SELECT campos_json FROM nota WHERE tipo = 'contrato' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.cliente') = ? "
        "AND json_extract(campos_json, '$.situacao') IN ('a_assinar', 'assinado')",
        (cliente,),
    ):
        c = json.loads(x["campos_json"])
        if c.get("abrange") != "casos" or caso_id in c.get("casos", []):
            return (
                "Pergunte uma vez, sem insistir: quanto tempo levou, ao todo? Com a resposta, "
                "`entregar` só com `id` e `horas`. Não estime por conta própria."
            )
    return ""


# ---------------------------------------------------------------- onde o trabalho espera


def _entre(a: str, b: str) -> float:
    segundos = (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()
    return max(0.0, segundos / 86400)


def _titulo(n: dict[str, Any]) -> str:
    c = n["campos"]
    return c.get("descricao") or c.get("o_que") or n["titulo"]


def _etapa(n: dict[str, Any], entregas: list[dict[str, Any]]) -> tuple[str, str]:
    """A etapa de agora e desde quando. A entrega fala mais alto: a situação do prazo não diz que
    a minuta voltou aprovada e só falta protocolar."""
    c = n["campos"]
    desde = n["desde"] or n["criada_em"]
    if c.get("travou"):
        return "Travado", f"{c['travou_em']}T12:00:00+00:00" if c.get("travou_em") else desde
    ultima = entregas[-1] if entregas else None
    if ultima and ultima["situacao"] == "recebido" and ultima["revisor"]:
        return "Esperando conferência", ultima["criada_em"]
    if ultima and ultima["situacao"] == "conferido" and c["situacao"] == "em_elaboracao":
        return "Aprovado, falta protocolar", ultima["decidida_em"] or desde
    return _DA_SITUACAO[c["situacao"]], desde


def onde_espera(x: "Leitura", abertos: list[dict[str, Any]]) -> tuple[list[tuple], str]:
    """Cada etapa com quantos itens e há quanto tempo, e a frase do gargalo (R-353)."""
    quando, folga = agora(), (hoje() + timedelta(days=FOLGA)).isoformat()
    por: dict[str, list[tuple[float, str]]] = defaultdict(list)
    peso: Counter[str] = Counter()
    quantos: Counter[str] = Counter()
    for n in abertos:
        etapa, desde = _etapa(n, x.entregas.get(n["id"], []))
        espera = _entre(desde, quando)
        por[etapa].append((espera, _titulo(n)))
        ate = n["campos"].get("data_fatal") or n["campos"].get("ate_quando")
        com_folga = etapa == "Ninguém começou" and (not ate or ate > folga)
        if etapa != "Fazendo" and not com_folga:  # quem está fazendo não está esperando
            peso[etapa] += espera
            quantos[etapa] += 1
    linhas = []
    for etapa in ETAPAS:
        if itens := sorted(por.get(etapa, []), reverse=True):
            tipica = median(e for e, _ in itens)
            linhas.append((etapa, len(itens), dias(tipica), dias(itens[0][0]), itens[0][1]))
    if not peso or max(peso.values()) < 1:
        return linhas, ""
    pior = max(peso, key=lambda e: (peso[e], quantos[e]))
    n = quantos[pior]
    antigo = dias(max(e for e, _ in por[pior]))
    quantos_sao = f"1 item, há {antigo}" if n == 1 else f"{n} itens, o mais antigo há {antigo}"
    return linhas, f"Onde mais se espera agora: {pior.lower()} ({quantos_sao})."


def _pegou(x: "Leitura", ids: list[str]) -> dict[str, str]:
    """Quando cada prazo e tarefa começou a ser feito, pela primeira vez."""
    return {
        e["nota_id"]: e["quando"]
        for e in x.con.execute(
            "SELECT nota_id, min(quando) AS quando FROM evento "
            "WHERE nota_id IN (SELECT value FROM json_each(?)) "
            "AND json_extract(depois_json, '$.situacao') IN ('fazendo', 'em_elaboracao') "
            "GROUP BY nota_id",
            (json.dumps(ids),),
        )
    }


def quanto_leva(x: "Leitura", feitos: list[dict[str, Any]]) -> list[tuple]:
    """Por prazo e tarefa, e por trabalho que se repete: o tempo típico de cada etapa."""
    pegou = _pegou(x, [n["id"] for n in feitos])
    grupos: dict[str, list[dict[str, Any]]] = {"Prazos": [], "Tarefas": []}
    iguais: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for n in feitos:
        grupos["Prazos" if n["tipo"] == "prazo" else "Tarefas"].append(n)
        iguais[normalizar(_titulo(n))].append(n)
    repetidos = sorted((g for g in iguais.values() if len(g) >= REPETIDO), key=len, reverse=True)
    linhas = [(nome, *_tempos(x, g, pegou)) for nome, g in grupos.items() if g]
    return linhas + [(_titulo(g[0]), *_tempos(x, g, pegou)) for g in repetidos[:MAX_REPETIDOS]]


def _tempos(x: "Leitura", itens: list[dict[str, Any]], pegou: dict[str, str]) -> tuple:
    ate_pegar, fazendo, conferindo, devolvidos, sem = [], [], [], 0, 0
    previstas, feitas = 0.0, 0.0
    for n in itens:
        entregas = x.entregas.get(n["id"], [])
        devolvidos += sum(e["situacao"] == "recusado" for e in entregas)
        espera = sum(
            _entre(e["criada_em"], e["decidida_em"] or agora()) for e in entregas if e["revisor"]
        )
        if any(e["revisor"] for e in entregas):
            conferindo.append(espera)
        if (comecou := pegou.get(n["id"])) and n["desde"]:
            ate_pegar.append(_entre(n["criada_em"], comecou))
            fazendo.append(max(0.0, _entre(comecou, n["desde"]) - espera))
        h, e = n["campos"].get("horas"), n["campos"].get("estimativa")
        sem += not h
        if h and e:  # só o que tem as duas contas se compara
            previstas, feitas = previstas + e, feitas + h
    comparadas = f"{horas(previstas)} e {horas(feitas)}" if feitas else ""
    tempos = [dias(median(t)) if t else "" for t in (ate_pegar, fazendo, conferindo)]
    return (len(itens), *tempos, devolvidos, comparadas, sem)


# ---------------------------------------------------------------- quanto cada cliente exige


def _contas(x: "Leitura") -> dict[str, Counter]:
    """O que cada cliente pediu no período, com as horas de quem as informou (R-354)."""
    de, ate = x.p["de"], x.p["ate"]
    contas: dict[str, Counter] = defaultdict(Counter)

    def somar(n: dict[str, Any], coluna: str, quantos: int = 1) -> Counter:
        c = contas[x.cliente_de(n) or ""]
        c[coluna] += quantos
        c["Trabalhos"] += quantos
        return c

    def com_horas(n: dict[str, Any], coluna: str) -> None:
        c, h = somar(n, coluna), n["campos"].get("horas")
        c["Horas"] += h or 0
        c["Sem horas"] += not h
        c["Com horas"] += bool(h)
        c["Horas previstas"] += n["campos"].get("estimativa") or 0
        c["A conferir"] += bool(n.get("a_conferir"))

    for n in x.feitas():
        com_horas(n, "Tarefas")
    for n in x.encerrados("prazo", "cumprido"):
        com_horas(n, "Prazos")
    for n in x.minutas():
        com_horas(n, "Minutas prontas")
    for n in x.encerrados("pedido", "atendido"):
        com_horas(n, "Pedidos")
    marcado = "substr(json_extract(n.campos_json, '$.quando'), 1, 10)"
    fim = min(ate, hoje().isoformat())
    for n in x.notas("compromisso", f"{marcado} BETWEEN :de AND :ate", de=de, ate=fim):
        com_horas(n, "Compromissos")
    for n in x.notas("documento", "json_extract(n.campos_json, '$.cobrancas') IS NOT NULL"):
        if vezes := sum(de <= local(c["em"])[:10] <= ate for c in n["campos"]["cobrancas"]):
            somar(n, "Documentos cobrados", vezes)
    for n in x.notas("chegada", "json_extract(n.campos_json, '$.situacao') != 'descartada'"):
        if de <= local(n["criada_em"])[:10] <= ate:
            somar(n, "Chegadas")
    return contas


def _na_ordem(contas: dict[str, Counter]) -> tuple[list[tuple[str, Counter]], bool]:
    """Quem mais exigiu primeiro, e se a ordem é por horas. Só é quando a maioria dos trabalhos as
    tem: antes disso, quem informa pareceria exigir mais (R-354). O trabalho interno, por último."""
    com, sem = (sum(c[k] for c in contas.values()) for k in ("Com horas", "Sem horas"))
    primeiro, depois = ("Horas", "Trabalhos") if com > sem else ("Trabalhos", "Horas")
    ordem = sorted(contas.items(), key=lambda y: (not y[0], -y[1][primeiro], -y[1][depois]))
    return ordem, com > sem


def por_cliente(x: "Leitura") -> list[tuple[str, list[tuple]]]:
    do_socio = x.ator.papel == "socio"
    honorarios = _honorarios(x) if do_socio else {}
    linhas = []
    ordem, em_horas = _na_ordem(_contas(x))
    if ordem:
        x.destaque = (
            "Em ordem de horas informadas."
            if em_horas
            else "Em ordem de quantidade: a maioria dos trabalhos ainda não tem horas."
        )
    for cliente, c in ordem:
        valor, contrato = honorarios.get(cliente, (0, ""))
        d = {k: horas(c[k]) if k.startswith("Horas") else c[k] for k in CLIENTES + DETALHE}
        d["Cliente"] = x.nomes.get(cliente, "Outro cliente") if cliente else SEM_CLIENTE
        d |= {"Por hora": _por_hora(valor, c), "Honorários do período": _reais(valor)}
        d["Contrato"] = contrato
        linhas.append(tuple(d[k] for k in colunas(x.ator)))
    return [("", linhas)]


def colunas(ator: Ator) -> tuple[str, ...]:
    """Valor é do sócio (R-355)."""
    do_socio = ator.papel == "socio"
    return CLIENTES + DO_SOCIO * do_socio + DETALHE + ("Contrato",) * do_socio


def _reais(v: float) -> str:
    return f"R$ {dinheiro.reais(v)}" if v else ""


def _por_hora(valor: float, c: Counter) -> str:
    """Faltando a hora de algum trabalho, o número só pode ser menor: vai escrito "até"."""
    if not valor or not c["Horas"]:
        return ""
    return ("até " if c["Sem horas"] else "") + _reais(round(valor / c["Horas"], 2))


def _honorarios(x: "Leitura") -> dict[str, tuple[float, str]]:
    """Por cliente: o contratual do período e o que o contrato diz. Mensalidade entra pelos dias
    do período; sem ela, valem as parcelas de honorário contratual que vencem nele. Êxito e
    sucumbência ficam fora: entram de uma vez e deformariam o mês."""
    de, ate = date.fromisoformat(x.p["de"]), date.fromisoformat(x.p["ate"])
    mensal: Counter[str] = Counter()
    textos: dict[str, list[str]] = defaultdict(list)
    for n in x.notas("contrato", "json_extract(n.campos_json, '$.situacao') != 'dispensado'"):
        c = n["campos"]
        cliente = c.get("cliente") or ""
        a_assinar = c["situacao"] == "a_assinar"
        if c.get("honorarios") and c["situacao"] != "encerrado":
            textos[cliente].append(c["honorarios"] + (" (a assinar)" if a_assinar else ""))
        sem_fim = c["situacao"] == "encerrado" and not c.get("fim")
        if c.get("mensal") and not a_assinar and not sem_fim:
            inicio = max(de, date.fromisoformat(c.get("assinado_em") or x.p["de"]))
            fim = min(ate, date.fromisoformat(c.get("fim") or x.p["ate"]))
            mensal[cliente] += c["mensal"] * _meses(inicio, fim)
    avulsos: Counter[str] = Counter()
    natureza = "json_extract(n.campos_json, '$.natureza') = 'honorario_contratual'"
    for n in x.notas("valor", natureza):
        c = n["campos"]
        if c.get("situacao") == "perdido" or c.get("paga") not in (None, "cliente"):
            continue
        for p in dinheiro.recebimentos(c):
            if x.p["de"] <= (p.get("vence") or p.get("pago_em") or "") <= x.p["ate"]:
                avulsos[x.cliente_de(n) or ""] += p.get("valor") or 0
    return {
        c: (round(mensal[c] or avulsos[c], 2), "; ".join(textos[c]))
        for c in {*mensal, *avulsos, *textos}
    }


def _meses(de: date, ate: date) -> float:
    """Mês cheio vale 1; pedaço de mês, os dias dele."""
    total = 0.0
    while de <= ate:
        tamanho = monthrange(de.year, de.month)[1]
        fim = min(ate, de.replace(day=tamanho))
        total += ((fim - de).days + 1) / tamanho
        de = fim + timedelta(days=1)
    return total


def os_que_mais_exigem(x: "Leitura", quantos: int) -> list[dict[str, Any]]:
    """Para o painel do sócio: os primeiros, com o que pesou em cada um."""
    r = []
    ordem, em_horas = _na_ordem(_contas(x))
    for cliente, c in ordem:
        if not cliente or len(r) == quantos:
            break
        partes = [
            f"{c[k]} {(k if c[k] > 1 else um).lower()}"
            for k, um in (
                *(("Tarefas", "tarefa"), ("Prazos", "prazo"), ("Minutas prontas", "minuta pronta")),
                *(("Pedidos", "pedido"), ("Documentos cobrados", "documento cobrado")),
                *(("Chegadas", "chegada"), ("Compromissos", "compromisso")),
            )
            if c[k]
        ]
        if c["Horas"] and not em_horas:
            partes.append(horas(c["Horas"]))
        r.append(
            {
                "id": cliente,
                "nome": x.nomes.get(cliente, "Outro cliente"),
                "valor": (horas(c["Horas"]) or "sem horas") if em_horas else c["Trabalhos"],
                "nota": " · ".join(partes),
            }
        )
    return r


def entregas(x: "Leitura") -> dict[str, list[dict[str, Any]]]:
    """As versões entregues de cada trabalho, da primeira à última, com o dia da conferência."""
    clausula, q = clausula_visivel(x.ator)
    r: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in x.con.execute(
        "SELECT n.criada_em, json_extract(n.campos_json, '$.trabalho') AS trabalho, "
        "json_extract(n.campos_json, '$.situacao') AS situacao, "
        "json_extract(n.campos_json, '$.revisor') AS revisor, "
        "(SELECT max(e.quando) FROM evento e WHERE e.nota_id = n.id "
        " AND json_extract(e.depois_json, '$.situacao') IN ('conferido', 'recusado')) "
        "AS decidida_em FROM nota n WHERE n.tipo = 'documento' "
        f"AND json_extract(n.campos_json, '$.papel') = 'entrega' AND {clausula} ORDER BY n.rowid",
        q,
    ):
        r[e["trabalho"]].append(dict(e))
    return r
