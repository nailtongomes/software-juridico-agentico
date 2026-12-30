"""O cadastro mínimo, para nada ficar fora da agenda, e o que ainda falta nele (R-468 a R-470).

Publicação de processo que ninguém cadastrou não espera a carteira ficar pronta: o diário já disse
número, vara e partes, e com isso nascem o processo, o caso e o cliente. Quem é o cliente ninguém
adivinha: na dúvida, o caso fica em "Cliente a identificar" até a pessoa dizer, e a resposta dela
corrige todos os processos daquele nome.
"""

import json
import re
import sqlite3
from typing import Any

from prumo import achados, avisos, caderno, distribuicao, pessoas
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import SemPermissao

A_IDENTIFICAR = distribuicao.SEM_NOME
_LADO = {"A": "ativo", "P": "passivo"}
# quem pode dar destino à publicação pode deixar nascer o que ela exige, com um só aviso
_CONSEQUENCIA = {"servico": False, "avisar": False, "conferir_papel": False}


def _digitos(numero: str | None) -> str:
    return re.sub(r"\D", "", numero or "")


def cadastrar(con: sqlite3.Connection, ator: Ator, numero: str) -> dict[str, Any] | None:
    """O processo que o diário mostrou vira cliente, caso e processo. None: o diário só o trouxe por
    outro caminho, e aí falta alguém dizer de quem é."""
    x = next((a for a in achados.resolver(con, "") if _digitos(a["numero"]) == numero), None)
    if not x:
        return None
    if x["sigiloso"] and ator.papel != "socio":
        raise SemPermissao(
            "Processo em segredo de justiça: quem cadastra é um sócio.",
            "Peça a ele. Até lá, a publicação aparece na agenda no dia em que pode vencer.",
            regra="R-468",
        )
    nome = x["cliente"] or x["provavel"] or x["foi_cliente"] or A_IDENTIFICAR
    orgao = " · ".join(filter(None, (x["tribunal"], x["orgao"])))
    do_caso = {**_lados(x["partes"], nome), "area": x["area"] or None}
    cliente = _cliente(con, ator, nome)
    do_caso |= distribuicao.de_quem(con, ator, cliente, [x["oab"], *x["oabs"].split(";")])
    # só o Prumo põe na fila
    na_fila = {distribuicao.ESPERA: True} if do_caso.pop(distribuicao.ESPERA, None) else None
    if x["sigiloso"]:
        do_caso["sigiloso"] = True
    caso = caderno.registrar_em(
        con,
        ator,
        "caso",
        {
            **do_caso,
            "titulo": _titulo(con, nome, do_caso, x),
            "cliente": cliente,
        },
        origem="DJEN",
        validado=na_fila,
        **_CONSEQUENCIA,
    )
    processo = caderno.registrar_em(
        con,
        ator,
        "processo",
        {"numero": x["numero"], "caso": caso["id"], "orgao": orgao, "classe": x["classe"]},
        **_CONSEQUENCIA,
    )
    return {
        "caso": caso["id"],
        "processo": processo["id"],
        "titulo": caso["titulo"],
        "sem_cliente": nome == A_IDENTIFICAR,
    }


def _cliente(con: sqlite3.Connection, ator: Ator, nome: str) -> str:
    alvo = pessoas.normalizar(nome)
    clausula, p = clausula_visivel(ator)
    for x in con.execute(
        f"SELECT n.id, n.titulo FROM nota n WHERE n.tipo = 'cliente' AND n.arquivada = 0 "
        f"AND {clausula} ORDER BY n.rowid",
        p,
    ):
        if pessoas.normalizar(x["titulo"]) == alvo:
            return x["id"]
    campos = {"nome": nome}
    if nome == A_IDENTIFICAR:
        campos["noticias"] = "nao"
    return caderno.registrar_em(con, ator, "cliente", campos, **_CONSEQUENCIA)["id"]


def _lados(partes: str | None, nome: str) -> dict[str, Any]:
    """De que lado está o cliente e quem é a outra parte, pelo que o diário disse."""
    alvo, polo, outras = pessoas.normalizar(nome), None, []
    for parte in filter(None, (partes or "").split("; ")):
        quem, _, letra = parte.rpartition(" (")
        quem, letra = (quem, letra[:1]) if quem else (parte, "")
        if pessoas.normalizar(quem) == alvo:
            polo = _LADO.get(letra)
        else:
            outras.append((quem, letra))
    if polo:  # litisconsorte não é a parte contrária
        outras = [(q, letra) for q, letra in outras if _LADO.get(letra) != polo]
    r = {"polo": polo}
    if nome != A_IDENTIFICAR and outras:
        r["parte_contraria"] = ", ".join(q for q, _ in outras[:3])
    return {k: v for k, v in r.items() if v}


def _titulo(con: sqlite3.Connection, nome: str, do_caso: dict[str, Any], x: dict[str, Any]) -> str:
    if nome == A_IDENTIFICAR:
        titulo = " x ".join(achados.nomes_de(x["partes"])[:2]) or f"Processo {x['numero']}"
    elif contra := do_caso.get("parte_contraria"):
        titulo = f"{nome} x {contra}"
    else:
        titulo = f"{nome} — {do_caso.get('area') or x['numero']}"
    return f"{titulo} ({x['numero']})" if ja_ha(con, titulo) else titulo


def ja_ha(con: sqlite3.Connection, titulo: str) -> bool:
    return bool(
        con.execute(
            "SELECT 1 FROM nota WHERE tipo = 'caso' AND arquivada = 0 AND titulo = ?", (titulo,)
        ).fetchone()
    )


# ---------------------------------------------------------------- quem é o cliente


def _sem_cliente(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT c.*, json_extract(p.campos_json, '$.numero') AS numero FROM nota c "
        "JOIN nota k ON k.id = json_extract(c.campos_json, '$.cliente') AND k.titulo = ? "
        "JOIN nota p ON p.tipo = 'processo' AND p.caso_id = c.id AND p.arquivada = 0 "
        "WHERE c.tipo = 'caso' AND c.arquivada = 0",
        (A_IDENTIFICAR,),
    ).fetchall()


def _com_a_parte_contraria(con: sqlite3.Connection) -> list[sqlite3.Row]:
    """O diário fez supor um cliente, e a pessoa disse que é a outra parte."""
    nao_sao = {x["nome"] for x in con.execute("SELECT nome FROM parte_dita WHERE cliente = 0")}
    if not nao_sao:
        return []
    return [
        x
        for x in con.execute(
            "SELECT c.*, k.titulo AS cliente, json_extract(p.campos_json, '$.numero') AS numero "
            "FROM nota c JOIN nota k ON k.id = json_extract(c.campos_json, '$.cliente') "
            "JOIN nota p ON p.tipo = 'processo' AND p.caso_id = c.id AND p.arquivada = 0 "
            "WHERE c.tipo = 'caso' AND c.arquivada = 0"
        )
        if pessoas.normalizar(x["cliente"]) in nao_sao
    ]


def a_identificar(con: sqlite3.Connection) -> set[str]:
    """Os números que já estão na carteira e ainda esperam a pessoa dizer quem é o cliente."""
    return {_digitos(x["numero"]) for x in _sem_cliente(con)}


def identificar(con: sqlite3.Connection, ator: Ator) -> int:
    """A pessoa disse quem é cliente: os casos que esperavam por isso ganham o cliente, o lado e a
    parte contrária."""
    presos = [*_sem_cliente(con), *_com_a_parte_contraria(con)]
    if not presos:
        return 0
    por = {_digitos(a["numero"]): a for a in achados.resolver(con, "")}
    feitos = 0
    for caso in presos:
        x = por.get(_digitos(caso["numero"]))
        if not x or not (x["cliente"] and avisos.enxerga(con, ator.pessoa_id, caso["id"])):
            continue
        do_caso = _lados(x["partes"], x["cliente"])
        novo = {
            **do_caso,
            "titulo": _titulo(con, x["cliente"], do_caso, x),
            "cliente": _cliente(con, ator, x["cliente"]),
        }
        caderno.aplicar_mudanca(con, ator, caso, novo, acao="identificou o cliente")
        distribuicao.pelo_cliente(con, ator, caso["id"])
        feitos += 1
    return feitos


# ---------------------------------------------------------------- o que falta (R-470)

FALTAS = (
    # tipo, campos (basta um), o que se diz, por que faz falta
    ("caso", ("polo",), "sem dizer de que lado está o cliente", "o prazo dele cai em Dúvida"),
    ("cliente", ("telefone", "email"), "sem telefone nem e-mail", "não dá para mandar notícia"),
    ("cliente", ("cpf_cnpj",), "sem CPF ou CNPJ", "não dá para achar repetidos nem procurar ações"),
    ("processo", ("orgao",), "sem a vara", "os feriados do lugar ficam de fora da conta"),
    ("caso", ("area",), "sem área", "os relatórios por área saem furados"),
)
NOME = {
    "caso": ("caso", "casos"),
    "cliente": ("cliente", "clientes"),
    "processo": ("processo", "processos"),
}
NOMES_NA_LISTA = 5


def faltas(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """O que ainda falta no cadastro, do que mais atrapalha ao que menos, com alguns nomes."""
    clausula, p = clausula_visivel(ator)
    notas: dict[str, list[dict[str, Any]]] = {"caso": [], "cliente": [], "processo": []}
    for x in con.execute(
        "SELECT n.id, n.tipo, n.titulo, n.campos_json FROM nota n WHERE n.arquivada = 0 AND "
        f"n.tipo IN ('caso', 'cliente', 'processo') AND {clausula} ORDER BY n.rowid",
        p,
    ):
        c = json.loads(x["campos_json"])
        if c.get("situacao") not in ("encerrado", "arquivado") and x["titulo"] != A_IDENTIFICAR:
            notas[x["tipo"]].append({"id": x["id"], "titulo": x["titulo"], **c})
    r = []
    visiveis = {n["id"] for n in notas["caso"]}
    if presos := [x for x in _sem_cliente(con) if x["id"] in visiveis]:
        r.append(
            _falta("caso", "sem cliente definido", "ninguém responde pela notícia dele", presos)
        )
        r[0]["como"] = "`diario` com `processos` traz as perguntas; a resposta vai em `trazer`"
    sem_dono = {x["id"] for x in presos}
    for tipo, campos, dito, porque in FALTAS:
        fora = sem_dono if "polo" in campos else set()  # quem não tem cliente não tem lado
        dele = [n for n in notas[tipo] if n["id"] not in fora and not any(n.get(c) for c in campos)]
        if dele:
            r.append(_falta(tipo, dito, porque, dele))
    return r


def _falta(tipo: str, dito: str, porque: str, quais: list[Any]) -> dict[str, Any]:
    n = len(quais)
    return {
        "dito": f"{n} {NOME[tipo][n > 1]} {dito}",
        "porque": porque,
        "nomes": [{"id": x["id"], "titulo": x["titulo"]} for x in quais[:NOMES_NA_LISTA]],
        "mais": max(0, n - NOMES_NA_LISTA),
        "como": "",
    }
