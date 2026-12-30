"""O caderninho de cada assento: ajustes curtos ao jeito de trabalhar (R-500 a R-504, D-327).

A IA do assento propõe, com o motivo e o processo que o provocou. Alguém aceita ou, sem resposta em
7 dias, ele entra sozinho, um por vez, para dar para medir. O que piora sai; o que vence sem ganho
também. Nada se apaga: cada passo é um registro no histórico, e o estado se calcula dele.
"""

import json
import re
import sqlite3
from datetime import date, timedelta
from typing import Any

from prumo import caderno, colunas, importacao, medidas, pessoas
from prumo.acesso import Ator
from prumo.erros import Conflito, Invalido, NaoEncontrado
from prumo.ids import novo_id
from prumo.relogio import hoje, local

ACAO = "caderninho"
MAX = 10  # ajustes por assento, entre os que valem e os propostos
PROPOSTOS = 3  # à espera de resposta: mais do que isso ninguém lê
LETRAS = 300
ESPERA = 7  # dias para alguém responder, antes de entrar sozinho
VALE = 60
ESQUECE = 30  # o que só entra com um sim, e ninguém respondeu
LADO = 20  # respostas de cada lado para comparar
UM_POR_VEZ = 14  # dias que um ajuste tem para ser medido sem outro entrar sozinho
FOLGA = 0.05

# o que nunca entra sem uma pessoa dizer sim. Na dúvida, a palavra fica na lista: o custo é um toque
CUIDADO = (
    ("prazo", r"prazo|data fatal|dias uteis|vencimento|recurs|intimac|citac"),
    ("dispensa", r"dispens|descart|ignor|desconsider|nao precis|pular?\b|pule"),
    ("sigilo", r"sigil|segredo|confidenc"),
    ("acesso", r"acess|senha|login|certificad|permiss|token|chave|captcha|codigo d"),
    (
        "envio para fora",
        r"envi[ae]|mand[ae]|encaminh|e-?mail|whats|telefon|mensag|publi(que|car)|post(e|ar)\b|"
        r"compartilh|https?:|www\.|@",
    ),
    ("conferência", r"sem (conferir|trecho|prova|o ok)|confer|aprov|regra|instruc|\bok\b"),
)
NUMEROS = re.compile(r"\d[\d.\-/]{9,}\d")


# ---------------------------------------------------------------- ler


def todos(con: sqlite3.Connection, assento: str = "") -> list[dict[str, Any]]:
    """Cada ajuste e a situação de hoje, do mais antigo ao mais novo."""
    r: dict[str, dict[str, Any]] = {}
    for e in con.execute(
        "SELECT quando, pessoa_id, agente, depois_json FROM evento WHERE acao = ? ORDER BY rowid",
        (ACAO,),
    ):
        d = json.loads(e["depois_json"])
        faz = d["faz"]
        if faz in ("propôs", "escreveu"):
            r[d["id"]] = {
                "id": d["id"],
                "assento": d["assento"],
                "texto": d["texto"],
                "motivo": d.get("motivo") or "",
                "processo": d.get("processo") or "",
                "da_ia": faz == "propôs",
                "de": e["agente"] if faz == "propôs" else "",
                "pessoa_id": e["pessoa_id"],
                "cuidado": d.get("cuidado") or "",
                "proposto_em": e["quando"],
                "situacao": "proposto" if faz == "propôs" else "vale",
                "valendo_de": "" if faz == "propôs" else e["quando"],
                "vale_ate": "",
                "sozinho": False,
                "porque": "",
                "mudou_em": e["quando"],
            }
            continue
        x = r[d["id"]]
        x["mudou_em"] = e["quando"]
        if d.get("pessoa"):  # alguém leu e quis: já não é o que entrou sozinho
            x["sozinho"] = False
        if faz in ("aceitou", "entrou", "mudou", "voltou"):
            x.update(situacao="vale", valendo_de=e["quando"], porque="", sozinho=faz == "entrou")
            x["texto"] = d.get("texto") or x["texto"]
        if faz in ("tirou", "saiu"):
            x.update(situacao="fora", porque=d.get("porque") or "", vale_ate="")
        elif x["da_ia"]:  # o que a pessoa escreveu não vence: só sai se ela tirar
            x["vale_ate"] = _mais(e["quando"], VALE)
    return [x for x in r.values() if not assento or x["assento"] == assento]


def _mais(quando: str, dias: int) -> str:
    return (_dia(quando) + timedelta(days=dias)).isoformat()


def _dia(quando: str) -> date:
    return date.fromisoformat(local(quando)[:10])


def valendo(con: sqlite3.Connection, assento: str, so_aceitos: bool = False) -> list[str]:
    """`so_aceitos`: para a IA da pessoa, que alcança mais do que o assento, só vai o que alguém
    leu e aceitou. O que entrou sozinho fica com a IA do assento."""
    return [
        x["texto"]
        for x in todos(con, assento)
        if x["situacao"] == "vale" and not (so_aceitos and x["sozinho"])
    ]


def entra_em(x: dict[str, Any]) -> str:
    """O primeiro dia em que entra sozinho; vazio, se só entra com um sim."""
    return "" if x["cuidado"] else _mais(x["proposto_em"], ESPERA)


# ---------------------------------------------------------------- medir


def respostas(con: sqlite3.Connection, ia_id: str, de: str = "", ate: str = "9") -> dict[str, int]:
    """Quantas sugestões alguém aceitou e recusou, pelo momento em que a IA as mandou."""
    aceitas = recusadas = 0
    for x in con.execute(
        "SELECT situacao, conferencia FROM importacao WHERE ia_id = ? AND arquivo = ? "
        "AND criada_em >= ? AND criada_em < ? AND situacao IN ('gravada', 'desfeita')",
        (ia_id, importacao.SUGESTOES, de, ate),
    ):
        n = json.loads(x["conferencia"] or "{}").get("entram") or 0
        if x["situacao"] == "gravada":
            aceitas += n
        else:
            recusadas += n
    recusadas += con.execute(
        "SELECT count(*) AS n FROM evento WHERE acao = ? "
        "AND json_extract(depois_json, '$.ia') = ? "
        "AND coalesce(json_extract(depois_json, '$.enviada_em'), quando) >= ? "
        "AND coalesce(json_extract(depois_json, '$.enviada_em'), quando) < ?",
        (importacao.RECUSOU, ia_id, de, ate),
    ).fetchone()["n"]
    return {"aceitas": aceitas, "total": aceitas + recusadas}


def efeito(con: sqlite3.Connection, x: dict[str, Any], ia_id: str) -> dict[str, Any]:
    """Antes e depois do ajuste. Só diz se melhorou com respostas bastantes dos dois lados."""
    antes = respostas(con, ia_id, ate=x["valendo_de"])
    depois = respostas(con, ia_id, de=x["valendo_de"])
    r: dict[str, Any] = {"antes": antes, "depois": depois, "deu": ""}
    if min(antes["total"], depois["total"]) >= LADO:
        muda = depois["aceitas"] / depois["total"] - antes["aceitas"] / antes["total"]
        r["deu"] = "piorou" if muda < -FOLGA else "melhorou" if muda > FOLGA else "igual"
    return r


def dizer_efeito(e: dict[str, Any]) -> str:
    a, d = e["antes"], e["depois"]
    if e["deu"]:
        return (
            f"{e['deu']}: antes, {a['aceitas']} de {a['total']} aceitas; "
            f"depois, {d['aceitas']} de {d['total']}"
        )
    return f"medindo: {min(a['total'], LADO)} de {LADO} antes, {min(d['total'], LADO)} depois"


# ---------------------------------------------------------------- escrever


def _anotar(con: sqlite3.Connection, ator: Ator, faz: str, ident: str, **dito: Any) -> None:
    caderno.evento(con, ator, ACAO, None, None, {"id": ident, "faz": faz, **dito})
    medidas.contar(con, f"ajuste: {faz}")


def _limpo(texto: Any) -> str:
    t = " ".join(str(texto or "").split())
    if not 10 <= len(t) <= LETRAS:
        raise Invalido(
            f"O ajuste tem de 10 a {LETRAS} letras; este tem {len(t)}.",
            "Uma orientação só, em uma ou duas frases.",
        )
    if colunas.CNJ.search(t) or NUMEROS.search(t):
        raise Invalido(
            "O ajuste vale para todos os casos: sem número de processo nem documento.",
            "O processo que mostrou o problema vai em `processo`.",
        )
    return t


def _cabe(con: sqlite3.Connection, assento: str, texto: str) -> None:
    dele = todos(con, assento)
    vivos = [x for x in dele if x["situacao"] != "fora"]
    igual = pessoas.normalizar(texto)
    if any(pessoas.normalizar(x["texto"]) == igual for x in vivos):
        raise Conflito("Este ajuste já está no caderninho.")
    if len(vivos) >= MAX:
        raise Conflito(f"O caderninho já tem {MAX} ajustes.", "Tire um antes de pôr outro.")


def pede_cuidado(con: sqlite3.Connection, texto: str) -> str:
    """Por que só entra com um sim. Vazio: pode entrar sozinho."""
    dito = pessoas.normalizar(texto)
    for nome, padrao in CUIDADO:
        if re.search(padrao, dito):
            return nome
    palavras = set(re.findall(r"\w{3,}", dito))
    nomes = {pessoas.normalizar(p["nome"]).split()[0] for p in pessoas.listar(con)}
    return "outra pessoa" if palavras & nomes else ""


def propor(
    con: sqlite3.Connection, quem: Ator, assento: str, texto: Any, motivo: Any, processo: str
) -> dict[str, Any]:
    """A IA do assento propõe. `processo`: o que mostrou o problema, já conferido."""
    texto, motivo = _limpo(texto), " ".join(str(motivo or "").split())[:LETRAS]
    if len(motivo) < 10:
        raise Invalido("Falta o `motivo`.", "O que deu errado sem este ajuste?")
    _cabe(con, assento, texto)
    dele = todos(con, assento)
    if sum(x["situacao"] == "proposto" for x in dele) >= PROPOSTOS:
        raise Conflito(f"Já há {PROPOSTOS} ajustes esperando resposta.", "Espere alguém responder.")
    desde = (hoje() - timedelta(days=VALE)).isoformat()
    if any(
        x["situacao"] == "fora"
        and local(x["mudou_em"])[:10] >= desde
        and pessoas.normalizar(x["texto"]) == pessoas.normalizar(texto)
        for x in dele
    ):
        raise Conflito("Este ajuste já saiu do caderninho há pouco.", "Proponha outro, ou siga.")
    ident, cuidado = novo_id("aju"), pede_cuidado(con, texto)
    _anotar(
        con,
        quem,
        "propôs",
        ident,
        assento=assento,
        texto=texto,
        motivo=motivo,
        processo=processo,
        cuidado=cuidado,
    )
    return next(x for x in todos(con, assento) if x["id"] == ident)


def escrever(con: sqlite3.Connection, ator: Ator, assento: str, texto: str) -> str:
    """A pessoa escreve: vale já, e só sai se ela tirar."""
    texto = _limpo(texto)
    _cabe(con, assento, texto)
    ident = novo_id("aju")
    _anotar(con, ator, "escreveu", ident, assento=assento, texto=texto)
    return ident


def responder(con: sqlite3.Connection, ator: Ator, ident: str, resposta: str) -> str:
    """Sim, não, renovar, voltar, ou “mudar: texto novo”."""
    x = next((y for y in todos(con) if y["id"] == ident), None)
    if not x:
        raise NaoEncontrado(f"Não achei o ajuste `{ident}`.")
    dito, situacao = pessoas.normalizar(resposta or ""), x["situacao"]
    if dito.startswith("mudar"):
        texto = _limpo(resposta.split(":", 1)[1] if ":" in resposta else "")
        if situacao == "fora":
            _cabe(con, x["assento"], texto)
        _anotar(con, ator, "mudou", ident, texto=texto)
        return "Mudado. Vale a partir do próximo lote."
    if dito.startswith(("nao", "tir", "recus")):
        if situacao == "fora":
            raise Conflito("Este ajuste já saiu.")
        dela = "alguém recusou" if situacao == "proposto" else "alguém tirou"
        _anotar(con, ator, "tirou", ident, porque=dela)
        return "Recusado." if situacao == "proposto" else "Tirado. Dá para voltar atrás."
    if dito.startswith(("sim", "aceit", "ok", "volt", "renov")):
        if situacao == "proposto":
            _anotar(con, ator, "aceitou", ident)
            return f"Aceito. Vale por {VALE} dias, a partir do próximo lote."
        if situacao == "fora":
            _cabe(con, x["assento"], x["texto"])
            _anotar(con, ator, "voltou", ident)
            return "Voltou a valer."
        _anotar(con, ator, "renovou", ident, pessoa=True)
        return f"Renovado por mais {VALE} dias."
    raise Invalido(
        "Responda sim, não, renovar ou “mudar: o texto novo”.", "Pergunte à pessoa.", regra="R-501"
    )


# ---------------------------------------------------------------- a esteira


def acertar(
    con: sqlite3.Connection, prumo: Ator, assento: str, ia_id: str, abre: bool
) -> list[str]:
    """Uma vez por dia: sai o que piorou ou venceu, e entra no máximo um que ninguém respondeu.

    `abre`: há quem trabalhe no assento, e ele não está parado. Sem isso, nada entra sozinho."""
    feitos = []
    for x in todos(con, assento):
        if not x["da_ia"] or x["situacao"] != "vale":
            continue
        e = efeito(con, x, ia_id) if ia_id else None
        venceu = x["vale_ate"] <= hoje().isoformat()
        if e and e["deu"] == "piorou":
            _anotar(con, prumo, "saiu", x["id"], porque=dizer_efeito(e))
        elif venceu and e and e["deu"] == "melhorou":
            _anotar(con, prumo, "renovou", x["id"], porque=dizer_efeito(e))
        elif venceu:
            _anotar(con, prumo, "saiu", x["id"], porque=f"venceu em {VALE} dias sem melhora medida")
        else:
            continue
        feitos.append(x["id"])
    dele = todos(con, assento)
    medindo = (hoje() - timedelta(days=UM_POR_VEZ)).isoformat()
    ocupada = any(
        x["da_ia"]
        and x["situacao"] == "vale"
        and local(x["valendo_de"])[:10] > medindo
        and not (ia_id and efeito(con, x, ia_id)["deu"])
        for x in dele
    )
    for x in dele:
        if x["situacao"] != "proposto":
            continue
        if x["cuidado"]:
            if _mais(x["proposto_em"], ESQUECE) <= hoje().isoformat():
                _anotar(con, prumo, "saiu", x["id"], porque="ninguém respondeu em 30 dias")
                feitos.append(x["id"])
        elif abre and not ocupada and entra_em(x) <= hoje().isoformat():
            _anotar(con, prumo, "entrou", x["id"])
            feitos.append(x["id"])
            ocupada = True
    return feitos
