"""Contratos de honorários do escritório com os clientes (R-175 a R-178).

O arquivo mora no Drive. O Prumo sabe que casos cada contrato cobre e responde ao que costuma
passar batido: caso andando sem contrato, contrato sem assinatura, reajuste esquecido. Tudo é
calculado na hora da leitura: não há robô que possa parar calado.
"""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from prumo import caderno, contagem, db, pessoas
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.caderno import nota_visivel
from prumo.erros import Conflito, Invalido
from prumo.relogio import dizer_dia, hoje, local

ANTES_DO_FIM = 30  # dias
ANTES_DO_REAJUSTE = 15
SEM_ASSINATURA = 7  # dias até o sócio saber do que é de outra pessoa
ORDEM = ["assinar", "vencer", "reajustar"]
MODELOS = {  # os três que todo escritório usa: palavra que aparece no título do modelo
    "contrato de honorários": "honorarios",
    "procuração": "procuracao",
    "petição inicial": "inicial",
}


def _br(d: str) -> str:
    return date.fromisoformat(d).strftime("%d/%m/%Y")


def cobre(c: dict[str, Any], caso_id: str) -> bool:
    if c["situacao"] == "encerrado":
        return False
    return c.get("abrange") == "carteira" or caso_id in c.get("casos", [])


def _passos(c: dict[str, Any], criado: str) -> list[dict[str, Any]]:
    """O que este contrato pede hoje, com a data e a frase que explica."""
    dia, r = hoje(), []
    if c["situacao"] == "a_assinar":
        dias = (dia - date.fromisoformat(local(criado)[:10])).days
        ha = f" há {dias} dias" if dias > 1 else ""
        r.append({"passo": "assinar", "data": None, "dias": dias, "frase": f"Sem assinatura{ha}."})
    if c["situacao"] != "assinado":
        return r
    if c.get("fim") and dia >= date.fromisoformat(c["fim"]) - timedelta(days=ANTES_DO_FIM):
        verbo = "Acabou" if c["fim"] < dia.isoformat() else "Acaba"
        frase = f"{verbo} em {_br(c['fim'])}: renove com o cliente ou encerre."
        r.append({"passo": "vencer", "data": c["fim"], "frase": frase})
    em = c.get("reajuste_em")
    if em and dia >= date.fromisoformat(em) - timedelta(days=ANTES_DO_REAJUSTE):
        indice = f" pelo {c['indice']}" if c.get("indice") else ""
        frase = f"Reajuste dos honorários em {_br(em)}{indice}."
        r.append({"passo": "reajustar", "data": em, "frase": frase})
    return r


@db.uma_vez
def situacao(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    """Contratos em vigor, o que pedem e os casos ativos que nenhum cobre.

    `meu`: cabe a esta pessoa. Sem advogado definido, cabe a qualquer sócio."""
    r: dict[str, Any] = {"ativos": [], "pendentes": [], "sem_contrato": [], "clientes": 0}
    if ator.papel in ("agente", "estagiario"):
        return r
    clausula, p = clausula_visivel(ator)

    def notas(onde: str) -> list[dict[str, Any]]:
        return [
            {**dict(x), "campos": json.loads(x["campos_json"])}
            for x in con.execute(
                "SELECT n.id, n.titulo, n.campos_json, n.criada_em FROM nota n "
                f"WHERE {clausula} AND {onde} ORDER BY n.titulo",
                p,
            )
        ]

    clientes = {x["id"]: x for x in notas("n.tipo = 'cliente'")}
    casos = {x["id"]: x for x in notas("n.tipo = 'caso'")}
    na_equipe = {x["id"] for x in con.execute("SELECT id FROM pessoa WHERE ativo = 1")}
    nomes = pessoas.nomes(con)

    def base(cliente_id: str, *candidatos: str | None) -> dict[str, Any]:
        cli = clientes.get(cliente_id, {"titulo": "", "campos": {}})
        todos = (*candidatos, cli["campos"].get("responsavel"))
        quem = next((q for q in todos if q in na_equipe), None)
        return {
            "cliente": cli["titulo"],
            "cliente_id": cliente_id,
            "telefone": cli["campos"].get("telefone"),
            "quem": nomes.get(quem, "") if quem else "",
            "meu": quem == ator.pessoa_id or (quem is None and ator.papel == "socio"),
        }

    por_cliente: dict[str, list[dict[str, Any]]] = {}
    vigentes = notas(
        "n.tipo = 'contrato' AND json_extract(n.campos_json, '$.situacao') != 'encerrado'"
    )
    for x in vigentes:
        c = x["campos"]
        por_cliente.setdefault(c["cliente"], []).append(c)
        dos_casos = [casos[i] for i in c.get("casos", []) if i in casos]
        item = {
            **base(
                c["cliente"],
                c.get("responsavel"),
                *(k["campos"].get("responsavel") for k in dos_casos),
            ),
            "id": x["id"],
            "titulo": x["titulo"],
            "campos": c,
            "casos": [k["titulo"] for k in dos_casos],
        }
        r["ativos"].append(item)
        if dos_casos and all(k["campos"].get("situacao") == "encerrado" for k in dos_casos):
            continue  # os casos acabaram: nada a cobrar
        for passo in _passos(c, x["criada_em"]):
            d = passo["data"]
            r["pendentes"].append(
                {
                    **item,
                    **passo,
                    "quando": dizer_dia(d) if d else "",
                    "atrasado": bool(d and d < hoje().isoformat()),
                }
            )
    r["pendentes"].sort(key=lambda i: (ORDEM.index(i["passo"]), i["data"] or ""))

    com_caso_ativo, descobertos = set(), {}
    for k in casos.values():
        if k["campos"].get("situacao", "ativo") != "ativo":
            continue
        cli = k["campos"]["cliente"]
        com_caso_ativo.add(cli)
        if any(cobre(c, k["id"]) for c in por_cliente.get(cli, [])):
            continue
        quem = k["campos"].get("responsavel")
        item = descobertos.setdefault((cli, quem), {**base(cli, quem), "casos": []})
        item["casos"].append({"id": k["id"], "titulo": k["titulo"]})
    r["sem_contrato"] = list(descobertos.values())
    r["clientes"] = len(com_caso_ativo)
    r["cobertos"] = len(com_caso_ativo - {cli for cli, _ in descobertos})
    return r


def do_ator(con: sqlite3.Connection, ator: Ator) -> dict[str, list[dict[str, Any]]]:
    s = situacao(con, ator)
    return {k: [x for x in s[k] if x["meu"]] for k in ("pendentes", "sem_contrato")}


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Para o sócio: contrato de outra pessoa parado sem assinatura ou já vencido."""
    parados: dict[str, list[str]] = {}
    for x in situacao(con, ator)["pendentes"]:
        if x["meu"] or not (x["atrasado"] or x.get("dias", 0) >= SEM_ASSINATURA):
            continue
        frase = f"{x['cliente']}, {x['titulo']}. {x['frase']}"
        parados.setdefault(x["quem"].split()[0], []).append(frase)
    return [
        f"Contrato de honorários com {quem}: {frases[0]}"
        if len(frases) == 1
        else f"{len(frases)} contratos de honorários parados com {quem}."
        for quem, frases in parados.items()
    ]


def dizer(d: dict[str, list[dict[str, Any]]]) -> str:
    """Uma frase para o cartão da caixa de entrada."""
    n = {p: sum(x["passo"] == p for x in d["pendentes"]) for p in ORDEM}
    partes = [
        n["assinar"] and f"{n['assinar']} sem assinatura",
        n["vencer"] and f"{n['vencer']} para renovar",
        n["reajustar"] and f"{n['reajustar']} para reajustar",
    ]
    if sem := len({x["cliente_id"] for x in d["sem_contrato"]}):
        partes.append("1 cliente sem contrato" if sem == 1 else f"{sem} clientes sem contrato")
    return ", ".join(p for p in partes if p)


def modelos(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    """Os modelos e as pastas da casa, e quais dos três básicos ainda faltam."""
    clausula, p = clausula_visivel(ator)
    itens = [
        {"id": x["id"], "titulo": x["titulo"], **json.loads(x["campos_json"])}
        for x in con.execute(
            f"SELECT n.id, n.titulo, n.campos_json FROM nota n WHERE {clausula} "
            "AND n.tipo = 'conhecimento' "
            "AND json_extract(n.campos_json, '$.categoria') IN ('modelo', 'pasta') "
            "ORDER BY n.titulo",
            p,
        )
    ]
    titulos = [pessoas.normalizar(x["titulo"]) for x in itens]
    return {
        "itens": itens,
        "faltam": [n for n, palavra in MODELOS.items() if not any(palavra in t for t in titulos)],
    }


def ver(banco: Path, ator: Ator) -> dict[str, Any]:
    with db.leitura(banco) as con:
        s, m = dict(situacao(con, ator)), modelos(con, ator)
    ve_todos = ator.papel in ("socio", "controladoria", "secretaria")
    for k in ("pendentes", "sem_contrato"):
        visiveis = [x for x in s[k] if x["meu"] or ve_todos]
        s[k] = sorted(map(dict, visiveis), key=lambda x: not x["meu"])
    for x in s["pendentes"]:
        if x["passo"] == "assinar":
            x["lembrete"] = (
                f"Olá! Falta a sua assinatura no contrato de honorários: {x['titulo']}. "
                "Você recebeu o documento? Se precisar, mandamos de novo."
            )
            numero = pessoas.whatsapp(x["telefone"])
            x["whatsapp"] = f"https://wa.me/{numero}?text={quote(x['lembrete'])}"
    return {**s, "modelos": m}


# ---------------------------------------------------------------- os botões da tela


def agir(banco: Path, ator: Ator, contrato_id: str, acao: str, data: str = "") -> dict[str, Any]:
    """`data`: a nova data de fim ou, no reajuste, a que estava na tela."""
    exigir_decisao(ator)
    with db.transacao(banco) as con:
        linha = nota_visivel(con, ator, contrato_id)
        if linha["tipo"] != "contrato":
            raise Invalido("Isto não é um contrato.")
        c = json.loads(linha["campos_json"])
        if acao == "assinado":
            mudar = {"situacao": "assinado", "assinado_em": hoje().isoformat()}
            frase = "Anotado: contrato assinado."
        elif acao == "nova_data":
            mudar, frase = {"fim": _nova_data(c, data)}, f"Renovado até {_br(data)}."
        elif acao == "reajustei":
            if data != c.get("reajuste_em"):
                raise Conflito("Este reajuste já foi anotado.", "Atualize a página.")
            mudar = {"reajuste_em": _um_ano_depois(data)}
            frase = f"Anotado. O próximo é em {_br(mudar['reajuste_em'])}."
        else:
            mudar, frase = {"situacao": "encerrado"}, "Encerrado."
        caderno.aplicar_mudanca(con, ator, linha, mudar)
    return {"id": contrato_id, "mensagem": frase}


def ligar(banco: Path, ator: Ator, casos: list[str], link: str, motivo: str) -> dict[str, Any]:
    """Casos sem contrato: a pessoa cola o link do que existe ou diz por que não terá (R-176)."""
    exigir_decisao(ator)
    link, motivo = link.strip(), motivo.strip()
    if not casos or not (link or motivo):
        raise Invalido("Cole o link do contrato ou diga por que não terá contrato.")
    clausula, p = clausula_visivel(ator)
    with db.transacao(banco) as con:
        if link:  # o arquivo já é de outro contrato do cliente: os casos entram nele
            cliente = json.loads(nota_visivel(con, ator, casos[0])["campos_json"]).get("cliente")
            ja = con.execute(
                f"SELECT n.* FROM nota n WHERE {clausula} AND n.tipo = 'contrato' "
                "AND json_extract(n.campos_json, '$.link') = :link "
                "AND json_extract(n.campos_json, '$.cliente') = :cliente "
                "AND json_extract(n.campos_json, '$.abrange') = 'casos' "
                "AND json_extract(n.campos_json, '$.situacao') != 'encerrado'",
                {**p, "link": link, "cliente": cliente},
            ).fetchone()
            if ja:
                todos = [*json.loads(ja["campos_json"])["casos"], *casos]
                mudar = {"casos": list(dict.fromkeys(todos))}
                caderno.aplicar_mudanca(con, ator, ja, mudar)
                return {"id": ja["id"], "mensagem": "Anotado: o contrato cobre estes casos."}
        titulos = "; ".join(nota_visivel(con, ator, c)["titulo"] for c in casos)
        campos = {"casos": casos, "situacao": "assinado", "link": link, "o_que": titulos}
        if not link:
            campos = {"casos": casos, "situacao": "dispensado", "o_que": f"{titulos}: {motivo}"}
        r = caderno.registrar_em(con, ator, "contrato", campos)
    return {"id": r["id"], "mensagem": "Contrato ligado." if link else "Anotado: sem contrato."}


def aviso_do_caso(con: sqlite3.Connection, caso_id: str) -> list[str]:
    """Ao cadastrar um caso: a hora de lembrar do contrato é esta (R-176)."""
    caso = con.execute("SELECT campos_json FROM nota WHERE id = ?", (caso_id,)).fetchone()
    cliente = json.loads(caso["campos_json"])["cliente"]
    for x in con.execute(
        "SELECT campos_json FROM nota WHERE tipo = 'contrato' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.cliente') = ?",
        (cliente,),
    ):
        if cobre(json.loads(x["campos_json"]), caso_id):
            return []
    return ["Nenhum contrato de honorários cobre este caso ainda: pergunte onde está."]


def _nova_data(c: dict[str, Any], data: str) -> str:
    try:
        date.fromisoformat(data)
    except ValueError:
        raise Invalido("Diga a nova data de fim.") from None
    if c.get("fim") and data <= c["fim"]:
        raise Invalido(f"A nova data precisa ser depois de {_br(c['fim'])}.")
    return data


def _um_ano_depois(data: str) -> str:
    """O primeiro aniversário que ainda não passou."""
    anos = 1
    while (d := contagem.somar_meses(date.fromisoformat(data), 12 * anos)) <= hoje():
        anos += 1
    return d.isoformat()
