"""Relatórios por período: o que foi feito, a carteira, a equipe e os clientes (R-297 a R-299).

Sai do que ficou registrado no trabalho de todo dia: ninguém preenche nada a mais. O mesmo
resultado serve à conversa, à página de imprimir e à planilha, para nenhum número divergir. Toda
leitura passa por `clausula_visivel`: cada um só conta o que pode ver.
"""

import csv
import io
import json
import re
import sqlite3
from calendar import monthrange
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from functools import cached_property
from pathlib import Path
from typing import Any

from prumo import boletim, caderno, consultas, db, esforco, painel, pessoas, provisao
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Invalido, SemPermissao
from prumo.levar import celula
from prumo.relogio import agora, comeco_do_dia, hoje, local

TIPOS = {
    "boletim": "Boletim de atividades",
    "andamento": "O que foi feito",
    "carteira": "Casos por área, pessoa e cliente",
    "equipe": "Como vai a equipe",
    "clientes": "Quanto cada cliente exige",
    "risco": "Risco dos processos",
}
CAMPOS = ("tipo", "cliente", "caso", "quem", "de", "ate")
EXEMPLO = 'Ex.: {"tipo": "andamento", "cliente": "Célia Prado", "de": "2026-11"}.'
MAX_DIAS = 366
PARADO = 30  # dias sem ninguém mexer num caso ativo
COM_COLUNAS = ("risco", "equipe")  # cada parte com as suas
CORTE = 200  # do teor da publicação e da notícia, na linha

COLUNAS = {
    "andamento": ("Data", "O quê", "Cliente", "Caso", "Processo", "Quem", "Detalhe"),
    "carteira": (
        *("", "Ativos", "Suspensos", "Encerrados", "Novos no período"),
        *("Processos", "Prazos em aberto", f"Ativos parados há {PARADO} dias"),
    ),
    "equipe": (
        *("Pessoa", "Prazos cumpridos", "No último dia", "Prazos perdidos", "Tarefas feitas"),
        *("Feitas com atraso", "Compromissos", "Prazos em aberto", "Vencidos"),
        *("Tarefas em aberto", "Atrasadas", "Travados"),
    ),
    "risco": provisao.GERAL,
    "boletim": ("O que houve", "Item", "Como", "Detalhe", "Caso", "Quem registrou", "Quando"),
}


# ---------------------------------------------------------------- o pedido


def _recusar(o_que: str, dica: str = EXEMPLO) -> Invalido:
    return Invalido(o_que, dica, regra="R-297")


def _dia(valor: Any, campo: str) -> date:
    """AAAA-MM-DD, ou só AAAA-MM: em `de` é o primeiro dia do mês, em `ate`, o último."""
    texto = str(valor).strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}", texto):
            ano, mes = int(texto[:4]), int(texto[5:])
            return date(ano, mes, 1 if campo == "de" else monthrange(ano, mes)[1])
        return date.fromisoformat(texto)
    except ValueError:
        raise _recusar(
            f"Não entendi `{campo}`: {texto[:20]}.", "Use AAAA-MM-DD, ou AAAA-MM para o mês todo."
        ) from None


def _periodo(p: dict[str, Any]) -> tuple[date, date]:
    """Sem nada, o mês corrente. Só `de` com um mês, aquele mês; com um dia, dali até hoje."""
    if not p.get("de"):
        ate = _dia(p["ate"], "ate") if p.get("ate") else hoje()
        de = ate.replace(day=1)
    else:
        de = _dia(p["de"], "de")
        so_mes = len(str(p["de"]).strip()) == 7
        ate = _dia(p.get("ate") or (p["de"] if so_mes else hoje().isoformat()), "ate")
    if de > ate:
        raise _recusar("O período termina antes de começar.", "Confira `de` e `ate`.")
    if (ate - de).days >= MAX_DIAS:
        raise _recusar("O período passa de um ano.", "Peça um ano de cada vez.")
    return de, ate


def conferir(con: sqlite3.Connection, ator: Ator, pedido: dict[str, Any]) -> dict[str, Any]:
    """O pedido limpo: nomes viram ids, e o período, datas. É o que vai no endereço da página."""
    if ator.papel == "agente":
        raise SemPermissao("Relatório é de pessoa.", "O seu trabalho está em `onde_estamos`.")
    p = {k: v for k, v in (pedido or {}).items() if v not in (None, "", [])}
    if estranhos := sorted(set(p) - set(CAMPOS)):
        raise _recusar(
            f"Não conheço: {', '.join(estranhos)[:80]}.", f"Campos: {', '.join(CAMPOS)}. {EXEMPLO}"
        )
    tipo = p.get("tipo") or "andamento"
    if tipo not in TIPOS:
        raise _recusar(
            f"Não há relatório '{str(tipo)[:40]}'.", f"`tipo`: {', '.join(TIPOS)}. {EXEMPLO}"
        )
    if tipo == "boletim" and not p.get("de") and not p.get("ate"):
        de, ate = boletim.periodo(con)
    else:
        de, ate = _periodo(p)
    if tipo == "boletim" and (ate - de).days >= boletim.MAX_DIAS:
        raise _recusar(
            f"O boletim cobre até {boletim.MAX_DIAS} dias.",
            "Para mais tempo, peça o que foi feito: tipo `andamento`.",
        )
    if tipo == "risco":  # um mês por vez: é a fotografia dele, comparada com a do anterior
        provisao.exigir(ator)
        if ate.replace(day=1) > hoje():
            raise _recusar("Este mês ainda não chegou.", "Peça um mês que já começou.")
        de, ate = ate.replace(day=1), ate.replace(day=monthrange(ate.year, ate.month)[1])
    if tipo == "clientes":
        if ator.papel not in painel.PAPEIS:
            raise SemPermissao(
                "Quanto cada cliente exige é dos sócios e da controladoria.",
                "O que foi feito para um cliente, sim: peça `andamento`.",
                regra="R-355",
            )
        if fora := [c for c in ("caso", "quem") if c in p]:
            raise _recusar(
                f"Este relatório é por cliente, e não por {' ou '.join(fora)}.",
                "Mande só `cliente`, `de` e `ate`.",
            )
    limpo = {"tipo": tipo, "de": de.isoformat(), "ate": ate.isoformat()}
    for campo in ("cliente", "caso"):
        if campo in p:
            limpo[campo] = caderno.achar(con, ator, str(p[campo]), (campo,), parecido=True)["id"]
    if quem := p.get("quem"):
        limpo["quem"] = ator.pessoa_id if quem == consultas.EU else pessoas.resolver(con, str(quem))
    so_os_seus = tipo == "equipe" and ator.papel not in painel.PAPEIS
    if so_os_seus and limpo.setdefault("quem", ator.pessoa_id) != ator.pessoa_id:
        raise SemPermissao(
            "Os números de um colega são dos sócios e da controladoria.",
            "Os seus, sim: peça sem dizer de quem.",
            regra="R-299",
        )
    return limpo


# ---------------------------------------------------------------- a leitura


class Leitura:
    """As notas do pedido, já com caso, cliente, processo e pessoa ditos pelo nome."""

    def __init__(self, con: sqlite3.Connection, ator: Ator, p: dict[str, Any]) -> None:
        self.con, self.ator, self.p = con, ator, p
        self.gente = pessoas.nomes(con)
        self.destaque = ""  # a frase que resume o relatório, quando há uma
        self.nomes: dict[str, str] = {}
        self.casos: dict[str, dict[str, Any]] = {}
        clausula, q = clausula_visivel(ator)
        for x in con.execute(
            "SELECT n.id, n.tipo, n.titulo, n.campos_json, n.criada_em, n.atualizada_em "
            f"FROM nota n WHERE n.tipo IN ('caso', 'cliente', 'processo') AND {clausula}",
            q,
        ):
            self.nomes[x["id"]] = x["titulo"]
            campos = json.loads(x["campos_json"])
            if x["tipo"] == "caso":
                self.casos[x["id"]] = {**dict(x), "campos": campos}
            elif x["tipo"] == "processo":
                self.nomes[x["id"]] = campos["numero"]

    def notas(self, tipo: str, onde: str = "1", **valores: Any) -> list[dict[str, Any]]:
        """As visíveis de um tipo, no recorte de cliente e caso do pedido."""
        clausula, q = clausula_visivel(self.ator)
        r = []
        for x in self.con.execute(
            "SELECT n.id, n.titulo, n.campos_json, n.caso_id, n.criada_em, n.atualizada_em, "
            # quando chegou à situação de agora; o que a planilha importada já trouxe pronto, não
            "coalesce((SELECT max(e.quando) FROM evento e WHERE e.nota_id = n.id AND "
            " json_extract(e.antes_json, '$.situacao') != json_extract(e.depois_json, '$.situacao')"
            " AND json_extract(e.depois_json, '$.situacao') = "
            " json_extract(n.campos_json, '$.situacao')), CASE WHEN NOT EXISTS (SELECT 1 "
            " FROM importacao_item i WHERE i.nota_id = n.id AND i.criou) THEN n.criada_em END"
            f") AS desde FROM nota n WHERE n.tipo = :tipo AND {clausula} AND ({onde}) "
            "ORDER BY n.rowid",
            {**q, "tipo": tipo, **valores},
        ):
            n = {**dict(x), "tipo": tipo, "campos": json.loads(x["campos_json"])}
            if self._cabe(n):
                r.append(n)
        return r

    def _cabe(self, n: dict[str, Any]) -> bool:
        caso = self.casos.get(n["caso_id"] or n["campos"].get("caso") or "")
        if (c := self.p.get("caso")) and (not caso or caso["id"] != c):
            return False
        do_caso = caso["campos"].get("cliente") if caso else None
        cliente = self.p.get("cliente")
        return not cliente or cliente in (do_caso, n["campos"].get("cliente"))

    def de(self, *quem: str | None) -> bool:
        return self.p.get("quem") in (None, *quem)

    def do_caso(self, n: dict[str, Any], campo: str) -> str | None:
        caso = self.casos.get(n["caso_id"] or "")
        return caso["campos"].get(campo) if caso else None

    def cliente_de(self, n: dict[str, Any]) -> str | None:
        return self.do_caso(n, "cliente") or n["campos"].get("cliente")

    @cached_property
    def entregas(self) -> dict[str, list[dict[str, Any]]]:
        return esforco.entregas(self)

    @cached_property
    def _protocolos(self) -> dict[str, str]:
        clausula, q = clausula_visivel(self.ator)
        return {
            d["trabalho"]: d["dia"]
            for d in self.con.execute(
                "SELECT json_extract(n.campos_json, '$.trabalho') AS trabalho, "
                "max(json_extract(n.campos_json, '$.protocolado_em')) AS dia FROM nota n "
                "WHERE n.tipo = 'documento' "
                "AND json_extract(n.campos_json, '$.papel') = 'comprovante' "
                "AND json_extract(n.campos_json, '$.situacao') != 'recusado' "
                f"AND {clausula} GROUP BY 1",
                q,
            )
        }

    def encerrados(self, tipo: str, situacao: str) -> list[dict[str, Any]]:
        """O que chegou a esta situação no período, com o dia em que foi de fato: o do protocolo;
        o da entrega, se alguém conferiu depois; ou o de quem concluiu."""
        r = []
        onde = "json_extract(n.campos_json, '$.situacao') = :situacao AND n.atualizada_em >= :de"
        inicio = comeco_do_dia(date.fromisoformat(self.p["de"]))
        for n in self.notas(tipo, onde, situacao=situacao, de=inicio):
            n["protocolado"] = self._protocolos.get(n["id"])
            entregue = self._entregue(n) if tipo == "tarefa" else None
            passou = entregue and entregue["revisor"] and local(entregue["criada_em"])[:10]
            n["dia"] = n["protocolado"] or passou or (local(n["desde"])[:10] if n["desde"] else "")
            if self._no_periodo(n["dia"]):
                r.append(n)
        return r

    def feitas(self) -> list[dict[str, Any]]:
        """As tarefas feitas. A entregue que espera conferência também é trabalho feito (R-354)."""
        esperando = [n for n in self.encerrados("tarefa", "aguardando") if self._a_conferir(n)]
        return self.encerrados("tarefa", "feito") + [{**n, "a_conferir": True} for n in esperando]

    def minutas(self) -> list[dict[str, Any]]:
        """Prazo com a peça escrita no período e ainda sem protocolo."""
        r = []
        for n in self.abertos("prazo"):
            entregue = self._entregue(n)
            if entregue and self._no_periodo(dia := local(entregue["criada_em"])[:10]):
                r.append({**n, "dia": dia, "a_conferir": self._a_conferir(n)})
        return r

    def abertos(self, tipo: str) -> list[dict[str, Any]]:
        onde = "json_extract(n.campos_json, '$.situacao') IN (SELECT value FROM json_each(:a))"
        return self.notas(tipo, onde, a=json.dumps(consultas.LISTAS[tipo].abertas))

    def _no_periodo(self, dia: str) -> bool:
        return self.p["de"] <= dia <= self.p["ate"]

    def _entregue(self, n: dict[str, Any]) -> dict[str, Any] | None:
        """A última versão, se não voltou para corrigir."""
        ultima = (self.entregas.get(n["id"]) or [None])[-1]
        return ultima if ultima and ultima["situacao"] != "recusado" else None

    def _a_conferir(self, n: dict[str, Any]) -> bool:
        ultima = self._entregue(n)
        return bool(ultima and ultima["revisor"] and ultima["situacao"] == "recebido")

    def linha(self, dia: str, o_que: str, n: dict[str, Any], quem: str | None, detalhe: str = ""):
        c = n["campos"]
        return (
            dia,
            o_que,
            self.nomes.get(self.cliente_de(n) or "", ""),
            self.nomes.get(n["caso_id"] or c.get("caso") or "", ""),
            self.nomes.get(c.get("processo") or "", ""),
            self.gente.get(quem or "", ""),
            detalhe,
        )


def _curto(texto: str) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= CORTE else texto[:CORTE].rsplit(" ", 1)[0] + "…"


def br(data: str | None) -> str:
    return f"{data[8:10]}/{data[5:7]}/{data[:4]}" if data else ""


# ---------------------------------------------------------------- os três


def _andamento(x: Leitura) -> list[tuple[str, list[tuple]]]:
    de, ate, dia = x.p["de"], x.p["ate"], hoje().isoformat()
    prazos = [
        x.linha(
            n["dia"],
            n["campos"]["descricao"],
            n,
            n["campos"].get("responsavel"),
            ("protocolado; " if n["protocolado"] else "")
            + f"vencia em {br(n['campos'].get('data_fatal'))}",
        )
        for n in x.encerrados("prazo", "cumprido")
        if x.de(n["campos"].get("responsavel"))
    ]
    tarefas = [
        x.linha(
            n["dia"],
            n["campos"]["o_que"],
            n,
            n["campos"].get("quem"),
            "a conferir" if n.get("a_conferir") else "protocolado" if n["protocolado"] else "",
        )
        for n in x.feitas()
        if x.de(n["campos"].get("quem"))
    ]
    minutas = [
        x.linha(
            n["dia"],
            n["campos"]["descricao"],
            n,
            n["campos"].get("responsavel"),
            ("a conferir; " if n["a_conferir"] else "falta protocolar; ")
            + f"vence em {br(n['campos'].get('data_fatal'))}",
        )
        for n in x.minutas()
        if x.de(n["campos"].get("responsavel"))
    ]
    saiu = (
        "coalesce(json_extract(n.campos_json, '$.data'), "
        "json_extract(n.campos_json, '$.disponibilizada_em'), substr(n.criada_em, 1, 10))"
    )
    publicacoes = []
    for n in x.notas("publicacao", f"{saiu} BETWEEN :de AND :ate", de=de, ate=ate):
        c, quem = n["campos"], x.do_caso(n, "responsavel")
        if c["destino"] != "descartada" and x.de(quem, x.do_caso(n, "controlador")):
            data = c.get("data") or c.get("disponibilizada_em") or local(n["criada_em"])[:10]
            publicacoes.append(
                x.linha(data, _curto(c["teor"]), n, quem, consultas.rotulo(c["destino"]))
            )
    marcado = "substr(json_extract(n.campos_json, '$.quando'), 1, 10)"
    agenda = [
        x.linha(n["campos"]["quando"][:10], n["campos"]["o_que"], n, n["campos"].get("dono"), d)
        for n in x.notas("compromisso", f"{marcado} BETWEEN :de AND :ate", de=de, ate=min(ate, dia))
        if x.de(n["campos"].get("dono"))
        for d in [_hora_e_local(n["campos"])]
    ]
    noticias = [
        x.linha(quando, _curto(n["campos"]["texto"]), n, quem)
        for n in x.notas("noticia", "json_extract(n.campos_json, '$.situacao') = 'aprovada'")
        if (quando := n["campos"].get("enviada_em") or n["campos"].get("aprovada_em") or "")
        and de <= quando <= ate
        and x.de(quem := n["campos"].get("aprovada_por"))
    ]
    return [
        ("Prazos cumpridos", prazos),
        *([("Minutas prontas, ainda sem protocolo", minutas)] if minutas else []),
        ("Tarefas feitas", tarefas),
        ("Audiências, reuniões e atendimentos", agenda),
        ("Publicações", publicacoes),
        ("Notícias ao cliente", noticias),
        ("Daqui para a frente", _pela_frente(x, dia, marcado)),
    ]


def _hora_e_local(c: dict[str, Any]) -> str:
    hora = c["quando"][11:16]
    return ", ".join(p for p in (f"às {hora}" if hora else "", c.get("local")) if p)


def _pela_frente(x: Leitura, dia: str, marcado: str) -> list[tuple]:
    r = [
        x.linha(c.get("data_fatal") or "", c["descricao"], n, c.get("responsavel"), "prazo")
        for n in x.abertos("prazo")
        if x.de((c := n["campos"]).get("responsavel"))
    ]
    r += [
        x.linha(c["quando"][:10], c["o_que"], n, c.get("dono"), _hora_e_local(c))
        for n in x.notas("compromisso", f"{marcado} > :dia", dia=dia)
        if x.de((c := n["campos"]).get("dono"))
    ]
    return r


def _carteira(x: Leitura) -> list[tuple[str, list[tuple]]]:
    limite = (datetime.fromisoformat(agora()) - timedelta(days=PARADO)).isoformat()
    clausula, q = clausula_visivel(x.ator)
    mexeu, processos, prazos = {}, {}, {}
    for n in x.con.execute(
        "SELECT n.caso_id, max(n.atualizada_em) AS mexeu, sum(n.tipo = 'processo') AS processos, "
        "sum(n.tipo = 'prazo' AND json_extract(n.campos_json, '$.situacao') IN "
        f"(SELECT value FROM json_each(:abertos))) AS prazos FROM nota n WHERE {clausula} "
        "AND n.caso_id IS NOT NULL GROUP BY n.caso_id",
        {**q, "abertos": json.dumps(consultas.LISTAS["prazo"].abertas)},
    ):
        mexeu[n["caso_id"]] = n["mexeu"]
        processos[n["caso_id"]], prazos[n["caso_id"]] = n["processos"], n["prazos"]
    de, ate = x.p["de"], x.p["ate"]
    trazidos = {
        n["nota_id"] for n in x.con.execute("SELECT nota_id FROM importacao_item WHERE criou")
    }
    linhas = []
    for i, caso in x.casos.items():
        c = caso["campos"]
        if x.p.get("caso") not in (None, i) or x.p.get("cliente") not in (None, c.get("cliente")):
            continue
        if not x.de(c.get("responsavel")):
            continue
        ativo = c["situacao"] == "ativo"
        conta = [int(c["situacao"] == s) for s in ("ativo", "suspenso", "encerrado")]
        conta += [int(i not in trazidos and de <= local(caso["criada_em"])[:10] <= ate)]
        conta += [processos.get(i, 0), prazos.get(i, 0)]
        conta += [int(ativo and max(mexeu.get(i, ""), caso["atualizada_em"]) < limite)]
        linhas.append((c, conta))

    def por(nome: Any) -> list[tuple]:
        grupos: dict[str, list[int]] = {}
        for c, conta in linhas:
            soma = grupos.setdefault(nome(c), [0] * len(conta))
            grupos[nome(c)] = [a + b for a, b in zip(soma, conta, strict=True)]
        # sem área ou sem responsável, por último: é o que falta arrumar
        return [
            (g, *n) for g, n in sorted(grupos.items(), key=lambda y: (y[0][:4] == "Sem ", -y[1][0]))
        ]

    return [
        ("Total", por(lambda c: "Todos os casos")),
        ("Por área", por(_area)),
        ("Por responsável", por(lambda c: x.gente.get(c.get("responsavel"), "Sem responsável"))),
        ("Por cliente", por(lambda c: x.nomes.get(c.get("cliente") or "", "Sem cliente"))),
    ]


def _area(c: dict[str, Any]) -> str:
    """ "cível" e "Cível" são a mesma área."""
    area = " ".join((c.get("area") or "").split())
    return area[:1].upper() + area[1:].lower() if area else "Sem área"


def _equipe(x: Leitura) -> list[tuple]:
    dia = hoje().isoformat()
    n_colunas = len(COLUNAS["equipe"]) - 1
    conta: dict[str, list[int]] = {}

    def soma(quem: str | None, *colunas: int) -> None:
        linha = conta.setdefault(quem or "", [0] * n_colunas)
        for c in colunas:
            linha[c] += 1

    cumpridos, feitas = x.encerrados("prazo", "cumprido"), x.feitas()
    abertos = {t: x.abertos(t) for t in ("prazo", "tarefa")}
    for n in cumpridos:
        no_dia = n["dia"] >= n["campos"].get("data_fatal", "9999")
        soma(n["campos"].get("responsavel"), 0, *([1] if no_dia else []))
    for n in x.encerrados("prazo", "perdido"):
        soma(n["campos"].get("responsavel"), 2)
    for n in feitas:
        tarde = n["dia"] > (n["campos"].get("ate_quando") or "9999")
        soma(n["campos"].get("quem"), 3, *([4] if tarde else []))
    marcado = "substr(json_extract(n.campos_json, '$.quando'), 1, 10)"
    ate = min(x.p["ate"], dia)
    for n in x.notas("compromisso", f"{marcado} BETWEEN :de AND :ate", de=x.p["de"], ate=ate):
        soma(n["campos"].get("dono"), 5)
    for tipo, campo, base in (("prazo", "responsavel", 6), ("tarefa", "quem", 8)):
        lista = consultas.LISTAS[tipo]
        for n in abertos[tipo]:
            c = n["campos"]
            atrasado = (c.get(lista.data) or "9999") < dia
            travou = [10] if c.get("travou") else []
            soma(c.get(campo), base, *([base + 1] if atrasado else []), *travou)
    equipe = [p for p in pessoas.listar(x.con) if p["papel"] != "agente" or p["id"] in conta]
    vazia = [0] * n_colunas
    linhas = [(p["nome"], *conta.pop(p["id"], vazia)) for p in equipe if x.de(p["id"])]
    # o que ficou com quem saiu, ou com ninguém: some da equipe, não do relatório
    resto = [v for k, v in conta.items() if x.de(k)]
    if resto and not x.p.get("quem"):
        linhas.append(("Sem ninguém da equipe", *map(sum, zip(*resto, strict=True))))
    dela = {"prazo": "responsavel", "tarefa": "quem"}
    em_aberto = [n for t, c in dela.items() for n in abertos[t] if x.de(n["campos"].get(c))]
    prontos = [n for n in cumpridos + feitas if x.de(n["campos"].get(dela[n["tipo"]]))]
    etapas, x.destaque = esforco.onde_espera(x, em_aberto)
    tempos = esforco.quanto_leva(x, [n for n in prontos if not n.get("a_conferir")])
    return [
        ("Por pessoa", linhas),
        ("Onde o trabalho espera agora", etapas, esforco.ONDE_ESPERA),
        ("Quanto tempo leva, no período", tempos, esforco.QUANTO_LEVA),
    ]


def _boletim(x: Leitura) -> dict[str, Any]:
    """Por pessoa, a começar por quem pede. A página usa `pessoas`; a planilha, `partes`."""
    r = boletim.ler(x.con, x.ator, *(date.fromisoformat(x.p[c]) for c in ("de", "ate")))
    filtro = {k: x.p[c] for k, c in (("caso_id", "caso"), ("cliente", "cliente")) if c in x.p}
    gente = [p for p in r["pessoas"] if x.de(p["id"])]
    if filtro:  # de um caso só: o que a pessoa não vê não é dele, até onde ela sabe
        for p in gente:
            p["itens"] = [i for i in p["itens"] if all(i[k] == v for k, v in filtro.items())]
            p["reservados"] = {}
            p["conta"] = {
                m: sum(i["movimento"] == m for i in p["itens"]) for m in boletim.MOVIMENTOS
            }
        gente = [p for p in gente if p["itens"]]
    chegou = "" if filtro or "quem" in x.p else boletim.do_que_chegou(r["chegou"])
    for p in gente:
        p["dito"] = boletim.contar(p["conta"])
    partes = []
    for p in gente:
        linhas = [
            tuple(i[c] for c in ("movimento", "o_que", "papel", "detalhe", "caso", "por"))
            + (_dia_e_hora(i["quando"]),)
            for i in p["itens"]
        ]
        linhas += [(m, boletim.dizer_reservado(n), *[""] * 5) for m, n in p["reservados"].items()]
        partes.append((p["nome"], linhas))
    if chegou:
        partes.append(("O escritório", [("Chegou", chegou, *[""] * 5)]))
    quando = {"periodo": r["titulo"]} if gente or chegou else {}
    return {"partes": partes, "pessoas": gente, "chegou": chegou, **quando}


def _dia_e_hora(quando: str) -> str:
    return f"{br(quando[:10])} {quando[11:16]}"


FEITOS = {
    "andamento": _andamento,
    "carteira": _carteira,
    "equipe": _equipe,
    "clientes": esforco.por_cliente,
    "risco": provisao.relatorio,
}


def disponiveis(ator: Ator) -> dict[str, str]:
    """Os que a pessoa pode abrir: o de risco e o de clientes não são de todos (R-325, R-355)."""
    so_de = {"risco": provisao.PAPEIS, "clientes": painel.PAPEIS}
    return {t: n for t, n in TIPOS.items() if t not in so_de or ator.papel in so_de[t]}


def montar(banco: Path, ator: Ator, pedido: dict[str, Any]) -> dict[str, Any]:
    with db.leitura(banco) as con:
        p = conferir(con, ator, pedido)
        x = Leitura(con, ator, p)
        do_dia = _boletim(x) if p["tipo"] == "boletim" else {}
        partes = do_dia.pop("partes") if do_dia else FEITOS[p["tipo"]](x)
        do_que = [x.nomes.get(p[c], "") for c in ("cliente", "caso") if c in p]
        if "quem" in p:
            do_que.append(x.gente.get(p["quem"], "quem saiu da equipe"))
        nota = provisao.nota(x) if p["tipo"] == "risco" else ""
    if p["tipo"] == "andamento":
        partes = [(t, sorted(linhas, key=lambda y: y[0])) for t, linhas in partes]
    return {
        "pedido": p,
        "tipo": p["tipo"],
        "titulo": TIPOS[p["tipo"]],
        "sobre": " · ".join(do_que),
        "periodo": f"{br(p['de'])} a {br(p['ate'])}",
        "destaque": x.destaque,
        "colunas": esforco.colunas(ator) if p["tipo"] == "clientes" else COLUNAS[p["tipo"]],
        # a parte com colunas próprias as traz por último
        "partes": [
            {"titulo": t, "linhas": linhas, **({"colunas": c[0]} if c else {})}
            for t, linhas, *c in partes
        ],
        "nota": _nota(p, ator, nota),
        **do_dia,
    }


def clientes_que_mais_exigem(con: sqlite3.Connection, ator: Ator, quantos: int) -> dict[str, Any]:
    """Os do último mês, para o painel, e o pedido que abre o relatório inteiro."""
    p = {"tipo": "clientes", "de": (hoje() - timedelta(days=29)).isoformat()}
    p["ate"] = hoje().isoformat()
    return {"pedido": p, "itens": esforco.os_que_mais_exigem(Leitura(con, ator, p), quantos)}


def enxuto(r: dict[str, Any]) -> dict[str, Any]:
    """Para caber no celular: sem a coluna só de zeros e sem repetir o que já está no título. A
    planilha segue inteira."""
    if r["tipo"] == "boletim":
        return r
    if r["tipo"] in COM_COLUNAS:
        return {**r, "partes": [_sem_colunas_vazias(p, r["colunas"]) for p in r["partes"]]}
    if r["tipo"] == "andamento":
        fora = {2 if r["pedido"].get("cliente") else None, 3 if r["pedido"].get("caso") else None}
        fica = [i for i in range(len(r["colunas"])) if i not in fora]
    else:
        linhas = [x for p in r["partes"] for x in p["linhas"]]
        fica = [i for i in range(len(r["colunas"])) if i < 2 or any(x[i] for x in linhas)]
    partes = [
        {**p, "linhas": [tuple(x[i] for i in fica) for x in p["linhas"]]} for p in r["partes"]
    ]
    return {**r, "colunas": tuple(r["colunas"][i] for i in fica), "partes": partes}


def _sem_colunas_vazias(p: dict[str, Any], geral: tuple[str, ...]) -> dict[str, Any]:
    colunas = p.get("colunas") or geral
    fica = [i for i in range(len(colunas)) if i < 2 or any(x[i] for x in p["linhas"])]
    linhas = [tuple(x[i] for i in fica) for x in p["linhas"]]
    return {**p, "colunas": tuple(colunas[i] for i in fica), "linhas": linhas}


def opcoes(banco: Path, ator: Ator, tipo: str) -> tuple[list[tuple], list[tuple]]:
    """Os clientes e os colegas que a pessoa pode escolher na página."""
    clausula, q = clausula_visivel(ator)
    with db.leitura(banco) as con:
        clientes = con.execute(
            f"SELECT n.id, n.titulo FROM nota n WHERE n.tipo = 'cliente' AND {clausula} "
            "ORDER BY n.titulo COLLATE NOCASE",
            q,
        )
        gente = [(p["id"], p["nome"]) for p in pessoas.listar(con) if p["papel"] != "agente"]
        sem_gente = tipo == "clientes" or (
            tipo == "equipe" and ator.papel not in painel.PAPEIS  # os seus, e só
        )
        return [tuple(x) for x in clientes], [] if sem_gente else gente


def _nota(p: dict[str, Any], ator: Ator, propria: str = "") -> str:
    """O que os números não dizem: vai junto, para ninguém ler a mais."""
    partes = [propria] if propria else []
    if p["tipo"] == "boletim":
        partes.append(
            "Estranhou alguma coisa? Pergunte a quem registrou, ou peça à sua IA para corrigir. "
            "O que é reservado aparece só como número"
        )
    if p["tipo"] == "andamento":
        partes.append("Só o que foi registrado no Prumo. A última parte é de hoje em diante")
    if p["tipo"] == "carteira":
        partes.append(
            "Situação de hoje; só “novos” segue o período, sem os trazidos de outro sistema"
        )
    if p["tipo"] == "equipe":
        partes.append(
            "Por pessoa: até “compromissos”, o que aconteceu no período; dali em diante, a "
            "situação de hoje. Os dias são de calendário, não de trabalho: típico é o do meio, "
            "nem o mais rápido nem o mais lento. Tarefa entregue e à espera de conferência conta "
            "como feita. Serve para dividir o trabalho e ajudar quem travou, não para comparar "
            "pessoas"
        )
    if p["tipo"] == "clientes":
        partes.append(
            "Horas são só as que alguém informou, "
            "e entram quando o trabalho termina; “sem horas” diz quantos ficaram de fora"
        )
        if ator.papel == "socio":
            partes.append(
                "Honorários: a mensalidade do contrato pelos dias do período ou, sem ela, as "
                "parcelas de honorário contratual que vencem nele, sem êxito nem sucumbência. "
                "“Até” um valor por hora: falta a hora de algum trabalho, e o certo é menos"
            )
    if ator.papel != "socio":
        partes.append("Entra só o que você pode ver")
    return ". ".join(partes) + "."


# ---------------------------------------------------------------- planilha


def _csv(linhas: Iterable[Iterable[Any]]) -> bytes:
    """O Excel em português abre com dois cliques."""
    saida = io.StringIO(newline="")
    w = csv.writer(saida, delimiter=";")
    w.writerows([celula(v) for v in linha] for linha in linhas)
    return saida.getvalue().encode("utf-8-sig")


def planilha(r: dict[str, Any]) -> bytes:
    """Uma tabela só, com a parte na primeira coluna: dá para filtrar e somar."""
    if r["tipo"] in COM_COLUNAS:  # uma tabela embaixo da outra, cada uma com o seu cabeçalho
        juntas: list[Iterable[Any]] = []
        for parte in r["partes"]:
            juntas += [
                [parte["titulo"]],
                parte.get("colunas") or r["colunas"],
                *parte["linhas"],
                [],
            ]
        return _csv([*juntas, [r["nota"]]])
    colunas = [c or "Grupo" for c in r["colunas"]]
    com_data = r["colunas"][0] == "Data"
    linhas = [
        (parte["titulo"], br(x[0]) if com_data else x[0], *x[1:])
        for parte in r["partes"]
        for x in parte["linhas"]
    ]
    return _csv([("Parte", *colunas), *linhas])


def planilha_da_lista(banco: Path, ator: Ator, filtro: dict[str, Any]) -> bytes:
    """A lista inteira, sem páginas, com cliente e processo de cada item (R-298)."""
    with db.leitura(banco) as con:
        f = consultas.conferir(con, ator, filtro)
        x = Leitura(con, ator, {})
        r = consultas.rodar(con, ator, f, por_pagina=1_000_000)
    colunas = ("Título", "Cliente", "Caso", "Processo", "Quem", "Data", "Situação", "Detalhe", "id")
    linhas = []
    for i in r["itens"]:
        caso = x.casos.get(i["caso_id"] or "", {"campos": {}})
        linhas.append(
            (
                i["titulo"],
                x.nomes.get(i["cliente"] or caso["campos"].get("cliente") or "", ""),
                x.nomes.get(i["caso_id"] or "", ""),
                x.nomes.get(i["processo"] or "", ""),
                i["quem"],
                br(i["data"]),
                i["situacao"],
                i["detalhe"],
                i["id"],
            )
        )
    return _csv([colunas, *linhas])


def nome_do_arquivo(r: dict[str, Any]) -> str:
    """Só o tipo e o período: nome de cliente em Downloads aparece para quem passa."""
    return f"{r['tipo']}-{r['pedido']['de']}-a-{r['pedido']['ate']}.csv"
