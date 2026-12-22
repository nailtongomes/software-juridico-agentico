"""Contratos assinados: o que vence, o que renova sozinho e o que reajusta (R-175 a R-178).

O arquivo mora no Drive. A IA lê e propõe as datas; uma pessoa confere. O que pede decisão é
calculado na hora da leitura: não há robô que possa parar calado.
"""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from pauta import caderno, contagem, db, pessoas
from pauta.acesso import Ator, clausula_visivel
from pauta.avisos import avisar
from pauta.caderno import nota_visivel
from pauta.erros import Conflito, Invalido, SemPermissao
from pauta.relogio import dizer_dia, hoje

ANTECEDENCIA = 30  # dias antes do último dia para avisar: tempo de falar com o cliente
ANTES_DO_REAJUSTE = 15
URGENTE = 7  # dias: o sócio fica sabendo do que é de outra pessoa
CONFEREM = ("socio", "advogado", "controladoria")
ORDEM = ["avisar", "decidir", "renovar", "encerrar", "reajustar", "conferir"]


def _br(d: date | str) -> str:
    return (d if isinstance(d, date) else date.fromisoformat(d)).strftime("%d/%m/%Y")


# ---------------------------------------------------------------- o que cada contrato pede


def passos(con: sqlite3.Connection, c: dict[str, Any]) -> list[dict[str, Any]]:
    """O que este contrato pede hoje, com a data limite e a frase que explica."""
    dia, r = hoje(), []

    def pede(passo: str, quando: date | None, frase: str) -> None:
        r.append({"passo": passo, "data": quando and quando.isoformat(), "frase": frase})

    if c.get("fim"):
        fim, limite = date.fromisoformat(c["fim"]), contagem.ultimo_dia(con, c)
        sozinho, decisao = c.get("renovacao") == "automatica", c.get("decisao")
        if decisao == "renovar":
            if not sozinho and dia <= fim:
                pede("renovar", fim, f"Vai renovar: falta assinar antes de {_br(fim)}.")
            elif dia > fim:
                pede("renovar", fim, f"A vigência acabou em {_br(fim)}. Qual é a nova data?")
        elif decisao == "nao_renovar":
            if not c.get("avisada_em") and (sozinho or limite < fim):
                pede("avisar", limite, f"Não vai renovar: avise a outra parte até {_br(limite)}.")
            elif dia > fim:
                pede("encerrar", fim, f"Acabou em {_br(fim)}.")
        elif dia > limite:
            pede(
                "renovar",
                limite,
                f"O último dia para avisar foi {_br(limite)}: deve ter renovado sozinho."
                if sozinho
                else f"O último dia para decidir foi {_br(limite)}. Renovou ou acabou?",
            )
        elif dia >= limite - timedelta(days=ANTECEDENCIA):
            pede(
                "decidir",
                limite,
                f"Renova sozinho em {_br(fim)}. Para não renovar, avise até {_br(limite)}."
                if sozinho
                else f"Acaba em {_br(fim)}. Decida até {_br(limite)} se renova.",
            )
    if c.get("reajuste_em"):
        quando = date.fromisoformat(c["reajuste_em"])
        if dia >= quando - timedelta(days=ANTES_DO_REAJUSTE):
            indice = f" pelo {c['indice']}" if c.get("indice") else ""
            pede("reajustar", quando, f"Reajuste em {_br(quando)}{indice}.")
    if (
        c["situacao"] == "cadastrado"
    ):  # data que ninguém conferiu não pede decisão, pede conferência
        primeira = min((x["data"] for x in r), default=None)
        frase = "Compare as datas com o contrato."
        if c.get("motivo"):
            frase = f"Datas com erro: “{c['motivo']}”. Falta corrigir."
        r = [{"passo": "conferir", "data": primeira, "frase": frase}]
    return r


def situacao(con: sqlite3.Connection, ator: Ator) -> dict[str, list[dict[str, Any]]]:
    """Os contratos ativos que a pessoa vê e o que cada um pede. Sem responsável, cabe ao sócio."""
    if ator.papel in ("agente", "estagiario"):
        return {"pendentes": [], "ativos": []}
    clausula, p = clausula_visivel(ator)
    nomes = pessoas.nomes(con)
    na_equipe = {x["id"] for x in con.execute("SELECT id FROM pessoa WHERE ativo = 1")}
    pendentes, ativos = [], []
    for x in con.execute(
        "SELECT n.id, n.titulo, n.versao, n.campos_json, k.titulo AS cliente, "
        "k.campos_json AS do_cliente FROM nota n "
        "LEFT JOIN nota k ON k.id = json_extract(n.campos_json, '$.cliente') "
        f"WHERE {clausula} AND n.tipo = 'contrato' "
        "AND json_extract(n.campos_json, '$.encerrado_em') IS NULL "
        "ORDER BY coalesce(json_extract(n.campos_json, '$.fim'), '9999')",
        p,
    ).fetchall():
        c = json.loads(x["campos_json"])
        do_cliente = json.loads(x["do_cliente"] or "{}")
        quem = next(
            (q for q in (c.get("responsavel"), do_cliente.get("responsavel")) if q in na_equipe),
            None,
        )
        base = {
            "id": x["id"],
            "titulo": x["titulo"],
            "cliente": x["cliente"] or "",
            "telefone": do_cliente.get("telefone"),
            "quem": nomes.get(quem, "") if quem else "",
            "meu": quem == ator.pessoa_id or (quem is None and ator.papel == "socio"),
            "campos": c,
            "ultimo_dia": _ultimo(con, c),
        }
        ativos.append(base)
        for passo in passos(con, c):
            d = passo["data"]
            pendentes.append(
                {
                    **base,
                    **passo,
                    "quando": dizer_dia(d) if d else "",
                    "atrasado": bool(d and d < hoje().isoformat()),
                    "para_hoje": bool(d and d <= (hoje() + timedelta(days=URGENTE)).isoformat()),
                }
            )
    pendentes.sort(key=lambda i: (i["data"] or "9999", ORDEM.index(i["passo"])))
    return {"pendentes": pendentes, "ativos": ativos}


def _ultimo(con: sqlite3.Connection, c: dict[str, Any]) -> str | None:
    return contagem.ultimo_dia(con, c).isoformat() if c.get("fim") else None


def do_ator(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    return [x for x in situacao(con, ator)["pendentes"] if x["meu"]]


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Para o sócio: data de contrato de outra pessoa que passou ou está em cima."""
    return [
        f"Contrato com {x['quem'].split()[0]}: "
        f"{x['titulo']}{' (' + x['cliente'] + ')' if x['cliente'] else ''}. {x['frase']}"
        + (" As datas ainda não foram conferidas." if x["passo"] == "conferir" else "")
        for x in situacao(con, ator)["pendentes"]
        if not x["meu"] and x["para_hoje"] and x["quem"]
    ]


def dizer(itens: list[dict[str, Any]]) -> str:
    """Uma frase para o cartão da caixa de entrada."""
    conta = {p: sum(x["passo"] == p for x in itens) for p in ORDEM}
    frases = {
        "avisar": "para avisar a outra parte",
        "decidir": "para decidir",
        "renovar": "para pôr a nova data",
        "encerrar": "para encerrar",
        "reajustar": "para reajustar",
        "conferir": "para conferir as datas",
    }
    return ", ".join(f"{n} {frases[p]}" for p, n in conta.items() if n)


def ver(banco: Path, ator: Ator) -> dict[str, Any]:
    with db.leitura(banco) as con:
        s = situacao(con, ator)
    visiveis = [x for x in s["pendentes"] if x["meu"] or ator.papel in CONFEREM]
    for x in visiveis:
        x["pergunta"] = _pergunta(x)
        x["whatsapp"] = (
            f"https://wa.me/{pessoas.whatsapp(x['telefone'])}?text={quote(x['pergunta'])}"
        )
    return {
        "pendentes": sorted(visiveis, key=lambda x: not x["meu"]),
        "ativos": s["ativos"],
    }


def _pergunta(x: dict[str, Any]) -> str:
    """O que perguntar ao cliente, em linguagem de cliente. Vazio se não há o que perguntar."""
    if x["passo"] != "decidir" or not x["cliente"]:
        return ""
    c, limite = x["campos"], _br(x["ultimo_dia"])
    if c.get("renovacao") == "automatica":
        fala = (
            f"renova sozinho em {_br(c['fim'])}. "
            f"Se não quiser continuar, precisamos avisar a outra parte até {limite}."
        )
    else:
        fala = f"acaba em {_br(c['fim'])}. Precisamos decidir até {limite} se vai renovar."
    return f"Olá! O contrato “{x['titulo']}” {fala} O que você prefere: continuar ou encerrar?"


# ---------------------------------------------------------------- decidir


def conferir(
    con: sqlite3.Connection,
    ator: Ator,
    linha: sqlite3.Row,
    campos: dict[str, Any],
    certo: bool,
    motivo: str = "",
) -> dict[str, Any]:
    """A pessoa comparou as datas com o contrato. Quem propôs foi a IA: ela mesma confere."""
    if ator.papel not in CONFEREM and ator.pessoa_id != campos.get("responsavel"):
        raise SemPermissao(
            "Quem confere as datas é um advogado, a controladoria ou quem acompanha o contrato.",
            regra="R-176",
        )
    if certo and campos["situacao"] == "conferido":
        return {"id": linha["id"], "situacao": "conferido", "mensagem": "Já estava conferido."}
    if certo and campos.get("motivo"):
        raise Conflito(
            f"As datas foram apontadas como erradas: {campos['motivo']}",
            "Corrija com `atualizar` antes de conferir.",
            regra="R-176",
        )
    nova = "conferido" if certo else "cadastrado"
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        {"situacao": nova, "motivo": motivo or None},
        liberar=("situacao", "motivo"),
        acao="conferiu" if certo else "devolveu",
        conferir_papel=False,
    )
    if not certo:
        for pessoa in {linha["dono_id"], campos.get("responsavel")} - {None, ator.pessoa_id}:
            avisar(con, ator, pessoa, "devolvida", linha["id"])
    frase = "Datas conferidas." if certo else "Anotado: falta corrigir as datas."
    return {"id": linha["id"], "situacao": nova, "mensagem": frase}


def agir(
    banco: Path, ator: Ator, contrato_id: str, acao: str, data: str = "", motivo: str = ""
) -> dict[str, Any]:
    """Os botões da tela. `data`: a nova data de fim ou, no reajuste, a que estava na tela."""
    dia = hoje().isoformat()
    with db.transacao(banco) as con:
        linha = nota_visivel(con, ator, contrato_id)
        if linha["tipo"] != "contrato":
            raise Invalido("Isto não é um contrato.")
        c = json.loads(linha["campos_json"])
        if acao in ("certo", "errado"):
            if acao == "errado" and not motivo.strip():
                raise Invalido("Diga o que está errado.")
            return conferir(con, ator, linha, c, acao == "certo", motivo.strip())
        if acao == "nova_data":
            return _nova_data(con, ator, linha, c, data)
        if acao == "reajustei":
            if data != c.get("reajuste_em"):
                raise Conflito("Este reajuste já foi anotado.", "Atualize a página.")
            mudar, frase = _reajuste_seguinte(c), "Anotado. O próximo é em {}."
            frase = frase.format(_br(mudar["reajuste_em"]))
        else:
            mudar, frase = {
                "renovar": ({"decisao": "renovar"}, "Anotado: vai renovar."),
                "nao_renovar": ({"decisao": "nao_renovar"}, "Anotado: não vai renovar."),
                "avisei": ({"avisada_em": dia}, "Anotado: a outra parte foi avisada hoje."),
                "encerrar": ({"encerrado_em": dia}, "Encerrado. Não vai mais aparecer aqui."),
            }[acao]
        caderno.aplicar_mudanca(con, ator, linha, mudar)
    return {"id": contrato_id, "mensagem": frase}


def _reajuste_seguinte(c: dict[str, Any]) -> dict[str, str]:
    """Um ano depois, ou no primeiro aniversário que ainda não passou."""
    base, anos = date.fromisoformat(c["reajuste_em"]), 1
    while (proximo := contagem.somar_meses(base, 12 * anos)) <= hoje():
        anos += 1
    return {"reajuste_em": proximo.isoformat()}


def _nova_data(con, ator: Ator, linha, c: dict[str, Any], data: str) -> dict[str, Any]:
    try:
        nova = date.fromisoformat(data)
    except ValueError:
        raise Invalido("Diga a nova data de fim.") from None
    if c.get("fim") and nova <= date.fromisoformat(c["fim"]):
        raise Invalido(f"A nova data precisa ser depois de {_br(c['fim'])}.")
    caderno.aplicar_mudanca(con, ator, linha, {"fim": data}, acao="renovou")
    if ator.papel in CONFEREM or ator.pessoa_id == c.get("responsavel"):
        # a pessoa mesma escreveu a data na tela: não precisa conferir de novo
        linha = nota_visivel(con, ator, linha["id"])
        conferir(con, ator, linha, json.loads(linha["campos_json"]), True)
    return {"id": linha["id"], "mensagem": f"Renovado até {_br(nova)}."}
