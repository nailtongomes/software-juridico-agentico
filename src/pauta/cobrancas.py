"""O que o cliente ainda tem de mandar e cada vez que se pediu (R-313 a R-315).

O documento que falta já nasce como nota `documento`, em `falta`: quando chega, é a mesma nota que
passa a `recebido` e depois a `conferido`. Cada pedido fica em `cobrancas`, com quem, quando e por
onde. O arquivo continua no Drive.
"""

import json
import re
import sqlite3
from datetime import date, timedelta
from typing import Any

from pauta import caderno, pessoas
from pauta.acesso import Ator, clausula_visivel, exigir_escrita
from pauta.erros import Conflito, Invalido
from pauta.pessoas import normalizar
from pauta.relogio import agora, dizer_dia, hoje, local

MAX_POR_VEZ = 20
ESFRIOU = 5  # dias sem cobrar até lembrar quem cuida
PRAZO_PERTO = 7
ALERTAS = 5
FALTA = "json_extract(n.campos_json, '$.situacao') = 'falta'"


def nomes_de(pedido: str) -> list[str]:
    """'RG; CPF' ou um por linha. Vírgula e "e" não separam: "holerites de maio, junho e julho"."""
    achados: dict[str, str] = {}
    for x in re.split(r"[;\n]", pedido or ""):
        nome = " ".join(re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", x).split()).rstrip(".")[:200]
        if nome:
            achados.setdefault(normalizar(nome), nome)
    if len(achados) > MAX_POR_VEZ:
        raise Invalido(f"São {len(achados)} documentos de uma vez.", f"Peça até {MAX_POR_VEZ}.")
    return list(achados.values())


def _um(x: sqlite3.Row, quem: dict[str, str]) -> dict[str, Any]:
    c = json.loads(x["campos_json"])
    vezes = c.get("cobrancas", [])
    return {
        "id": x["id"],
        "arquivo": c["arquivo"],
        "desde": local(x["criada_em"])[:10],
        "caso": x["caso"],
        "caso_id": x["caso_id"],
        "cliente": x["cliente"],
        "cliente_id": c.get("cliente") or c.get("lead"),
        "prazo": x["prazo"] and {"titulo": x["prazo"], "data": x["fatal"]},
        "voltou": bool(c.get("motivo")),
        "vezes": len(vezes),
        "ultima": {
            "em": local(vezes[-1]["em"])[:10],
            "por": quem.get(vezes[-1]["por"], ""),
            "canal": vezes[-1].get("canal", ""),
        }
        if vezes
        else None,
        "quem_cuida": x["do_caso"] or x["do_cliente"] or x["dono_id"],
    }


def pendentes(
    con: sqlite3.Connection, ator: Ator, onde: str = "1", params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Os que faltam e a pessoa pode ver, do pedido mais antigo ao mais novo."""
    clausula, p = clausula_visivel(ator)
    quem = pessoas.nomes(con)
    return [
        _um(x, quem)
        for x in con.execute(
            "SELECT n.id, n.campos_json, n.criada_em, n.dono_id, n.caso_id, c.titulo AS caso, "
            "k.titulo AS cliente, json_extract(c.campos_json, '$.responsavel') AS do_caso, "
            "json_extract(k.campos_json, '$.responsavel') AS do_cliente, z.titulo AS prazo, "
            "json_extract(z.campos_json, '$.data_fatal') AS fatal FROM nota n "
            "LEFT JOIN nota c ON c.id = n.caso_id "
            "LEFT JOIN nota k ON k.id = coalesce(json_extract(n.campos_json, '$.cliente'), "
            "json_extract(n.campos_json, '$.lead')) "
            "LEFT JOIN nota z ON z.id = json_extract(n.campos_json, '$.prazo') "
            "AND json_extract(z.campos_json, '$.situacao') NOT IN ('cumprido', 'dispensado', "
            f"'perdido') WHERE n.tipo = 'documento' AND {FALTA} AND {clausula} AND {onde} "
            "ORDER BY n.rowid",
            {**p, **(params or {})},
        )
    ]


def do_lugar(con: sqlite3.Connection, ator: Ator, lugar: dict[str, Any]) -> list[dict[str, Any]]:
    """Do caso, se houver; senão, tudo o que o cliente (ou o possível cliente) deve."""
    campo = next(c for c in ("caso", "cliente", "lead") if lugar.get(c))
    onde = "n.caso_id = :alvo" if campo == "caso" else f"json_extract(n.campos_json, '$.{campo}')"
    if campo != "caso":
        onde += " = :alvo"
    return pendentes(con, ator, onde, {"alvo": lugar[campo]})


def pedidos_a_ele(
    con: sqlite3.Connection, ator: Ator, lugar: dict[str, Any]
) -> list[dict[str, Any]]:
    """O que se mostra ao cliente: só o que já se pediu. O resto é anotação interna (R-97)."""
    return [x for x in do_lugar(con, ator, lugar) if x["vezes"]]


def lembrete(con: sqlite3.Connection, lugar: dict[str, Any]) -> str:
    """Para quem confere o que chegou por outro caminho. Não olha quem vê: vai na nota do caso."""
    campo = "caso" if lugar.get("caso") else "cliente" if lugar.get("cliente") else "lead"
    faltam = [
        x["a"]
        for x in con.execute(
            "SELECT json_extract(n.campos_json, '$.arquivo') AS a FROM nota n WHERE "
            f"n.tipo = 'documento' AND n.arquivada = 0 AND {FALTA} "
            f"AND json_extract(n.campos_json, '$.{campo}') = ?",
            (lugar.get(campo),),
        )
    ]
    if not faltam:
        return ""
    return f"Estava faltando: {'; '.join(faltam)}. O que chegou, dê baixa na lista do que falta."


# ---------------------------------------------------------------- pedir ao cliente


def cobrar(
    con: sqlite3.Connection,
    ator: Ator,
    alvo: sqlite3.Row,
    lugar: dict[str, str],
    nomes: list[str],
    canal: str,
) -> list[dict[str, Any]]:
    """Anota que se pediu: os `nomes` ou, sem eles, tudo o que falta. O que ainda não estava na
    lista entra. Devolve a lista do que foi pedido, já contando esta vez."""
    faltam = do_lugar(con, ator, lugar)
    tenho = {normalizar(x["arquivo"]): x["id"] for x in faltam}
    if nomes:
        ids = []
        for nome in nomes:
            ja = tenho.get(normalizar(nome))
            if ja and lugar.get("prazo"):
                linha = caderno.nota_visivel(con, ator, ja)
                caderno.aplicar_mudanca(con, ator, linha, {"prazo": lugar["prazo"]})
            if not ja:
                novo = {"arquivo": nome, **lugar, "situacao": "falta"}
                ja = caderno.registrar_em(con, ator, "documento", novo)["id"]
            ids.append(ja)
    else:
        ids = [x["id"] for x in faltam]
    canal = " ".join(canal.split())[:60]
    for i in ids:
        _mais_uma(con, ator, caderno.nota_visivel(con, ator, i), canal)
    depois = {"documentos": nomes or [x["arquivo"] for x in faltam], "canal": canal or None}
    caderno.evento(con, ator, "pediu documentos ao cliente", alvo["id"], depois=depois)
    return [x for x in do_lugar(con, ator, lugar) if x["id"] in ids]


def _mais_uma(con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, canal: str) -> None:
    vezes = json.loads(linha["campos_json"]).get("cobrancas", [])
    nova = {"em": agora(), "por": ator.pessoa_id, **({"canal": canal} if canal else {})}
    if vezes and vezes[-1]["por"] == ator.pessoa_id:
        ultima = vezes[-1]
        sem_canal = canal and not ultima.get("canal")
        if sem_canal and local(ultima["em"])[:10] == hoje().isoformat():
            nova = {**ultima, "canal": canal}  # contou por onde mandou o de hoje
            vezes = vezes[:-1]
        elif canal in ("", ultima.get("canal")) and ultima["em"] >= caderno.ha_pouco():
            return  # a IA repetiu, ou fez outro link logo em seguida (R-270)
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        {"cobrancas": [*vezes, nova]},
        liberar=("cobrancas",),
        acao="pediu ao cliente",
    )


def dizer(x: dict[str, Any]) -> str:
    """'pedido 2 vezes, a última em 18/12 por Ana Lima (WhatsApp)'."""
    u = x["ultima"]
    if not u:
        return "ainda não pedido ao cliente"
    vezes = "pedido uma vez, em" if x["vezes"] == 1 else f"pedido {x['vezes']} vezes, a última em"
    por = u["canal"] or "sem dizer por onde"
    return f"{vezes} {u['em'][8:10]}/{u['em'][5:7]} por {u['por']} ({por})"


# ---------------------------------------------------------------- chegou, ou não precisa mais


def dispensar(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, situacao: str, motivo: str
) -> dict[str, Any]:
    """Não precisa mais dele, ou voltou a precisar."""
    exigir_escrita(ator, "documento")
    c = json.loads(linha["campos_json"])
    de, para = {"dispensado": ("falta", "dispensado"), "reaberto": ("dispensado", "falta")}.get(
        situacao, ("", "")
    )
    if not para:
        raise Invalido(
            f"Documento não fica '{situacao}'.",
            "Não precisa mais: dispensado. Voltou a precisar: reaberto. Chegou: `conferir`.",
        )
    if c["situacao"] != de:
        raise Conflito(f"Este documento está {c['situacao']}.", "Só se dispensa o que falta.")
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        {"situacao": para, "motivo": (motivo or None) if para == "dispensado" else None},
        liberar=("situacao", "motivo"),
        acao="dispensou" if para == "dispensado" else "reabriu",
    )
    frase = (
        "Saiu da lista do que falta." if para == "dispensado" else "Voltou à lista do que falta."
    )
    return {"id": linha["id"], "situacao": para, "mensagem": frase}


# ---------------------------------------------------------------- lembrar quem cuida


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Pedido que esfriou não some: aparece para quem cuida do caso ou do cliente (R-315)."""
    if ator.papel == "agente":
        return []
    grupos: dict[str, list[dict[str, Any]]] = {}
    for x in pendentes(con, ator):
        if x["quem_cuida"] == ator.pessoa_id and _esfriou(x):
            grupos.setdefault(x["caso_id"] or x["cliente_id"] or x["id"], []).append(x)
    r = []
    for itens in sorted(grupos.values(), key=lambda g: min(_fatal(x) for x in g))[:ALERTAS]:
        x = itens[0]
        nomes = "; ".join(i["arquivo"] for i in itens[:4])
        nomes += f" e mais {len(itens) - 4}" if len(itens) > 4 else ""
        frase = f"{x['cliente'] or x['caso'] or 'Cliente'} ainda não mandou: {nomes}. "
        frase += dizer(x).capitalize() + "."
        if perto := [i["prazo"] for i in itens if i["prazo"]]:
            p = min(perto, key=lambda z: z["data"])
            frase += f" Disto depende {p['titulo']}, que vence {dizer_dia(p['data'])}."
        r.append(frase + " Cobrar de novo?" if x["vezes"] else frase + " Pedir agora?")
    if len(grupos) > ALERTAS:
        r.append(f"E mais {len(grupos) - ALERTAS} clientes ou casos com documento faltando.")
    return r


def _fatal(x: dict[str, Any]) -> str:
    return (x["prazo"] or {}).get("data") or "9999"


def _esfriou(x: dict[str, Any]) -> bool:
    dias = (hoje() - date.fromisoformat((x["ultima"] or {}).get("em") or x["desde"])).days
    perto = _fatal(x) <= (hoje() + timedelta(days=PRAZO_PERTO)).isoformat()
    return dias >= (1 if perto else ESFRIOU)
