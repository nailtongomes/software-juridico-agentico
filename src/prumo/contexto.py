"""Contexto montado e linha do tempo: a IA entende um caso numa chamada só.

`contexto(..., para="equipe")` traz tudo o que a pessoa pode ver, para trabalhar.
`contexto(..., para="cliente")` traz só o que se pode contar ao cliente: situação, processos,
com quem está, próximos compromissos e movimentações. Ficam de fora notas internas, conhecimento,
pedidos, valores do escritório e comentários (R-97). A IA reescreve em linguagem simples.

Tudo passa pela cláusula de visibilidade (R-95): o que a pessoa não vê não entra nem como
contagem.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any

from prumo import (
    avisos,
    cobrancas,
    codigos,
    contratos,
    db,
    dinheiro,
    leads,
    noticias,
    pendencias,
    pessoas,
    propositura,
    provisao,
)
from prumo.acesso import Ator, clausula_visivel
from prumo.caderno import achar, nota_visivel
from prumo.erros import Invalido
from prumo.relogio import hoje, local

LIMITE_ITENS = 8  # por seção: o contexto cabe em ~2 mil palavras
MAX_TRECHO = 280  # letras de comentário e notícia: o resto está em `ler`
CUMPRIDOS, NOTICIAS = 5, 3
ENCERRADOS_PRAZO = ("cumprido", "dispensado", "perdido")
TIPOS_COM_CLIENTE = ("audiencia", "pericia", "atendimento")  # compromissos que o cliente vê


def _notas(
    con: sqlite3.Connection, ator: Ator, extra: str, params: dict[str, Any], ordem: str
) -> list[dict[str, Any]]:
    clausula, p = clausula_visivel(ator)
    linhas = con.execute(
        f"SELECT n.id, n.tipo, n.titulo, n.campos_json, n.corpo_md, n.atualizada_em, "
        f"n.criada_em, n.dono_id FROM nota n WHERE {clausula} AND {extra} ORDER BY {ordem}",
        {**p, **params},
    ).fetchall()
    return [
        {
            "id": x["id"],
            "tipo": x["tipo"],
            "titulo": x["titulo"],
            "campos": json.loads(x["campos_json"]),
            "corpo_md": x["corpo_md"],
            "atualizada_em": x["atualizada_em"],
            "criada_em": x["criada_em"],
            "dono_id": x["dono_id"],
        }
        for x in linhas
    ]


def _corte(itens: list[Any]) -> dict[str, Any]:
    return {"itens": itens[:LIMITE_ITENS], "mais": max(0, len(itens) - LIMITE_ITENS)}


def _trecho(texto: str | None) -> str:
    t = " ".join((texto or "").split())
    return t if len(t) <= MAX_TRECHO else t[:MAX_TRECHO].rsplit(" ", 1)[0] + "…"


def _travados(
    prazos: list[dict[str, Any]], tarefas: list[dict[str, Any]], quem: dict[str, str]
) -> list[dict[str, Any]]:
    """O que alguém disse que não anda, do mais antigo ao mais novo: é o que se lê primeiro."""
    itens = [
        {
            "id": x["id"],
            "o_que": x["campos"].get("descricao") or x["campos"].get("o_que"),
            "quem": quem.get(x["campos"].get("responsavel") or x["campos"].get("quem"), ""),
            "motivo": x["campos"]["travou"],
            "desde": x["campos"].get("travou_em"),
        }
        for x in (*prazos, *tarefas)
        if x["campos"].get("travou")
    ]
    return sorted(itens, key=lambda x: x["desde"] or "")


def _encerrados(con: sqlite3.Connection, ator: Ator, caso_id: str) -> dict[str, Any]:
    """Os últimos prazos encerrados e como: com o comprovante, ou por quê (R-316)."""
    clausula, p = clausula_visivel(ator)
    linhas = con.execute(
        "SELECT n.id, n.campos_json, n.atualizada_em, (SELECT max(json_extract(d.campos_json, "
        "'$.protocolado_em')) FROM nota d WHERE d.tipo = 'documento' AND d.arquivada = 0 "
        "AND json_extract(d.campos_json, '$.trabalho') = n.id "
        "AND json_extract(d.campos_json, '$.papel') = 'comprovante' "
        "AND json_extract(d.campos_json, '$.situacao') != 'recusado') AS protocolo "
        f"FROM nota n WHERE {clausula} AND n.caso_id = :caso AND n.tipo = 'prazo' "
        f"AND json_extract(n.campos_json, '$.situacao') IN {ENCERRADOS_PRAZO}",
        {**p, "caso": caso_id},
    ).fetchall()
    itens = []
    for x in linhas:
        c = json.loads(x["campos_json"])
        itens.append(
            {
                "id": x["id"],
                "o_que": c.get("descricao"),
                "data_fatal": c.get("data_fatal"),
                "situacao": c["situacao"],
                "quando": x["protocolo"] or local(x["atualizada_em"])[:10],
                "justificativa": _trecho(c.get("justificativa")),
            }
        )
    itens.sort(key=lambda x: x["quando"], reverse=True)
    return {"itens": itens[:CUMPRIDOS], "mais": max(0, len(itens) - CUMPRIDOS)}


def _ultimas_noticias(
    con: sqlite3.Connection, ator: Ator, cliente_id: str, caso_id: str
) -> list[dict[str, Any]]:
    """O que o cliente já soube deste caso, e se o recado saiu. Rascunho vem à parte."""
    achadas = _notas(
        con,
        ator,
        "n.tipo = 'noticia' AND json_extract(n.campos_json, '$.cliente') = :c "
        "AND (n.caso_id IS NULL OR n.caso_id = :caso) "
        "AND json_extract(n.campos_json, '$.situacao') = 'aprovada'",
        {"c": cliente_id, "caso": caso_id},
        "json_extract(n.campos_json, '$.aprovada_em') DESC, n.rowid DESC",
    )
    return [
        {
            "id": x["id"],
            **_so(x, "aprovada_em", "enviada_em"),
            "texto": _trecho(x["campos"]["texto"]),
        }
        for x in achadas[:NOTICIAS]
    ]


def _caso(con: sqlite3.Connection, ator: Ator, caso_id: str, para: str) -> dict[str, Any]:
    caso = nota_visivel(con, ator, caso_id)
    campos = json.loads(caso["campos_json"])
    quem = pessoas.nomes(con)
    dia = hoje().isoformat()
    do_caso = {"caso": caso_id}

    cliente = None
    if campos.get("cliente"):
        achado = _notas(con, ator, "n.id = :c", {"c": campos["cliente"]}, "n.id")
        cliente = achado[0] if achado else None

    processos = _notas(con, ator, "n.caso_id = :caso AND n.tipo = 'processo'", do_caso, "n.id")
    prazos = _notas(
        con,
        ator,
        "n.caso_id = :caso AND n.tipo = 'prazo' AND json_extract(n.campos_json, '$.situacao') "
        f"NOT IN {ENCERRADOS_PRAZO}",
        do_caso,
        "json_extract(n.campos_json, '$.data_fatal')",
    )
    compromissos = _notas(
        con,
        ator,
        "n.caso_id = :caso AND n.tipo = 'compromisso' "
        "AND substr(json_extract(n.campos_json, '$.quando'), 1, 10) >= :dia",
        {**do_caso, "dia": dia},
        "json_extract(n.campos_json, '$.quando')",
    )
    publicacoes = _notas(
        con,
        ator,
        "n.caso_id = :caso AND n.tipo = 'publicacao'",
        do_caso,
        "json_extract(n.campos_json, '$.data') DESC",
    )
    resultado: dict[str, Any] = {
        "caso": {
            "id": caso_id,
            "titulo": caso["titulo"],
            "area": campos.get("area"),
            "situacao": campos.get("situacao"),
            "sigiloso": bool(caso["sigiloso"]),
            "responsavel": quem.get(campos.get("responsavel"), campos.get("responsavel")),
            "controlador": quem.get(campos.get("controlador"), campos.get("controlador")),
            "resumo": caso["corpo_md"],
        },
        "cliente": cliente and {"id": cliente["id"], "nome": cliente["titulo"]},
        "processos": [
            {
                "id": p["id"],
                "numero": p["campos"].get("numero"),
                "orgao": p["campos"].get("orgao"),
                "classe": p["campos"].get("classe"),
                "valor_da_causa": p["campos"].get("valor_da_causa"),
                "desdobramento_de": p["campos"].get("processo_pai"),
                "tipo_desdobramento": p["campos"].get("tipo_desdobramento"),
                "com_quem": p["campos"].get("com_quem"),
                "proxima_revisao": p["campos"].get("proxima_revisao"),
                "situacao": p["campos"].get("situacao"),
            }
            for p in processos
        ],
        "proximos_compromissos": _corte(
            [
                {
                    "id": c["id"],
                    "o_que": c["campos"].get("o_que"),
                    "quando": c["campos"].get("quando"),
                    "tipo": c["campos"].get("tipo"),
                    "local": c["campos"].get("local"),
                    "dono": quem.get(c["campos"].get("dono"), ""),
                }
                for c in compromissos
            ]
        ),
        "no_tribunal": _corte(_andamentos(con, [p["id"] for p in processos])),
        "movimentacoes": _corte(
            [
                {
                    "id": p["id"],
                    "data": p["campos"].get("data"),
                    "teor": (p["campos"].get("teor") or "")[:400],
                }
                for p in publicacoes
            ]
        ),
    }
    if para == "cliente":
        # R-97: o texto do caso é interno; da agenda, só o que envolve o cliente
        resultado["caso"]["resumo"] = ""
        resultado["no_tribunal"] = _corte([])  # ninguém leu ainda (R-335)
        resultado["caso"].pop("controlador", None)
        for p in resultado["processos"]:
            p.pop("proxima_revisao", None)  # data de controle do escritório
        externos = [
            x for x in resultado["proximos_compromissos"]["itens"] if x["tipo"] in TIPOS_COM_CLIENTE
        ]
        resultado["proximos_compromissos"] = _corte(externos)
        resultado["proximos_prazos"] = _corte(
            [
                {
                    "o_que": p["campos"].get("descricao"),
                    # data que ninguém conferiu não vai ao cliente (R-378)
                    "data": p["campos"].get("data_fatal") if conferida else None,
                    "conferida": conferida,
                }
                for p in prazos
                for conferida in [p["campos"].get("situacao") != "cadastrado"]
            ]
        )
        for m in resultado["movimentacoes"]["itens"]:
            m.pop("teor")  # texto de fora, em juridiquês: a IA lê, e conta com as palavras dela
        do_caso_faltam = cobrancas.pedidos_a_ele(con, ator, do_caso)
        resultado["documentos_que_faltam"] = [x["arquivo"] for x in do_caso_faltam]
        return resultado

    tarefas = _notas(
        con,
        ator,
        "n.caso_id = :caso AND n.tipo = 'tarefa' "
        "AND json_extract(n.campos_json, '$.situacao') != 'feito'",
        do_caso,
        "coalesce(json_extract(n.campos_json, '$.ate_quando'), '9999')",
    )
    pedidos = _notas(
        con,
        ator,
        "n.caso_id = :caso AND n.tipo = 'pedido' "
        "AND json_extract(n.campos_json, '$.situacao') IN ('aberto', 'aceito')",
        do_caso,
        "coalesce(json_extract(n.campos_json, '$.ate_quando'), '9999')",
    )
    notas = _notas(
        con,
        ator,
        "n.caso_id = :caso AND n.tipo IN ('nota', 'comentario')",
        do_caso,
        "n.atualizada_em DESC",
    )
    arquivos = _notas(
        con,
        ator,
        "n.caso_id = :caso AND n.tipo = 'documento' "
        "AND json_extract(n.campos_json, '$.situacao') NOT IN ('falta', 'dispensado')",
        do_caso,
        "n.rowid DESC",
    )
    passagens = _notas(
        con,
        ator,
        "n.tipo = 'passagem' AND json_extract(n.campos_json, '$.item') = :caso "
        "AND json_extract(n.campos_json, '$.situacao') = 'confirmada'",
        do_caso,
        "n.atualizada_em DESC LIMIT 1",
    )
    if passagens:
        x = passagens[0]
        resultado["passagem"] = {
            **x["campos"],
            "de": quem.get(x["campos"]["de"]),
            "para": quem.get(x["campos"]["para"]),
            "quando": local(x["atualizada_em"])[:10],
        }
    dele = campos.get("responsavel")
    ultima = _eventos(con, ator, caso_id, limite=1, pessoa=dele) if dele else []
    resultado["ultima_acao"] = ultima[0] if ultima else None
    resultado["caso"]["polo"] = campos.get("polo")
    resultado["travados"] = _travados(prazos, tarefas, quem)
    resultado["prazos_encerrados"] = _encerrados(con, ator, caso_id)
    resultado["documentos_pendentes"] = _corte(cobrancas.do_lugar(con, ator, do_caso))
    if cliente:
        resultado["ultimas_noticias"] = _ultimas_noticias(con, ator, cliente["id"], caso_id)
        resultado["contratos"] = _contratos(con, ator, cliente["id"], caso_id)
    contrato = next((x["situacao"] for x in resultado.get("contratos", {}).get("itens", [])), None)
    resultado["antes_de_propor"] = propositura.antes_de_propor(con, ator, caso_id, contrato)
    resultado["codigo"] = codigos.de(con, caso_id)
    do_cliente = cliente["campos"].get("lead_origem") if cliente else None
    resultado["veio_de"] = _veio_de(con, ator, campos.get("lead_origem") or do_cliente)
    resultado["pasta"] = campos.get("pasta") or (cliente and cliente["campos"].get("pasta"))
    clausula, p = clausula_visivel(ator)
    conhecimento = con.execute(
        f"SELECT DISTINCT n.id, n.titulo, json_extract(n.campos_json, '$.categoria') AS cat "
        f"FROM vinculo v JOIN nota n ON n.id IN (v.origem_id, v.destino_id) "
        f"WHERE (v.origem_id = :caso OR v.destino_id = :caso) AND n.tipo = 'conhecimento' "
        f"AND {clausula}",
        {**p, **do_caso},
    ).fetchall()
    a_conferir = {
        x["campos"]["trabalho"]: {
            "id": x["id"],
            "titulo": x["titulo"],
            "de": quem.get(x["dono_id"], ""),
            "com": quem.get(x["campos"].get("revisor"), ""),
        }
        for x in arquivos
        if x["campos"].get("trabalho")
        and x["campos"].get("situacao") == "recebido"
        and x["campos"].get("revisor")
    }
    resultado.update(
        {
            "prazos_abertos": _corte(
                [
                    {
                        "id": x["id"],
                        "o_que": x["campos"].get("descricao"),
                        "data_fatal": x["campos"].get("data_fatal"),
                        "data_interna": x["campos"].get("data_interna"),
                        "situacao": x["campos"].get("situacao"),
                        "responsavel": quem.get(x["campos"].get("responsavel"), ""),
                        "minuta": x["campos"].get("minuta"),
                        "escolher": bool(x["campos"].get("opcoes")),
                        "entregue": a_conferir.get(x["id"]),
                    }
                    for x in prazos
                ]
            ),
            "tarefas_abertas": _corte(
                [
                    {
                        "id": x["id"],
                        "o_que": x["campos"].get("o_que"),
                        "quem": quem.get(x["campos"].get("quem"), ""),
                        "ate_quando": x["campos"].get("ate_quando"),
                        "situacao": x["campos"].get("situacao"),
                        "entregue": a_conferir.get(x["id"]),
                        "minuta": x["campos"].get("minuta"),
                    }
                    for x in tarefas
                ]
            ),
            "pedidos_abertos": _corte(
                [
                    {
                        "id": x["id"],
                        "o_que": x["campos"].get("o_que"),
                        "para": quem.get(x["campos"].get("para"), ""),
                        "ate_quando": x["campos"].get("ate_quando"),
                        "minuta": x["campos"].get("entrega"),
                    }
                    for x in pedidos
                ]
            ),
            "valores": [
                {
                    "id": x["id"],
                    "descricao": x["descricao"],
                    "como_esta": dinheiro.dizer(x["campos"]),
                }
                for x in dinheiro.do_caso(con, ator, caso_id)
            ],
            "riscos": [
                {**{k: x[k] for k in ("id", "numero", "situacao", "por_que")}}
                | {"avaliacao": provisao.dizer(x), "confirmado_em": x.get("confirmado_em")}
                for x in provisao.do_caso(con, ator, caso_id)
            ],
            "notas_recentes": _corte(
                [
                    {
                        "id": x["id"],
                        "tipo": x["tipo"],
                        "titulo": x["titulo"],
                        "quem": quem.get(x["dono_id"], ""),
                        "quando": local(x["criada_em"])[:10],
                        "texto": _trecho(x["corpo_md"]),
                    }
                    for x in notas
                ]
            ),
            "arquivos": _corte(
                [
                    {
                        "id": x["id"],
                        "titulo": x["titulo"],
                        "papel": x["campos"].get("papel"),
                        "situacao": x["campos"].get("situacao"),
                        "link": x["campos"].get("link"),
                    }
                    for x in arquivos
                ]
            ),
            "conhecimento": [
                {"id": x["id"], "titulo": x["titulo"], "categoria": x["cat"]} for x in conhecimento
            ],
            "a_decidir": [x for x in pendencias.abertas(con, ator) if x["caso_id"] == caso_id],
            "linha_do_tempo": _eventos(con, ator, caso_id, limite=10),
        }
    )
    return resultado


def _contratos(
    con: sqlite3.Connection, ator: Ator, cliente_id: str, caso_id: str | None = None
) -> dict[str, Any]:
    """Contratos de honorários em vigor: os do cliente ou só os que cobrem o caso (R-176)."""
    dele = (
        "n.tipo = 'contrato' AND json_extract(n.campos_json, '$.cliente') = :c "
        "AND json_extract(n.campos_json, '$.situacao') != 'encerrado'"
    )
    return _corte(
        [
            {"id": x["id"], **_so(x, "o_que", "abrange", "situacao", "honorarios", "link")}
            for x in _notas(con, ator, dele, {"c": cliente_id}, "n.rowid DESC")
            if caso_id is None or contratos.cobre(x["campos"], caso_id)
        ]
    )


def _sem_caso(con: sqlite3.Connection, ator: Ator, cliente: sqlite3.Row) -> dict[str, Any]:
    """O que é do cliente e não de um caso: pasta, contratos, pareceres, consultas."""
    quem = pessoas.nomes(con)
    dele = "n.caso_id IS NULL AND json_extract(n.campos_json, '$.cliente') = :c AND n.tipo = "
    p = {"c": cliente["id"]}
    lista = "AND json_extract(n.campos_json, '$.situacao') NOT IN ('falta', 'dispensado')"
    arquivos = _notas(con, ator, f"{dele}'documento' {lista}", p, "n.rowid DESC")
    faltam = cobrancas.do_lugar(con, ator, {"cliente": cliente["id"]})
    abertas = "AND json_extract(n.campos_json, '$.situacao') != 'feito'"
    tarefas = _notas(con, ator, f"{dele}'tarefa' {abertas}", p, "n.rowid DESC")
    return {
        "pasta": json.loads(cliente["campos_json"]).get("pasta"),
        "veio_de": _veio_de(con, ator, json.loads(cliente["campos_json"]).get("lead_origem")),
        "contratos": _contratos(con, ator, cliente["id"]),
        "documentos_pendentes": _corte([x for x in faltam if not x["caso_id"]]),
        "arquivos": _corte(
            [
                {"id": x["id"], "titulo": x["titulo"], **_so(x, "papel", "situacao", "link")}
                for x in arquivos
            ]
        ),
        "tarefas": _corte(
            [
                {
                    "id": x["id"],
                    **_so(x, "o_que", "ate_quando", "minuta"),
                    "quem": quem.get(x["campos"].get("quem"), ""),
                }
                for x in tarefas
            ]
        ),
    }


def _veio_de(con: sqlite3.Connection, ator: Ator, lead_id: str | None) -> dict[str, Any] | None:
    """De onde veio este cliente, para quem pode ver a conversa que o trouxe (R-213)."""
    x = leads.origem(con, ator, lead_id)
    return x and {c: x.get(c) for c in ("id", "titulo", "canal", "interesse")}


def _so(nota: dict[str, Any], *campos: str) -> dict[str, Any]:
    return {c: nota["campos"].get(c) for c in campos}


def _andamentos(con: sqlite3.Connection, processos: list[str]) -> list[dict[str, Any]]:
    """O que o tribunal registrou, trazido de fora (R-335). A lista já é do que a pessoa vê."""
    marcas = ", ".join("?" * len(processos))
    return [
        dict(x)
        for x in con.execute(
            "SELECT processo_id AS processo, data, texto, fonte FROM andamento "
            f"WHERE processo_id IN ({marcas}) ORDER BY data DESC, id DESC LIMIT 200",
            processos,
        )
    ]


def contexto(banco: Path, ator: Ator, nota_id: str, para: str = "equipe") -> dict[str, Any]:
    """Dossiê de um caso, de um cliente (todos os casos) ou do caso de qualquer nota."""
    if para not in ("equipe", "cliente"):
        raise Invalido("`para` deve ser 'equipe' ou 'cliente'.")
    with db.leitura(banco) as con:
        alvo = achar(con, ator, nota_id, ("caso", "cliente", "processo"), parecido=True)
        nota_id = alvo["id"]
        if alvo["tipo"] == "cliente":
            casos = _notas(
                con,
                ator,
                "n.tipo = 'caso' AND json_extract(n.campos_json, '$.cliente') = :c",
                {"c": nota_id},
                "n.atualizada_em DESC",
            )
            return {
                "para": para,
                "cliente": {"id": nota_id, "nome": alvo["titulo"]},
                "casos": [_caso(con, ator, c["id"], para) for c in casos],
                **_noticias(con, ator, nota_id, para),
                **(_sem_caso(con, ator, alvo) if para == "equipe" else {}),
            }
        if not alvo["caso_id"]:
            raise Invalido(
                f"{alvo['titulo']} não pertence a um caso.",
                "Peça o contexto de um caso, de um cliente ou de algo ligado a um caso.",
            )
        caso = _caso(con, ator, alvo["caso_id"], para)
        do_cliente = (caso["cliente"] or {}).get("id")
        return {"para": para, **caso, **_noticias(con, ator, do_cliente, para, alvo["caso_id"])}


def _noticias(
    con: sqlite3.Connection, ator: Ator, cliente_id: str | None, para: str, caso: str | None = None
) -> dict[str, Any]:
    """A notícia em rascunho e o que o cliente já leu: a próxima conta o que mudou desde então."""
    if not cliente_id:
        return {}
    r = {"rascunhos": noticias.em_rascunho(con, ator, cliente_id, caso)}
    return {**r, "noticias": noticias.anteriores(con, ator, cliente_id)} if para == "cliente" else r


def _eventos(
    con: sqlite3.Connection,
    ator: Ator,
    nota_id: str | None,
    limite: int = 30,
    desde: str | None = None,
    pessoa: str | None = None,
) -> list[dict[str, Any]]:
    clausula, p = clausula_visivel(ator)
    alvo = con.execute("SELECT tipo FROM nota WHERE id = ?", (nota_id,)).fetchone()
    so_da_nota = nota_id is not None and not (alvo and alvo["tipo"] == "caso")
    if nota_id is None:
        filtro = "1"
    elif alvo and alvo["tipo"] == "caso":
        filtro = "(n.caso_id = :alvo OR n.id = :alvo)"
    else:
        filtro = "n.id = :alvo"
    desde_sql = "AND e.quando >= :desde" if desde else ""
    if not so_da_nota:  # quem abriu cada arquivo aparece no histórico do próprio arquivo
        filtro += " AND e.acao NOT IN ('leu_arquivo', 'baixou')"
    if pessoa:
        filtro += " AND e.pessoa_id = :pessoa"
    linhas = con.execute(
        f"SELECT e.quando, e.pessoa_id, e.via, e.agente, e.acao, e.antes_json, e.depois_json, "
        f"n.id, n.tipo, n.titulo FROM evento e JOIN nota n ON n.id = e.nota_id "
        f"WHERE {filtro} AND {clausula} {desde_sql} ORDER BY e.id DESC LIMIT :limite",
        {**p, "alvo": nota_id, "desde": desde, "limite": limite, "pessoa": pessoa},
    ).fetchall()
    quem = pessoas.nomes(con)
    itens = []
    for x in linhas:
        depois = json.loads(x["depois_json"]) if x["depois_json"] else {}
        o_que = sorted(depois) if x["acao"] not in ("registrou", "vinculou") else []
        itens.append(
            {
                "quando": local(x["quando"]),
                "quem": quem.get(x["pessoa_id"], x["pessoa_id"] or "sistema"),
                "via": x["via"],
                "agente": x["agente"],
                "acao": x["acao"],
                "o_que": o_que,
                **(_de_para(quem, x) if so_da_nota else {}),
                "id": x["id"],
                "tipo": x["tipo"],
                "titulo": x["titulo"],
            }
        )
    return itens


MOSTRAM = ("data_fatal", "data_interna", "situacao", "responsavel", "quem", "dono", "quando")


def _de_para(quem: dict[str, str], x: sqlite3.Row) -> dict[str, Any]:
    """O que decide uma dúvida sobre quem fez: de que valor para que valor, o motivo, e o que o
    Prumo avisou na hora (R-393)."""
    antes, depois = (json.loads(x[k] or "{}") for k in ("antes_json", "depois_json"))
    if x["acao"] == "registrou":
        antes, depois = {"_avisou": antes.get("_avisou")}, {}

    def dizer(campo: str, d: dict[str, Any]) -> str:
        v = str(d.get(campo) or "vazio")
        return quem.get(v) or (f"{v[8:10]}/{v[5:7]}/{v[:4]}{v[10:16]}" if v[4:5] == "-" else v)

    return {
        "de_para": [
            f"{c.replace('_', ' ')} de {dizer(c, antes)} para {dizer(c, depois)}"
            for c in MOSTRAM
            if c in depois
        ],
        "porque": depois.get("justificativa") or depois.get("motivo_da_data") or "",
        "avisou": antes.get("_avisou") or [],
    }


def _avisados(con: sqlite3.Connection, nota_id: str) -> list[dict[str, Any]]:
    """Quem o Prumo avisou, e se a pessoa viu: ninguém leva a culpa pelo que não soube (R-393)."""
    quem = pessoas.nomes(con)
    return [
        {
            "quando": local(x["quando"]),
            "a": quem.get(x["pessoa_id"], ""),
            "frase": avisos.FRASES[x["motivo"]].format(quem=quem.get(x["por"], "Alguém")),
            "email_em": local(x["email_em"]) if x["email_em"] else "",
            "visto_em": local(x["visto_em"]) if x["visto_em"] else "",
        }
        for x in con.execute(
            "SELECT a.*, (SELECT e.enviado_em FROM aviso_enviado e WHERE e.pessoa_id = a.pessoa_id "
            "AND e.chave = 'aviso:' || a.id || ':' || a.quando) AS email_em "
            "FROM aviso a WHERE a.nota_id = ? ORDER BY a.quando DESC, a.id DESC LIMIT 30",
            (nota_id,),
        )
    ]


def historico(banco: Path, ator: Ator, pedido: dict[str, Any]) -> dict[str, Any]:
    """Quem fez o quê, num caso, numa nota ou no escritório todo."""
    p = {k: v for k, v in pedido.items() if v not in (None, "") and k != "tipo"}
    if outros := p.keys() - {"caso", "id", "quem", "de", "limite"}:
        raise Invalido(
            f"O histórico não tem {', '.join(sorted(outros))}.",
            'Campos: caso (ou `id` de uma nota), quem, de, limite. Ex.: {"tipo": "historico", '
            '"caso": "obra do Mar Azul", "de": "2026-11-01"}.',
        )
    onde, limite = p.get("caso") or p.get("id"), str(p.get("limite") or 30)
    if not limite.isdigit():
        raise Invalido("`limite` é um número.")
    return linha_do_tempo(banco, ator, onde, p.get("de"), int(limite), p.get("quem"))


def linha_do_tempo(
    banco: Path,
    ator: Ator,
    nota_id: str | None = None,
    desde: str | None = None,
    limite: int = 30,
    pessoa: str | None = None,
) -> dict[str, Any]:
    """O que aconteceu numa nota, num caso ou (sem id) no escritório, mais recente primeiro."""
    limite = max(1, min(limite, 200))
    with db.leitura(banco) as con:
        titulo, avisados = "o escritório", []
        if nota_id:
            alvo = achar(con, ator, nota_id, ("caso", "cliente", "processo"), parecido=True)
            nota_id, titulo = alvo["id"], alvo["titulo"]
            avisados = _avisados(con, nota_id) if alvo["tipo"] != "caso" else []
        quem = pessoas.resolver(con, pessoa, ator.pessoa_id) if pessoa else None
        itens = _eventos(con, ator, nota_id, limite + 1, desde, quem)
    return {
        "id": nota_id,
        "titulo": titulo,
        "eventos": itens[:limite],
        "avisados": avisados,
        "tem_mais": len(itens) > limite,
    }
