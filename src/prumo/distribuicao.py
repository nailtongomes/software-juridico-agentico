"""De quem é cada processo que chega, e a fila do que ninguém sabe (R-507 a R-509).

A publicação vai para quem responde pelo processo. Processo novo segue esta ordem: quem cuida do
cliente; o advogado da casa que está na publicação, se é um só; e, sem um nem outro, a fila
“Distribuir”. Enquanto espera, fica com alguém provisório: prazo nenhum fica sem dono.
"""

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from prumo import avisos, caderno, db, pessoas
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.agenda import RECEBEM_TRANSFERENCIA
from prumo.erros import ErroPrumo, Invalido, SemPermissao
from prumo.relogio import dizer_dia, hoje

PAPEIS = ("socio", "controladoria")
ESPERA = "a_distribuir"
# o cliente que ainda não se sabe quem é não pode ter dono: cada processo se distribui sozinho
SEM_NOME = "Cliente a identificar"
LOTE = 50


def _campos(con: sqlite3.Connection, nota_id: str | None) -> dict[str, Any]:
    x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (nota_id,)).fetchone()
    return json.loads(x["campos_json"]) if x else {}


def _advogados(con: sqlite3.Connection) -> list[dict[str, Any]]:
    """Quem pode responder por processo. O sócio que só administra fica de fora, se há outro."""
    todos = [p for p in pessoas.listar(con) if p["papel"] in RECEBEM_TRANSFERENCIA]
    nao = pessoas.nao_advogam(con)
    return [p for p in todos if p["id"] not in nao] or todos


def do_cliente(con: sqlite3.Connection, cliente: str | None) -> str | None:
    """Quem cuida do cliente, se ainda está na equipe e pode responder por processo."""
    quem = _campos(con, cliente).get("responsavel")
    return quem if quem in {p["id"] for p in _advogados(con)} else None


def de_quem(
    con: sqlite3.Connection, ator: Ator, cliente: str | None, oabs: list[str]
) -> dict[str, Any]:
    """Os campos do caso que nasce de uma publicação. `oabs`: as que o diário mostrou."""
    casa = _advogados(con)
    por_oab = {p["oab"]: p["id"] for p in casa if p["oab"]}
    na_publicacao = list(dict.fromkeys(por_oab[o] for o in oabs if o in por_oab))
    dono = do_cliente(con, cliente)
    certo = dono or (na_publicacao[0] if len(na_publicacao) == 1 else None)
    if not certo and len(casa) == 1:
        certo = casa[0]["id"]
    socios = [p["id"] for p in casa if p["papel"] == "socio"]
    provisorio = [*na_publicacao, *([ator.pessoa_id] if ator.papel in PAPEIS[:1] else []), *socios]
    responsavel = certo or next(iter(provisorio), None)
    r: dict[str, Any] = {"responsavel": responsavel} if responsavel else {}
    if outros := [p for p in na_publicacao if p != responsavel]:
        r["participantes"] = outros
    if responsavel and not certo:
        r[ESPERA] = True
    return r


# ---------------------------------------------------------------- a fila


def fila(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Um item por cliente, com o que vence antes primeiro: uma resposta resolve todos os dele."""
    if ator.papel not in PAPEIS:
        return []
    clausula, p = clausula_visivel(ator)
    nomes = pessoas.nomes(con)
    grupos: dict[str, dict[str, Any]] = {}
    for x in con.execute(
        "SELECT n.id, n.titulo, n.campos_json, k.id AS cliente, k.titulo AS nome, "
        "(SELECT min(json_extract(z.campos_json, '$.data_fatal')) FROM nota z WHERE "
        "z.tipo = 'prazo' AND z.caso_id = n.id AND z.arquivada = 0 AND "
        "json_extract(z.campos_json, '$.situacao') NOT IN ('cumprido', 'dispensado', 'perdido')) "
        "AS vence FROM nota n JOIN nota k ON k.id = json_extract(n.campos_json, '$.cliente') "
        f"WHERE n.tipo = 'caso' AND json_extract(n.campos_json, '$.{ESPERA}') = 1 AND {clausula} "
        "ORDER BY vence IS NULL, vence, n.rowid",
        p,
    ):
        solto = x["nome"] == SEM_NOME
        g = grupos.setdefault(
            x["id"] if solto else x["cliente"],
            {"titulo": x["titulo"] if solto else x["nome"], "casos": [], "vence": x["vence"]},
        )
        g["casos"].append(x["titulo"])
        g["com"] = nomes.get(json.loads(x["campos_json"]).get("responsavel"), "")
    return [
        {
            "id": i,
            "titulo": g["titulo"],
            "casos": g["casos"][:3],
            "quantos": len(g["casos"]),
            "com": g["com"],
            "vence": dizer_dia(g["vence"]) if g["vence"] else "",
        }
        for i, g in grupos.items()
    ]


def advogados(con: sqlite3.Connection) -> list[dict[str, str]]:
    return [{"id": p["id"], "nome": p["nome"]} for p in _advogados(con)]


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    espera = fila(con, ator)
    if not espera:
        return []
    n = sum(x["quantos"] for x in espera)
    nomes = ", ".join(x["titulo"] for x in espera[:3]) + ("…" if len(espera) > 3 else "")
    quantos = "1 processo novo espera" if n == 1 else f"{n} processos novos esperam"
    return [f"{quantos} você dizer de que advogado é: {nomes}. Está em “Para decidir”."]


# ---------------------------------------------------------------- dizer de quem é


def distribuir(banco: Path, ator: Ator, alvo: str, para: str) -> dict[str, Any]:
    """O cliente (e o que é dele e ninguém tinha escolhido) ou um processo só passa a ser de
    `para`. O que já era de alguém por escolha não muda aqui: isso é `passar`."""
    exigir_decisao(ator)
    if ator.papel not in PAPEIS:
        raise SemPermissao(
            "Quem distribui é um sócio ou a controladoria.", "Peça a um deles.", regra="R-509"
        )
    with db.transacao(banco) as con:
        linha = caderno.nota_visivel(con, ator, alvo)
        pessoa = pessoas.resolver(con, para, ator.pessoa_id)
        if pessoa not in {p["id"] for p in _advogados(con)}:
            raise Invalido(
                f"{pessoas.nomes(con).get(pessoa)} não responde por processo.",
                "Diga o nome de um advogado ou sócio.",
                regra="R-509",
            )
        if linha["tipo"] == "cliente" and linha["titulo"] != SEM_NOME:
            return _o_cliente(con, ator, linha, pessoa)
        if linha["tipo"] != "caso":
            raise Invalido("Distribui-se um cliente ou um caso.", regra="R-509")
        if not json.loads(linha["campos_json"]).get(ESPERA):
            raise Invalido(
                "Este caso já tem quem responda por ele.", "Para mudar, `passar`.", regra="R-88"
            )
        prazos = _um_caso(con, ator, linha, pessoa)
        nome = pessoas.nomes(con)[pessoa]
        return {
            "id": linha["id"],
            "mensagem": f"{linha['titulo']} agora é com {nome}{_e_os_prazos(prazos)}.",
        }


def clientes(banco: Path, ator: Ator, ditos: str, para: str) -> dict[str, Any] | None:
    """“Os clientes A, B e C são do Bruno”. Nada, se o que foi dito não é nome de cliente.

    Um nome que serve a dois clientes para tudo: ninguém fica com o cliente errado (R-508)."""
    nomes = [x.strip() for x in re.split(r"[,;\n]", str(ditos)) if x.strip()]
    if not nomes:
        return None
    achados = []
    with db.leitura(banco) as con:
        for nome in nomes[:LOTE]:
            try:
                achados.append(caderno.achar(con, ator, nome, ("cliente",)))
            except ErroPrumo:
                if len(nomes) == 1:
                    return None  # é um caso, um prazo ou uma pessoa: `passar` resolve
                raise
    if len(nomes) > LOTE:
        raise Invalido(f"Até {LOTE} clientes de cada vez.", "Divida a lista.", regra="R-509")
    if any(x["tipo"] != "cliente" for x in achados):
        return None
    feitos = [distribuir(banco, ator, x["id"], para) for x in achados]
    if len(feitos) == 1:
        return feitos[0]
    return {
        "ids": [x["id"] for x in feitos],
        "mensagem": "\n".join(f"- {x['mensagem']}" for x in feitos),
    }


def _o_cliente(
    con: sqlite3.Connection, ator: Ator, cliente: sqlite3.Row, pessoa: str
) -> dict[str, Any]:
    nomes = pessoas.nomes(con)
    if json.loads(cliente["campos_json"]).get("responsavel") != pessoa:
        caderno.aplicar_mudanca(
            con, ator, cliente, {"responsavel": pessoa}, acao="distribuiu", conferir_papel=False
        )
    casos = con.execute(
        "SELECT * FROM nota WHERE tipo = 'caso' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.cliente') = ? "
        "AND json_extract(campos_json, '$.situacao') != 'encerrado'",
        (cliente["id"],),
    ).fetchall()
    vao = [x for x in casos if json.loads(x["campos_json"]).get(ESPERA)]
    prazos = sum(_um_caso(con, ator, x, pessoa) for x in vao)
    ficam = [x for x in casos if x not in vao]
    ficam = [x for x in ficam if json.loads(x["campos_json"]).get("responsavel") != pessoa]
    n = len(vao)
    dita = f"{cliente['titulo']} agora é com {nomes[pessoa]}"
    if n:
        dita += f": {n} {'processo' if n == 1 else 'processos'}{_e_os_prazos(prazos)}"
    dita += f". Processo novo deste cliente já nasce com {nomes[pessoa].split()[0]}."
    if ficam:
        dita += (
            f" {len(ficam)} {'caso segue' if len(ficam) == 1 else 'casos seguem'} com quem já "
            "cuidava: para mudar, `passar`."
        )
    return {"id": cliente["id"], "casos": n, "ficaram": len(ficam), "mensagem": dita}


def _um_caso(con: sqlite3.Connection, ator: Ator, caso: sqlite3.Row, pessoa: str) -> int:
    """Muda o responsável e leva o que estava aberto com o provisório. Devolve quantos prazos."""
    c = json.loads(caso["campos_json"])
    antes, juntos = c["responsavel"], set(c.get("participantes") or [])
    if antes in {p["id"] for p in _advogados(con)}:  # estava na publicação: segue vendo o caso
        juntos.add(antes)
    juntos.discard(pessoa)
    caderno.aplicar_mudanca(
        con,
        ator,
        caso,
        {"responsavel": pessoa, ESPERA: None, "participantes": sorted(juntos) or None},
        liberar=("responsavel", ESPERA),
        acao="distribuiu",
        avisar=False,
        conferir_papel=False,
    )
    if antes == pessoa:
        return 0
    avisos.avisar(con, ator, pessoa, "distribuido", caso["id"])
    prazos = 0
    for tipo, campo, aberto in (
        ("prazo", "responsavel", "NOT IN ('cumprido', 'dispensado', 'perdido')"),
        ("tarefa", "quem", "!= 'feito'"),
        ("compromisso", "dono", ""),
    ):
        onde = (
            f"AND json_extract(campos_json, '$.situacao') {aberto}"
            if aberto
            else ("AND substr(json_extract(campos_json, '$.quando'), 1, 10) >= :dia")
        )
        for x in con.execute(
            f"SELECT * FROM nota WHERE tipo = '{tipo}' AND caso_id = :caso AND arquivada = 0 "
            f"AND json_extract(campos_json, '$.{campo}') = :de {onde}",
            {"caso": caso["id"], "de": antes, "dia": hoje().isoformat()},
        ).fetchall():
            caderno.aplicar_mudanca(
                con,
                ator,
                x,
                {campo: pessoa},
                liberar=(campo,),
                acao="distribuiu",
                avisar=False,
                conferir_papel=False,
                ver_agenda=False,
            )
            prazos += tipo != "compromisso"
    return prazos


def pelo_cliente(con: sqlite3.Connection, ator: Ator, caso_id: str) -> None:
    """Agora se sabe quem é o cliente: se alguém já cuida dele, o caso sai da fila."""
    caso = con.execute("SELECT * FROM nota WHERE id = ?", (caso_id,)).fetchone()
    c = json.loads(caso["campos_json"])
    if c.get(ESPERA) and (dono := do_cliente(con, c.get("cliente"))):
        _um_caso(con, ator, caso, dono)


def _e_os_prazos(n: int) -> str:
    return "" if not n else ", com 1 prazo" if n == 1 else f", com {n} prazos"
