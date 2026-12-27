"""Boletim do dia: o que entrou e o que saiu para cada pessoa, e quem registrou (R-397 a R-400).

Serve para conferir em um minuto: "a controladoria, ou a IA de alguém, marcou isto no meu nome?".
Sai do histórico, que já guarda quem mudou o quê: ninguém preenche nada e nada é gravado a mais.
Toda a equipe vê o boletim de todos; o conteúdo, só de quem pode ver o item (R-40). Do resto,
aparece quantos foram, sem dizer se é sigiloso ou só de outra pessoa.
"""

import json
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from prumo import contagem, pessoas
from prumo.acesso import Ator, clausula_visivel
from prumo.relogio import DIAS, comeco_do_dia, hoje, local

ENTROU, SAIU, MUDOU = "Entrou", "Saiu", "Mudou a data"
MOVIMENTOS = (ENTROU, SAIU, MUDOU)
MAX_DIAS = 31
JUNTAR = 10  # do mesmo tipo, pela mesma pessoa: uma linha só com a conta, como na importação
SEMPRE_UM_A_UM = ("prazo", "compromisso")  # data se confere uma a uma

# campo de pessoa → o que ela passa a ser; vazio, o tipo já diz. O primeiro de cada tipo é quem
# responde pelo item.
GENTE: dict[str, dict[str, str]] = {
    "prazo": {"responsavel": ""},
    "tarefa": {"quem": ""},
    "compromisso": {"dono": ""},
    "caso": {
        "responsavel": "responsável",
        "controlador": "controla os prazos",
        "participantes": "participa do caso",
    },
    "cliente": {"responsavel": "responsável"},
    "lead": {"responsavel": "responsável", "participantes": "acompanha"},
    "contrato": {"responsavel": "responsável"},
    "documento": {"revisor": "revisor"},
    "pedido": {"para": ""},
    "pendencia": {"para": ""},
    "passagem": {"para": ""},
    "ausencia": {"cobre": ""},
}
NOMES = {
    "prazo": "Prazo",
    "tarefa": "Tarefa",
    "compromisso": "Compromisso",
    "caso": "Caso",
    "cliente": "Cliente",
    "lead": "Possível cliente",
    "contrato": "Contrato",
    "documento": "Entrega para conferir",
    "pedido": "Pedido",
    "pendencia": "Pergunta",
    "passagem": "Passagem",
    "ausencia": "Cobertura",
}
PLURAIS = {
    "tarefa": "tarefas",
    "caso": "casos",
    "cliente": "clientes",
    "lead": "possíveis clientes",
    "contrato": "contratos",
    "documento": "entregas para conferir",
    "pedido": "pedidos",
    "pendencia": "perguntas",
    "passagem": "passagens",
    "ausencia": "coberturas",
}
PRIMEIRO = (  # o que tem data vem antes
    *("prazo", "compromisso", "tarefa", "documento", "pedido", "pendencia", "passagem"),
    *("ausencia", "caso", "contrato", "lead", "cliente"),
)
SAIDAS = {
    "prazo": {
        "minuta_em_revisao": "minuta entregue, falta conferir e protocolar",
        "cumprido": "cumprido",
        "dispensado": "dispensado",
        "perdido": "marcado como perdido",
    },
    "tarefa": {"aguardando": "entregue, falta conferir", "feito": "feita"},
    "caso": {"suspenso": "suspenso", "encerrado": "encerrado"},
    "contrato": {"dispensado": "dispensado", "encerrado": "encerrado"},
    "documento": {"conferido": "conferido", "recusado": "voltou para corrigir"},
    "pedido": {"atendido": "atendido", "recusado": "recusado", "cancelado": "cancelado"},
    "pendencia": {"resolvida": "decidida"},
    "passagem": {"cancelada": "cancelada"},
    "lead": {"virou_cliente": "virou cliente", "perdido": "não fechou"},
}
DATAS = {
    "prazo": (("data_fatal", "possível fatal"), ("data_interna", "deixar pronto")),
    "tarefa": (("ate_quando", "até"),),
    "compromisso": (("quando", ""),),
    "pedido": (("ate_quando", "até"),),
}
TIRADAS = ("tirou da vista", "arquivou", "dispensou o prazo proposto", "saiu")
VOLTAS = ("trouxe de volta", "voltou do arquivo")
_CHEGA = ("publicacao", "chegada")


def periodo(con: sqlite3.Connection) -> tuple[date, date]:
    """Ontem. Depois do fim de semana ou do feriado, desde o último dia útil: nada se perde."""
    ontem = hoje() - timedelta(days=1)
    de, feriados = ontem, contagem.feriados_de(con, None)
    while contagem.nao_util(de, feriados) and (ontem - de).days < 10:
        de -= timedelta(days=1)
    return de, ontem


def _data(valor: str | None) -> str:
    if not valor:
        return "sem data"
    hora = f", {valor[11:16]}" if len(valor) > 10 else ""
    return f"{valor[8:10]}/{valor[5:7]}/{valor[:4]}{hora}"


def _lista(valor: Any) -> list[str]:
    return valor if isinstance(valor, list) else [valor] if valor else []


def _campos(x: sqlite3.Row, coluna: str) -> dict[str, Any]:
    """O evento de registro guarda os campos por dentro; o de mudança, um a um."""
    dados = json.loads(x[coluna]) if x[coluna] else {}
    dentro = dados.get("campos")
    return {**dados, **dentro} if isinstance(dentro, dict) else dados


def _como_estava(con: sqlite3.Connection, notas: dict[str, dict[str, Any]], fim: str) -> None:
    """Desfaz, na leitura, o que mudou depois: o boletim de um dia não muda com o tempo."""
    for x in con.execute(
        "SELECT nota_id, antes_json, depois_json FROM evento WHERE quando >= ? "
        "AND nota_id IN (SELECT value FROM json_each(?)) AND depois_json IS NOT NULL "
        "ORDER BY id DESC",
        (fim, json.dumps(list(notas))),
    ):
        n, antes = notas[x["nota_id"]], _campos(x, "antes_json")
        for campo in _campos(x, "depois_json"):
            if campo == "titulo" and antes.get(campo):
                n["titulo"] = antes[campo]
            elif campo in antes:
                n["campos"][campo] = antes[campo]


class _Boletim:
    def __init__(self, con: sqlite3.Connection, ator: Ator, de: date, ate: date) -> None:
        self.con, self.ator = con, ator
        self.inicio, self.fim = comeco_do_dia(de), comeco_do_dia(ate + timedelta(days=1))
        self.gente = pessoas.nomes(con)
        self.ias = {x["id"] for x in con.execute("SELECT id FROM pessoa WHERE papel = 'agente'")}
        self.itens: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.reservados: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.chegou: dict[str, int] = defaultdict(int)
        self.dias: set[str] = set()

    def ler(self) -> dict[str, Any]:
        eventos: dict[str, list[sqlite3.Row]] = defaultdict(list)
        notas: dict[str, dict[str, Any]] = {}
        for x in self.con.execute(
            "SELECT e.*, n.tipo, n.titulo, n.campos_json, n.visibilidade, n.caso_id "
            "FROM evento e JOIN nota n ON n.id = e.nota_id WHERE e.quando >= ? AND e.quando < ? "
            "AND n.tipo IN (SELECT value FROM json_each(?)) ORDER BY e.id",
            (self.inicio, self.fim, json.dumps([*GENTE, *_CHEGA])),
        ):
            eventos[x["nota_id"]].append(x)
            if x["nota_id"] not in notas:
                notas[x["nota_id"]] = {
                    **{c: x[c] for c in ("tipo", "titulo", "visibilidade", "caso_id")},
                    "id": x["nota_id"],
                    "campos": json.loads(x["campos_json"]),
                }
        _como_estava(self.con, notas, self.fim)
        self.casos = self._dos_casos({n["caso_id"] for n in notas.values() if n["caso_id"]})
        visiveis = self._visiveis(list(notas))
        for i, n in notas.items():
            n["visivel"] = i in visiveis
            if n["tipo"] in _CHEGA:
                self._que_chegou(n, eventos[i])
            elif n["visivel"] or n["visibilidade"] == "escritorio":  # a particular nem se conta
                self._mover(n, eventos[i])
        return self._montar()

    def _visiveis(self, ids: list[str]) -> set[str]:
        """Inclui as tiradas: quem via a tarefa tem de saber que ela saiu."""
        vistas: set[str] = set()
        for tirada in (False, True):
            clausula, q = clausula_visivel(self.ator, tirada=tirada)
            vistas |= {
                x["id"]
                for x in self.con.execute(
                    f"SELECT n.id FROM nota n WHERE n.id IN (SELECT value FROM json_each(:ids)) "
                    f"AND {clausula}",
                    {**q, "ids": json.dumps(ids)},
                )
            }
        return vistas

    def _dos_casos(self, ids: set[str]) -> dict[str, dict[str, Any]]:
        """Só os casos do dia, e só os que a pessoa vê: o nome dos outros não sai daqui."""
        clausula, q = clausula_visivel(self.ator)
        return {
            x["id"]: {"titulo": x["titulo"], **json.loads(x["campos_json"])}
            for x in self.con.execute(
                "SELECT n.id, n.titulo, n.campos_json FROM nota n "
                f"WHERE n.id IN (SELECT value FROM json_each(:ids)) AND {clausula}",
                {**q, "ids": json.dumps(list(ids))},
            )
        }

    def _que_chegou(self, n: dict[str, Any], eventos: list[sqlite3.Row]) -> None:
        novo = next((x for x in eventos if x["acao"] == "registrou"), None)
        if not novo or not n["visivel"]:
            return
        self.dias.add(local(novo["quando"])[:10])
        self.chegou[n["tipo"]] += 1
        if (n["campos"].get("destino") or n["campos"].get("situacao")) == "nova":
            self.chegou["sem_destino"] += 1

    def _por(self, x: sqlite3.Row, para: str) -> str:
        quem = x["pessoa_id"]
        if quem in self.ias:
            return f"a IA {self.gente[quem]}"
        proprio = "você" if para == self.ator.pessoa_id else "a própria pessoa"
        nome = proprio if quem == para else self.gente.get(quem, "Prumo")
        return nome + (", pela IA" if x["via"] == "ia" else "")

    def _por_algo(
        self, n: dict[str, Any], para: str, movimento: str, x: sqlite3.Row, papel: str, detalhe: str
    ) -> None:
        if para not in self.gente:
            return
        self.dias.add(local(x["quando"])[:10])
        if not n["visivel"]:
            self.reservados[para][movimento] += 1
            return
        caso = self.casos.get(n["caso_id"] or "", {})
        titulo = n["titulo"].removeprefix(f"{NOMES[n['tipo']]}: ")
        self.itens[para].append(
            {
                "id": n["id"],
                "tipo": n["tipo"],
                "movimento": movimento,
                "o_que": f"{NOMES[n['tipo']]}: {titulo}",
                "papel": papel,
                "caso": caso.get("titulo", "") if n["tipo"] != "caso" else "",
                "caso_id": n["caso_id"],
                "cliente": caso.get("cliente") or n["campos"].get("cliente"),
                "detalhe": detalhe,
                "por": self._por(x, para),
                "de_outro": x["pessoa_id"] != para,
                "quando": local(x["quando"]),
            }
        )

    def _mover(self, n: dict[str, Any], eventos: list[sqlite3.Row]) -> None:
        """O saldo do dia de um item: o que era antes do primeiro evento contra o que ficou."""
        tipo, agora, era = n["tipo"], n["campos"], {}
        if tipo == "passagem" and agora.get("situacao") == "confirmada":
            return  # já aparece o próprio item, que mudou de mãos
        ultimo: dict[str, sqlite3.Row] = {}
        for x in eventos:
            antes = _campos(x, "antes_json")
            for campo in _campos(x, "depois_json"):
                era.setdefault(campo, antes.get(campo))
                ultimo[campo] = x
        nasceu = next((x for x in eventos if x["acao"] == "registrou"), None)
        marcos = [x for x in eventos if x["acao"].startswith((*TIRADAS, *VOLTAS))]
        saidas = SAIDAS.get(tipo, {})
        campo_situacao = "etapa" if tipo == "lead" else "situacao"
        situacao, antes_disso = agora.get(campo_situacao), era.get(campo_situacao)
        terminou = situacao in saidas and situacao != antes_disso and campo_situacao in ultimo
        reabriu = antes_disso in saidas and campo_situacao in ultimo and situacao not in saidas

        for ordem, (campo, papel) in enumerate(GENTE[tipo].items()):
            depois = _lista(agora.get(campo))
            tinha = _lista(era[campo]) if campo in era else depois
            for p in depois:
                if p not in tinha and not (nasceu and terminou):
                    self._por_algo(n, p, ENTROU, ultimo[campo], papel, self._data_de(n))
            for p in tinha:
                if p not in depois:
                    novo = self.gente.get(depois[0], "") if depois and not ordem else ""
                    dito = f"passou para {novo}" if novo else "não está mais no seu nome"
                    self._por_algo(n, p, SAIU, ultimo[campo], papel, dito)
            if ordem and tipo == "caso":
                continue  # o que acontece com o caso conta para quem responde por ele
            for p in depois:
                if terminou:
                    self._por_algo(n, p, SAIU, ultimo[campo_situacao], papel, saidas[situacao])
                elif reabriu and p in tinha:
                    self._por_algo(
                        n, p, ENTROU, ultimo[campo_situacao], papel, f"reaberto; {self._data_de(n)}"
                    )
                if marcos:
                    fora = marcos[-1]["acao"].startswith(TIRADAS)
                    dito = "tirado da lista" if fora else "de volta à lista"
                    self._por_algo(n, p, SAIU if fora else ENTROU, marcos[-1], papel, dito)
                if nasceu or p not in tinha or terminou:
                    continue
                for data, nome in DATAS.get(tipo, ()):
                    if data in ultimo and era[data] != agora.get(data):
                        dito = f"{nome} de {_data(era[data])} para {_data(agora.get(data))}"
                        self._por_algo(n, p, MUDOU, ultimo[data], papel, dito.strip())

    def _data_de(self, n: dict[str, Any]) -> str:
        c = n["campos"]
        for data, nome in DATAS.get(n["tipo"], ()):
            if c.get(data):
                sem_ok = n["tipo"] == "prazo" and c.get("situacao") == "cadastrado"
                return f"{nome} {_data(c[data])}".strip() + (", a conferir" if sem_ok else "")
        if n["tipo"] == "ausencia":
            return f"{_data(c.get('inicio'))} a {_data(c.get('fim'))}"
        return ""

    def _montar(self) -> dict[str, Any]:
        eu = self.ator.pessoa_id
        quem = {*self.itens, *self.reservados}
        pessoas_ = []
        for p in sorted(quem, key=lambda p: (p != eu, p in self.ias, self.gente[p].casefold())):
            itens = _juntar(self.itens.get(p, []))
            pessoas_.append(
                {
                    "id": p,
                    "nome": self.gente[p],
                    "eu": p == eu,
                    "ia": p in self.ias,
                    "itens": itens,
                    "reservados": dict(self.reservados.get(p, {})),
                    "conta": {
                        m: sum(x.get("quantos", 1) for x in itens if x["movimento"] == m)
                        + self.reservados.get(p, {}).get(m, 0)
                        for m in MOVIMENTOS
                    },
                }
            )
        return {
            "pessoas": pessoas_,
            "chegou": dict(self.chegou),
            "dias": sorted(self.dias),
            "titulo": dizer_dias(sorted(self.dias)),
        }


def _juntar(itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Quem importou 300 casos não vai ler 300 linhas: uma, com a conta e quem trouxe."""
    grupos: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for x in sorted(
        itens, key=lambda x: (MOVIMENTOS.index(x["movimento"]), PRIMEIRO.index(x["tipo"]))
    ):
        um_a_um = x["tipo"] in SEMPRE_UM_A_UM
        chave = (x["movimento"], x["tipo"], x["papel"], x["por"], x["id"] if um_a_um else "")
        grupos[chave].append(x)
    r = []
    for g in grupos.values():
        if len(g) <= JUNTAR:
            r += g
            continue
        o_que = f"{len(g)} {PLURAIS[g[0]['tipo']]}"
        r.append({**g[0], "id": "", "o_que": o_que, "caso": "", "detalhe": "", "quantos": len(g)})
    return r


def dizer_dias(dias: list[str]) -> str:
    """'sexta, 25/12/2026', ou 'de sexta, 25/12/2026, a domingo, 27/12/2026'."""
    ditos = [f"{DIAS[date.fromisoformat(d).weekday()]}, {_data(d)}" for d in dias]
    return f"de {ditos[0]}, a {ditos[-1]}" if len(ditos) > 1 else "".join(ditos)


def contar(conta: dict[str, int]) -> str:
    """'entraram 3, saiu 1, mudou 1 data'."""
    ditos = [
        ("entrou", "entraram", conta[ENTROU], ""),
        ("saiu", "saíram", conta[SAIU], ""),
        ("mudou", "mudaram", conta[MUDOU], " data" if conta[MUDOU] == 1 else " datas"),
    ]
    return ", ".join(f"{um if n == 1 else mais} {n}{x}" for um, mais, n, x in ditos if n)


def dizer_reservado(n: int) -> str:
    """Não diz se é sigiloso ou só de outra pessoa: dizer já contaria (R-399)."""
    return "1 item que só vê quem é do caso" if n == 1 else f"{n} itens que só vê quem é do caso"


def do_que_chegou(chegou: dict[str, int]) -> str:
    """'12 publicações e 1 mensagem; 3 ainda sem destino'."""
    p, m = chegou.get("publicacao", 0), chegou.get("chegada", 0)
    ditos = [f"{p} {'publicação' if p == 1 else 'publicações'}"] if p else []
    ditos += [f"{m} {'outro item' if m == 1 else 'outros itens'}"] if m else []
    sem = chegou.get("sem_destino", 0)
    return " e ".join(ditos) + (f"; {sem} ainda sem destino" if sem else "")


def ler(con: sqlite3.Connection, ator: Ator, de: date, ate: date) -> dict[str, Any]:
    return _Boletim(con, ator, de, ate).ler()


def do_dia(con: sqlite3.Connection, ator: Ator) -> dict[str, Any] | None:
    """O do dia anterior, para a abertura, o painel e o e-mail. Sem atividade, não há boletim."""
    if ator.papel == "agente":
        return None
    de, ate = periodo(con)
    r = ler(con, ator, de, ate)
    if not r["dias"]:
        return None
    eu = next((p for p in r["pessoas"] if p["eu"]), None)
    return {
        "titulo": r["titulo"],
        "eu": eu,
        "meu": contar(eu["conta"]) if eu else "",
        "equipe": [
            {"nome": p["nome"], "dito": contar(p["conta"])} for p in r["pessoas"] if not p["eu"]
        ],
        "chegou": do_que_chegou(r["chegou"]),
        "pedido": {"tipo": "boletim", "de": de.isoformat(), "ate": ate.isoformat()},
    }
