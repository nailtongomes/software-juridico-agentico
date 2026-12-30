"""Listas do caderno por filtro: "prazos do Bruno até 5 dias", "propostas paradas há 7" (R-223).

O filtro é um dicionário curto, conferido aqui. Quem o escreve é a pessoa, na tela, ou a IA dela:
nunca vira SQL nem HTML. Toda lista passa por `clausula_visivel`, na hora da leitura.
"""

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from prumo import catalogo, contagem, etiquetas, pessoas, subtipos, visitas
from prumo.acesso import Ator, clausula_visivel
from prumo.caderno import achar, consulta_fts
from prumo.erros import Invalido
from prumo.relogio import agora, dizer_dia, hoje, local

EU, TODOS = "eu", "todos"
VENCIDOS, ABERTAS, TODAS = "vencidos", "abertas", "todas"
MAX_DIAS = 365
POR_PAGINA = 20


@dataclass(frozen=True)
class Lista:
    nome: str  # no plural, como a pessoa lê
    pessoas: tuple[str, ...]  # campos com a pessoa; "caso." olha o caso da nota
    data: str = ""  # campo da data que vence
    situacao: str = "situacao"  # campo da situação
    abertas: tuple[str, ...] = ()  # situações que ainda pedem algo; vazio: não tem situação


LISTAS = {
    "prazo": Lista(
        "Prazos processuais",
        ("responsavel",),
        "data_fatal",
        abertas=("cadastrado", "conferido", "em_elaboracao", "minuta_em_revisao"),
    ),
    "tarefa": Lista(
        "Prazos internos", ("quem",), "ate_quando", abertas=("a_fazer", "fazendo", "aguardando")
    ),
    "processo": Lista("Processos", ("caso.responsavel",), abertas=("ativo",)),
    "publicacao": Lista(
        "Publicações",
        ("caso.responsavel", "caso.controlador"),
        situacao="destino",
        abertas=("nova",),
    ),
    "pedido": Lista("Pedidos", ("para",), "ate_quando", abertas=("aberto", "aceito")),
    "compromisso": Lista("Agenda", ("dono",), "quando", situacao=""),
    "caso": Lista("Casos", ("responsavel", "controlador", "participantes"), abertas=("ativo",)),
}
CAMPOS = ("tipo", "quem", "cliente", "processo", "quando", "situacao", "parado_ha", "texto")
DO_CASO = {
    "polo": tuple(etiquetas.LADO),
    "falta": (etiquetas.ALGO, *etiquetas.FALTA),
    "origem": tuple(etiquetas.ORIGEM),
    "conferencia": ("atrasada",),
}
ROTULOS = {
    "a_fazer": "a fazer",
    "cadastrado": "data sem conferência",
    "conferido": "data conferida",
    "em_elaboracao": "sendo escrito",
    "minuta_em_revisao": "em revisão",
    "aceito": "vai fazer",
    "em_conversa": "em conversa",
    "proposta_enviada": "proposta enviada",
    "virou_cliente": "virou cliente",
    "a_assinar": "falta assinar",
    "ciencia": "só ciência",
    "nova": "sem destino",
    "publicacao": "publicação",
}


def rotulo(situacao: str) -> str:
    return ROTULOS.get(situacao, situacao.replace("_", " "))


def situacoes(tipo: str) -> list[str]:
    campo = LISTAS[tipo].situacao
    return catalogo.tipo(tipo).schema["properties"][campo].get("enum", []) if campo else []


def _recusar(o_que: str, dica: str) -> Invalido:
    return Invalido(o_que, dica, regra="R-223")


def _dias(valor: Any, campo: str, minimo: int) -> int:
    try:
        n = int(valor)
    except (TypeError, ValueError):
        n = -1
    if isinstance(valor, bool | float) or not minimo <= n <= MAX_DIAS:
        raise _recusar(
            f"Não entendi `{campo}`: {str(valor)[:40]}.",
            f"Use o número de dias, de {minimo} a {MAX_DIAS}"
            + (f", ou '{VENCIDOS}'." if campo == "quando" else "."),
        )
    return n


def conferir(con: sqlite3.Connection, ator: Ator, filtro: dict[str, Any]) -> dict[str, Any]:
    """O filtro limpo, ou a recusa que diz o que cabe. Vazio e nulo é não filtrar."""
    if not isinstance(filtro, dict):
        raise _recusar("O filtro é um conjunto de campos.", f"Campos: {', '.join(CAMPOS)}.")
    f = {k: v for k, v in filtro.items() if v not in (None, "", [])}
    if estranhos := sorted(set(f) - set(CAMPOS) - set(DO_CASO)):
        raise _recusar(
            f"Não conheço este filtro: {', '.join(estranhos)[:80]}.",
            f"Campos: {', '.join(CAMPOS)}.",
        )
    tipo = subtipos.guardado(f.get("tipo"))
    if tipo not in LISTAS:
        raise _recusar(
            f"Não há lista de '{str(tipo)[:40]}'.",
            f"`tipo` pode ser: {', '.join(map(subtipos.dito, LISTAS))}.",
        )
    lista, limpo = LISTAS[tipo], {"tipo": tipo}
    if quem := str(f.get("quem", "")).strip():
        limpo["quem"] = quem if quem in (EU, TODOS) else pessoas.resolver(con, quem)
    if "cliente" in f:
        limpo["cliente"] = achar(con, ator, str(f["cliente"]), ("cliente",), parecido=True)["id"]
    if "processo" in f:
        limpo["processo"] = achar(con, ator, str(f["processo"]), ("processo",))["id"]
    if "quando" in f:
        if not lista.data:
            raise _recusar(
                f"{lista.nome} não têm data de vencimento.",
                "Para o que não anda há dias, use `parado_ha`.",
            )
        limpo["quando"] = VENCIDOS if f["quando"] == VENCIDOS else _dias(f["quando"], "quando", 0)
        if limpo["quando"] == VENCIDOS and tipo == "compromisso":
            raise _recusar("Compromisso não vence.", "Use `quando` com o número de dias.")
    if situacao := f.get("situacao"):
        aceitas = situacoes(tipo)
        pedidas = [situacao] if isinstance(situacao, str) else situacao
        if not isinstance(pedidas, list) or not all(isinstance(x, str) for x in pedidas):
            raise _recusar("Não entendi a `situacao`.", f"Pode ser: {', '.join(aceitas)}.")
        if pedidas != [ABERTAS]:
            if not aceitas or (pedidas != [TODAS] and set(pedidas) - set(aceitas)):
                raise _recusar(
                    f"{lista.nome}: não há a situação {', '.join(pedidas)[:80]}.",
                    f"Pode ser: {', '.join((ABERTAS, TODAS, *aceitas))}."
                    if aceitas
                    else "Esta lista não tem situação.",
                )
            limpo["situacao"] = pedidas[0] if len(pedidas) == 1 else pedidas
    if "parado_ha" in f:
        limpo["parado_ha"] = _dias(f["parado_ha"], "parado_ha", 1)
    for campo, aceitos in DO_CASO.items():
        if campo not in f:
            continue
        if tipo != "caso" or f[campo] not in aceitos:
            raise _recusar(f"Não entendi `{campo}`.", f"Só para casos: {', '.join(aceitos)}.")
        limpo[campo] = f[campo]
    if texto := str(f.get("texto", "")).strip()[:80]:
        limpo["texto"] = texto
    return limpo


def _onde(
    con: sqlite3.Connection, ator: Ator, f: dict[str, Any]
) -> tuple[str, str, dict[str, Any]]:
    """A junção, a condição e os parâmetros de um filtro já conferido."""
    lista = LISTAS[f["tipo"]]
    clausula, p = clausula_visivel(ator)
    onde, juntar = [clausula, "n.tipo = :tipo"], ""
    p |= {"tipo": f["tipo"], "dia": hoje().isoformat()}
    quem = f.get("quem", TODOS)
    if quem != TODOS:
        p["quem"] = ator.pessoa_id if quem == EU else quem
        ou = []
        for campo in lista.pessoas:
            nota, nome = ("c", campo[5:]) if campo.startswith("caso.") else ("n", campo)
            if nome == "participantes":
                ou.append(
                    "EXISTS (SELECT 1 FROM json_each(n.campos_json, '$.participantes') j "
                    "WHERE j.value = :quem)"
                )
            else:
                ou.append(f"json_extract({nota}.campos_json, '$.{nome}') = :quem")
        onde.append(f"({' OR '.join(ou)})")
    if cliente := f.get("cliente"):
        p["cliente"] = cliente
        onde.append(
            "(json_extract(c.campos_json, '$.cliente') = :cliente "
            "OR json_extract(n.campos_json, '$.cliente') = :cliente)"
        )
    if processo := f.get("processo"):
        p["processo"] = processo
        onde.append(
            "(n.id = :processo OR json_extract(n.campos_json, '$.processo') = :processo "
            "OR n.id = (SELECT x.caso_id FROM nota x WHERE x.id = :processo))"
        )
    situacao = f.get("situacao", ABERTAS)
    if lista.situacao and situacao != TODAS:
        valores = lista.abertas if situacao == ABERTAS else situacao
        valores = [valores] if isinstance(valores, str) else list(valores)
        p["situacoes"] = json.dumps(valores)
        onde.append(
            f"json_extract(n.campos_json, '$.{lista.situacao}') IN "
            "(SELECT value FROM json_each(:situacoes))"
        )
    onde += etiquetas.onde(f, p)
    if f.get("conferencia"):
        p["atrasados"] = json.dumps([x["caso_id"] for x in visitas.atrasados(con, ator)])
        onde.append("n.id IN (SELECT value FROM json_each(:atrasados))")
    data = f"substr(json_extract(n.campos_json, '$.{lista.data}'), 1, 10)"
    if f["tipo"] == "compromisso":
        onde.append(f"{data} >= :dia")
    if (quando := f.get("quando")) == VENCIDOS:
        onde.append(f"{data} < :dia")
    elif quando is not None:
        p["ate"] = (hoje() + timedelta(days=quando)).isoformat()
        onde.append(f"{data} <= :ate")
    if dias := f.get("parado_ha"):
        limite = datetime.fromisoformat(agora()) - timedelta(days=dias)
        p["antes"] = limite.isoformat(timespec="seconds")
        # comentar também é andar: a conversa com o cliente costuma ficar no comentário
        onde.append(
            "n.atualizada_em < :antes AND NOT EXISTS (SELECT 1 FROM nota m "
            "WHERE m.tipo = 'comentario' AND m.arquivada = 0 AND m.criada_em >= :antes "
            "AND json_extract(m.campos_json, '$.sobre') = n.id)"
        )
    if (texto := f.get("texto")) and (busca := consulta_fts(texto)):
        if f["tipo"] == "caso":  # quem procura um caso digita também o cliente ou o número (R-524)
            achadas = (
                "(SELECT a.id FROM nota_busca b JOIN nota a ON a.id = b.nota_id "
                "WHERE nota_busca MATCH :busca AND a.arquivada = 0 AND a.sigiloso = 0 "
                "AND a.visibilidade = 'escritorio' AND a.tipo = '{}')"
            )
            onde.append(
                "(n.id IN (SELECT nota_id FROM nota_busca WHERE nota_busca MATCH :busca) "
                f"OR json_extract(n.campos_json, '$.cliente') IN {achadas.format('cliente')} "
                f"OR n.id IN (SELECT q.caso_id FROM nota q WHERE q.id IN "
                f"{achadas.format('processo')}))"
            )
        else:
            juntar = "JOIN nota_busca b ON b.nota_id = n.id "
            onde.append("nota_busca MATCH :busca")
        p["busca"] = busca
    return juntar, " AND ".join(onde), p


def rodar(
    con: sqlite3.Connection,
    ator: Ator,
    filtro: dict[str, Any],
    pagina: int = 1,
    por_pagina: int = POR_PAGINA,
) -> dict[str, Any]:
    """Uma página da lista e quantos são ao todo. `filtro` já passou por `conferir`."""
    juntar, onde, p = _onde(con, ator, filtro)
    de = f"FROM nota n LEFT JOIN nota c ON c.id = n.caso_id {juntar}WHERE {onde}"
    total = con.execute(f"SELECT count(*) AS n {de}", p).fetchone()["n"]
    paginas = max(1, -(-total // por_pagina))
    pagina = max(1, min(pagina, paginas))
    lista = LISTAS[filtro["tipo"]]
    # o que vence antes, primeiro; sem data, o que está parado há mais tempo
    ordem = (
        f"json_extract(n.campos_json, '$.{lista.data}') IS NULL, "
        f"json_extract(n.campos_json, '$.{lista.data}'), "
        if lista.data
        else ""
    )
    linhas = con.execute(
        "SELECT n.id, n.tipo, n.titulo, n.campos_json, n.caso_id, n.criada_em, n.atualizada_em, "
        "c.titulo AS caso, json_extract(c.campos_json, '$.cliente') AS cliente_id, "
        "(SELECT k.titulo FROM nota k WHERE k.id = json_extract(c.campos_json, '$.cliente')) "
        "AS cliente_nome, (SELECT j.titulo FROM nota j WHERE j.id = "
        f"json_extract(n.campos_json, '$.processo')) AS processo_nome {de} ORDER BY "
        f"{ordem}n.atualizada_em, n.rowid LIMIT :n OFFSET :salto",
        {**p, "n": por_pagina, "salto": (pagina - 1) * por_pagina},
    ).fetchall()
    # na lista só da pessoa, o nome dela em cada linha não diz nada
    quem = {} if filtro.get("quem") in (EU, ator.pessoa_id) else pessoas.nomes(con)
    itens = [_item(dict(x), lista, quem) for x in linhas]
    if filtro["tipo"] == "caso":
        lados = etiquetas.dos_casos(con, ator, [x["id"] for x in linhas])
        itens = [{**x, "lados": lados.get(x["id"])} for x in itens]
    return {
        "itens": itens,
        "total": total,
        "pagina": pagina,
        "paginas": paginas,
    }


def contar(con: sqlite3.Connection, ator: Ator, filtro: dict[str, Any]) -> int:
    juntar, onde, p = _onde(con, ator, filtro)
    return con.execute(
        f"SELECT count(*) AS n FROM nota n LEFT JOIN nota c ON c.id = n.caso_id {juntar}"
        f"WHERE {onde}",
        p,
    ).fetchone()["n"]


def _item(x: dict[str, Any], lista: Lista, quem: dict[str, str]) -> dict[str, Any]:
    c = json.loads(x["campos_json"])
    data = c.get(lista.data) if lista.data else None
    dia = hoje().isoformat()
    parado = (hoje() - datetime.fromisoformat(local(x["atualizada_em"])[:10]).date()).days
    titulo = x["titulo"].removeprefix("Prazo: ")
    if x["tipo"] == "publicacao":
        teor = " ".join(c["teor"].split())
        titulo = teor if len(teor) <= 90 else teor[:90].rsplit(" ", 1)[0] + "…"
    detalhes = []
    if x["tipo"] == "prazo" and (antes := contagem.data_de_trabalho(c)) and antes != data:
        detalhes.append(f"deixar pronto: {dizer_dia(antes)}")
    if c.get("travou") and c.get(lista.situacao) in lista.abertas:
        detalhes.append(f"travou: {c['travou']}")
    if x["tipo"] == "compromisso":
        detalhes += [c["local"]] if c.get("local") else []
    situacao = c.get(lista.situacao) if lista.situacao else None
    if not lista.data and parado > 0 and situacao in lista.abertas:
        detalhes.append("sem mexer desde ontem" if parado == 1 else f"sem mexer há {parado} dias")
    aberto = not lista.abertas or situacao in lista.abertas
    quando = dizer_dia(data) if data and (aberto or data[:10] >= dia) else _dia(data)
    if x["tipo"] == "compromisso":
        quando += f", {data[11:16]}"
    pessoa = c.get(lista.pessoas[0]) if "." not in lista.pessoas[0] else None
    return {
        "id": x["id"],
        "tipo": x["tipo"],
        "titulo": titulo,
        "caso": x["caso"] if x["caso_id"] != x["id"] else None,
        "quem": quem.get(pessoa, ""),
        "quando": quando if lista.data else "",
        # para a planilha, que quer a data e os ids como são
        "data": data,
        "caso_id": x["caso_id"],
        "cliente": c.get("cliente"),
        "processo": c.get("processo"),
        # de qualquer um dos quatro se chega aos outros (R-511)
        "do_cliente": x["cliente_nome"],
        "id_do_cliente": x["cliente_id"],
        "do_processo": x["processo_nome"],
        "atrasado": bool(data and aberto and data[:10] < dia),
        "para_hoje": bool(data and aberto and data[:10] == dia),
        "situacao": rotulo(situacao) if situacao else "",
        "detalhe": " · ".join(detalhes),
        "abrir": c.get("pasta") if x["tipo"] == "caso" else c.get("link"),
    }


def _dia(data: str | None) -> str:
    return f"{data[8:10]}/{data[5:7]}/{data[:4]}" if data else "sem data"


def dizer(con: sqlite3.Connection, ator: Ator, f: dict[str, Any]) -> str:
    """O filtro em português: "de Bruno Costa, até 7 dias, parado há 3"."""
    partes = []
    quem = f.get("quem", TODOS)
    if quem in (EU, ator.pessoa_id):
        partes.append("só o que é seu")
    elif quem != TODOS:
        partes.append(f"de {pessoas.nomes(con).get(quem, 'quem saiu da equipe')}")
    if cliente := f.get("cliente"):
        clausula, p = clausula_visivel(ator)
        x = con.execute(
            f"SELECT n.titulo FROM nota n WHERE n.id = :id AND {clausula}", {**p, "id": cliente}
        ).fetchone()
        partes.append(f"do cliente {x['titulo']}" if x else "de um cliente que você não vê")
    if processo := f.get("processo"):
        clausula, p = clausula_visivel(ator)
        x = con.execute(
            f"SELECT n.titulo FROM nota n WHERE n.id = :id AND {clausula}", {**p, "id": processo}
        ).fetchone()
        partes.append(f"do processo {x['titulo']}" if x else "de um processo que você não vê")
    quando = f.get("quando")
    if quando == VENCIDOS:
        partes.append("vencidos")
    elif quando is not None:
        partes.append({0: "até hoje", 1: "até amanhã"}.get(quando, f"até {quando} dias"))
        if f["tipo"] != "compromisso":
            partes[-1] += ", com os vencidos"
    if situacao := f.get("situacao"):
        valores = [situacao] if isinstance(situacao, str) else situacao
        partes.append(
            "em qualquer situação" if valores == [TODAS] else " ou ".join(map(rotulo, valores))
        )
    if dias := f.get("parado_ha"):
        partes.append("sem mexer há 1 dia" if dias == 1 else f"sem mexer há {dias} dias")
    if polo := f.get("polo"):
        partes.append(f"cliente é {etiquetas.LADO[polo]}")
    if falta := f.get("falta"):
        partes.append(f"falta {etiquetas.FALTA.get(falta, 'algo no cadastro')}")
    if origem := f.get("origem"):
        partes.append(etiquetas.ORIGEM[origem])
    if f.get("conferencia"):
        partes.append("sem ninguém olhar no tribunal há mais tempo que o combinado")
    if texto := f.get("texto"):
        partes.append(f"com “{texto}”")
    return ", ".join(partes) or "tudo o que está aberto"
