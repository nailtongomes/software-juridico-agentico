"""O trabalho em si: pegar, ler o material, entregar, conferir e encerrar.

Trabalho é um `prazo` ou uma `tarefa`. O que se produz é um `documento` ligado a ele, como
"entrega" (minuta, petição, análise) ou "comprovante": o link do arquivo, ou o texto da minuta de
quem não usa Drive (R-198). Cada nova versão é outro documento: nada se sobrescreve, e do
comprovante se chega ao trabalho e ao caso.

- A data do prazo é conferida por outra pessoa (R-03); a entrega, por quem não a fez (R-04).
- Prazo só se cumpre com comprovante (R-05).
- Uma IA autônoma entrega, mas não confere, não protocola e não encerra (R-106).
"""

import hashlib
import io
import json
import re
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any, NamedTuple

from prumo import (
    avisos,
    caderno,
    chaves,
    cobrancas,
    contagem,
    contexto,
    cuidados,
    db,
    espera,
    esteira,
    etiquetas,
    fio,
    fluxos,
    ias,
    limites,
    medidas,
    minuta,
    noticias,
    organizacao,
    pedidos,
    pessoas,
    progresso,
    propositura,
    protocolos,
    provisao,
    textos,
    views,
)
from prumo.acesso import Ator, clausula_visivel, confirmou, exigir_decisao, exigir_escrita
from prumo.caderno import nota_visivel
from prumo.erros import Conflito, ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.relogio import dizer_dia, hoje, local

EXECUTOR = {"prazo": "responsavel", "tarefa": "quem"}
ENCERRADO = {"prazo": ("cumprido", "dispensado", "perdido"), "tarefa": ("feito",)}
VALIDADE_ARQUIVO_HORAS = 1
MAX_TEXTO = 400_000
DIAS_FORA = 7  # quanto vale o endereço de quem faz fora (R-423)
COMUNS_DEMAIS = {"para", "sobre", "com", "fazer", "caso", "cliente", "contra", "modelo", "pasta"}


# ---------------------------------------------------------------- consultas


def abrir_trabalho(con: sqlite3.Connection, ator: Ator, nota_id: str) -> tuple[sqlite3.Row, dict]:
    linha = nota_visivel(con, ator, nota_id)
    if linha["tipo"] not in EXECUTOR:
        raise Invalido(
            f"{linha['titulo']} é {linha['tipo']}, não um trabalho.",
            "Use o id de um prazo ou pedido (veja `onde_estamos`).",
        )
    return linha, json.loads(linha["campos_json"])


def _origem(con: sqlite3.Connection, ator: Ator, nota_id: str) -> dict[str, str] | None:
    """O que chegou e gerou este trabalho, se a pessoa pode ver."""
    comeco = fio.raiz(con, ator, nota_id)
    if not comeco or comeco["tipo"] not in ("publicacao", "chegada"):
        return None
    c = textos.inteiro(con, comeco["id"], comeco["campos"])
    return {
        "id": comeco["id"],
        "frase": fio.frase(comeco, pessoas.nomes(con)),
        "texto": c.get("teor") or c.get("resumo"),
    }


def ate(campos: dict[str, Any]) -> str | None:
    """A data que a pessoa escolheu para trabalhar no prazo, ou a da tarefa."""
    if campos.get("data_fatal"):
        return contagem.data_de_trabalho(campos)
    return campos.get("ate_quando")


def sem_prefixo(linha: sqlite3.Row) -> str:
    return re.sub(r"^Prazo: ", "", linha["titulo"])


def exigir_aberto(linha: sqlite3.Row, campos: dict) -> None:
    if campos["situacao"] in ENCERRADO[linha["tipo"]]:
        raise Conflito(
            f"{linha['titulo']} já está encerrado ({campos['situacao']}).",
            "Se foi engano, devolva o comprovante com `conferir` ou reabra com `encerrar`.",
        )


def campos_do_caso(con: sqlite3.Connection, linha: sqlite3.Row) -> dict[str, Any]:
    if not linha["caso_id"]:
        return {}
    c = con.execute("SELECT campos_json FROM nota WHERE id = ?", (linha["caso_id"],)).fetchone()
    return json.loads(c["campos_json"])


def _cliente_de(con: sqlite3.Connection, linha: sqlite3.Row, campos: dict) -> str:
    return campos_do_caso(con, linha).get("cliente") or campos.get("cliente") or ""


def _responde(con: sqlite3.Connection, linha: sqlite3.Row, campos: dict) -> str | None:
    """Responsável pelo caso ou, no trabalho sem caso (parecer, contrato), pelo cliente."""
    if linha["caso_id"] or not campos.get("cliente"):
        return campos_do_caso(con, linha).get("responsavel")
    c = con.execute(
        "SELECT json_extract(campos_json, '$.responsavel') AS r FROM nota WHERE id = ?",
        (campos["cliente"],),
    ).fetchone()
    return c["r"] if c else None


def abertos_de(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Os prazos e tarefas que a pessoa pode começar já, do mais urgente ao mais distante."""
    clausula, p = clausula_visivel(ator)
    fechados = ", ".join(f"'{x}'" for x in (*ENCERRADO["prazo"], *ENCERRADO["tarefa"]))
    campo = "json_extract(n.campos_json, '$.{}')".format
    return [
        x["id"]
        for x in con.execute(
            "SELECT n.id FROM nota n WHERE n.tipo IN ('prazo', 'tarefa') "
            f"AND {campo('situacao')} NOT IN ({fechados}) AND NOT {ias.ESPERA_OUTRA} "
            f"AND coalesce({campo('responsavel')}, {campo('quem')}) = :eu AND {clausula} "
            f"ORDER BY coalesce({campo('data_interna')}, {campo('data_fatal')}, "
            f"{campo('ate_quando')}, '9999'), n.criada_em",
            p,
        )
    ]


def pasta_de(
    con: sqlite3.Connection, ator: Ator, caso_id: str | None, cliente_id: str | None
) -> str | None:
    """A pasta do caso no Drive do escritório; sem ela, a do cliente. Só do que a pessoa vê."""
    for nota_id in (caso_id, cliente_id):
        if nota_id and avisos.enxerga(con, ator.pessoa_id, nota_id):
            x = con.execute(
                "SELECT json_extract(campos_json, '$.pasta') AS p FROM nota WHERE id = ?",
                (nota_id,),
            ).fetchone()
            if x and x["p"]:
                return x["p"]
    return None


def modelos_para(
    con: sqlite3.Connection,
    ator: Ator,
    *textos: str | None,
    categorias: tuple[str, ...] = ("modelo", "pasta"),
) -> list[dict[str, Any]]:
    """Modelos e pastas da casa que combinam com o trabalho: a IA não precisa procurar."""
    palavras = {
        p
        for t in textos
        for p in re.findall(r"\w+", pessoas.normalizar(t or ""))
        if len(p) > 3 and p not in COMUNS_DEMAIS
    }
    clausula, p = clausula_visivel(ator)
    achados = []
    for x in con.execute(
        f"SELECT n.id, n.titulo, n.campos_json FROM nota n WHERE n.tipo = 'conhecimento' "
        f"AND n.arquivada = 0 AND json_extract(n.campos_json, '$.categoria') IN "
        f"(SELECT value FROM json_each(:categorias)) AND {clausula}",
        {**p, "categorias": json.dumps(categorias)},
    ):
        c = json.loads(x["campos_json"])
        dele = set(re.findall(r"\w+", pessoas.normalizar(f"{x['titulo']} {c.get('area') or ''}")))
        pontos = len(palavras & dele)
        if pontos or (c["categoria"] == "pasta" and "modelos" in dele):
            achados.append((pontos, {"id": x["id"], "titulo": x["titulo"], "link": c.get("link")}))
    achados.sort(key=lambda a: -a[0])
    return [a for _, a in achados[:4]]


MAX_ANTERIORES = 5
OLHAR = 400  # peças de outros casos, das mais novas: as antigas dizem menos do jeito de hoje


def _raizes(*textos: str | None) -> set[str]:
    """ "Contestação" e "contestar" são o mesmo assunto."""
    ditas = (p for t in textos for p in re.findall(r"[a-z]+", pessoas.normalizar(t or "")))
    return {p[:6] for p in ditas if len(p) > 3 and p not in COMUNS_DEMAIS and p != "prazo"}


def pecas_anteriores(con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row) -> list[dict]:
    """O que o escritório já escreveu e ajuda agora (R-383): as versões deste trabalho, as peças do
    mesmo caso e, de outros casos que a pessoa vê, as do mesmo assunto. Só a referência."""
    clausula, p = clausula_visivel(ator)
    base = (
        "SELECT n.id, n.titulo, n.caso_id, n.campos_json, n.criada_em, "
        "t.titulo AS trabalho, json_extract(c.campos_json, '$.area') AS area "
        "FROM nota n JOIN nota t ON t.id = json_extract(n.campos_json, '$.trabalho') "
        "LEFT JOIN nota c ON c.id = n.caso_id WHERE n.tipo = 'documento' "
        "AND json_extract(n.campos_json, '$.papel') = 'entrega' "
        f"AND {clausula} AND "
    )
    r: list[dict[str, Any]] = []

    def junta(x: sqlite3.Row, de_onde: str) -> None:
        c = json.loads(x["campos_json"])
        r.append(
            {
                "id": x["id"],
                "titulo": x["titulo"],
                "trabalho": re.sub(r"^Prazo: ", "", x["trabalho"]),
                "de_onde": de_onde,
                "quando": local(x["criada_em"])[:10],
                "situacao": c["situacao"],
                "motivo": c.get("motivo") if de_onde == "deste" else None,
                "link": c.get("link"),
            }
        )

    # `ultima`: de cada trabalho, só a versão mais nova que valeu
    valeu = "coalesce(json_extract(n.campos_json, '$.situacao'), '') != 'recusado' "
    dele = {**p, "t": linha["id"], "c": linha["caso_id"]}
    for x in con.execute(
        base + "json_extract(n.campos_json, '$.trabalho') = :t ORDER BY n.rowid DESC LIMIT 2", dele
    ):
        junta(x, "deste")
    vistos = {linha["id"]}
    outros = (
        (base + "n.caso_id = :c AND " + valeu + "ORDER BY n.rowid DESC LIMIT 20", "do_caso"),
        (
            base + "n.caso_id IS NOT :c AND coalesce(c.sigiloso, 0) = 0 "
            f"AND n.visibilidade = 'escritorio' AND {valeu}ORDER BY n.rowid DESC LIMIT {OLHAR}",
            "de_outro",
        ),
    )
    meu = _raizes(linha["titulo"])
    area = campos_do_caso(con, linha).get("area")
    for consulta, de_onde in outros:
        if de_onde == "do_caso" and not linha["caso_id"]:
            continue
        if de_onde == "de_outro" and ator.papel == "agente":
            continue  # o que é de outro cliente uma IA autônoma não recebe (R-106)
        achadas = []
        for n, x in enumerate(con.execute(consulta, dele)):
            c = json.loads(x["campos_json"])
            iguais = len(meu & _raizes(x["trabalho"], x["titulo"]))
            if c["trabalho"] in vistos or (de_onde == "de_outro" and not iguais):
                continue
            vistos.add(c["trabalho"])
            conferida = c["situacao"] == "conferido"
            achadas.append((-iguais, not (area and x["area"] == area), not conferida, n, x))
        for *_, x in sorted(achadas, key=lambda a: a[:-1])[: MAX_ANTERIORES - len(r)]:
            junta(x, de_onde)
    return r


def entregas_de(
    con: sqlite3.Connection, ator: Ator, trabalho_id: str, papel: str | None = None
) -> list[dict[str, Any]]:
    """Do mais recente para o mais antigo."""
    clausula, p = clausula_visivel(ator)
    linhas = con.execute(
        f"SELECT n.id, n.titulo, n.dono_id, n.campos_json, n.criada_em, "
        f"n.corpo_md != '' AS escrito FROM nota n "
        f"WHERE n.tipo = 'documento' AND json_extract(n.campos_json, '$.trabalho') = :t "
        f"AND {clausula} ORDER BY n.rowid DESC",
        {**p, "t": trabalho_id},
    ).fetchall()
    itens = [{**dict(x), "campos": json.loads(x["campos_json"])} for x in linhas]
    return [x for x in itens if papel is None or x["campos"].get("papel") == papel]


def quem_pos_a_data(con: sqlite3.Connection, prazo_id: str) -> str | None:
    """Quem gravou a data fatal atual: não pode ser quem a confere (R-03)."""
    linha = con.execute(
        "SELECT pessoa_id FROM evento WHERE nota_id = ? AND (json_extract(depois_json, "
        "'$.campos.data_fatal') IS NOT NULL OR json_extract(depois_json, '$.data_fatal') "
        "IS NOT NULL) ORDER BY id DESC LIMIT 1",
        (prazo_id,),
    ).fetchone()
    return linha["pessoa_id"] if linha else None


def agrupar_ias(con: sqlite3.Connection, ator: Ator, itens: list[dict[str, Any]]) -> None:
    """Agrupa tarefas visíveis por prazo da lista e por executor, sem transferir o prazo."""
    prazos = {x["id"]: x for x in itens if x["tipo"] == "prazo"}
    if not prazos or ator.papel == "agente":
        return
    visivel, params = clausula_visivel(ator)
    dia = hoje().isoformat()
    grupos: dict[str, dict[str, Any]] = {}
    for n in con.execute(
        f"""SELECT n.id, n.titulo, n.campos_json, p.nome, p.id AS agente,
        ({ias.NA_FILA}) AS pendente
        FROM nota n JOIN pessoa p ON p.id = json_extract(n.campos_json, '$.quem')
        WHERE n.tipo = 'tarefa' AND p.papel = 'agente'
        AND json_extract(n.campos_json, '$.origem') IN (SELECT value FROM json_each(:prazos))
        AND {visivel} ORDER BY p.nome, n.rowid""",
        {**params, "prazos": json.dumps(list(prazos))},
    ):
        c = json.loads(n["campos_json"])
        grupo = grupos.setdefault(c["origem"], {}).setdefault(
            n["agente"], {"id": n["agente"], "nome": n["nome"], "tarefas": []}
        )
        ate = c.get("ate_quando")
        aviso = ""
        if n["pendente"] and ate and ate <= dia:
            aviso = "Entrega interna atrasada" if ate < dia else "Entrega interna para hoje"
            prazos[c["origem"]].setdefault("avisos_ia", []).append(aviso)
        grupo["tarefas"].append(
            {
                "id": n["id"],
                "titulo": n["titulo"],
                "situacao": c["situacao"],
                "ate": ate,
                "aviso": aviso,
            }
        )
    for i, prazo in prazos.items():
        prazo["ias"] = list(grupos.get(i, {}).values())


def passo(con: sqlite3.Connection, ator: Ator, nota: dict[str, Any]) -> dict[str, Any]:
    """Em que pé está um prazo ou tarefa, numa frase. `esperando`: a vez é de outra pessoa."""
    campos, tipo = nota["campos"], nota["tipo"]
    quem = pessoas.nomes(con)
    frases = []
    if tipo == "prazo" and campos["situacao"] == "cadastrado":
        frases.append(
            f"data a confirmar: {campos['a_validar']}"
            if campos.get("a_validar")
            else "data ainda sem conferência"
        )
    acao = "começar" if campos["situacao"] in ("conferido", "a_fazer") else "retomar"
    if campos["situacao"] == "aguardando":
        acao = "acompanhar"
    ultimas = entregas_de(con, ator, nota["id"], "entrega")
    esperando = False
    if ultimas:
        c = ultimas[0]["campos"]
        revisor = quem.get(c.get("revisor"), "")
        if c["situacao"] == "recusado":
            acao = "corrigir"
            frases.append(f"devolvido para corrigir: {c.get('motivo')}")
        elif c["situacao"] == "conferido":
            acao = "acompanhar protocolo" if tipo == "prazo" else "verificar entrega"
            frases.append("aprovado, falta protocolar" if tipo == "prazo" else "aprovado")
        elif revisor:
            esperando = c["revisor"] != ator.pessoa_id
            acao = "aguardar revisão" if esperando else "revisar"
            dele = f"esperando {revisor.split()[0]} conferir"
            frases.append(dele if esperando else "falta você conferir a peça")
        elif tipo == "prazo":
            acao = "acompanhar protocolo"
            frases.append("minuta pronta, falta protocolar")
    elif campos.get("minuta"):
        frases.append("minuta sendo escrita")
    if campos.get("travou"):
        frases.append(f"travou: {campos['travou']}")
    if fora := campos.get("fora"):
        if fora.get("voltou"):
            falta = "o comprovante" if tipo == "prazo" else "você confirmar"
            frases.insert(0, f"voltou pronto de fora: “{fora['voltou']}”, falta {falta}")
        elif (hoje() - date.fromisoformat(fora["desde"])).days > DIAS_FORA:
            frases.append(f"saiu para ser feito fora em {_br(fora['desde'])} e não voltou")
        else:
            frases.append(f"está sendo feito fora do Prumo desde {_br(fora['desde'])}")
    if antes := caderno.espera_por(con, campos):
        frases.insert(0, f"depois de “{antes['titulo']}”")
    if campos.get("travou") or antes:
        acao = "resolver impedimento"
    elif fora:
        acao = "conferir retorno" if fora.get("voltou") else "acompanhar fora"
    elif tipo == "prazo" and campos["situacao"] == "cadastrado":
        acao = (
            "conferir data"
            if confere_a_data(con, ator, nota["id"], campos)
            else "pedir conferência a outra pessoa"
        )
    voltou = bool((campos.get("fora") or {}).get("voltou"))
    return {
        "acao": acao,
        "ultima_entrega": ultimas[0]["id"] if ultimas else None,
        "passo": "; ".join(frases),
        "esperando": esperando,
        "voltou": voltou,
    }


def confere_a_data(con: sqlite3.Connection, ator: Ator, prazo_id: str, c: dict[str, Any]) -> bool:
    """Se esta pessoa pode dizer que a data está certa: a mesma regra de `_conferir_data` (R-03)."""
    if c["situacao"] != "cadastrado" or ator.papel == "agente" or ator.escopo != "total":
        return False
    autor, pela_ia = quem_pos_a_data(con, prazo_id), c.get("a_validar")
    if ator.pessoa_id == autor:
        return bool(pela_ia)
    return ator.papel in ("socio", "controladoria") or ator.pessoa_id == c["responsavel"]


def minha_data(
    con: sqlite3.Connection, ator: Ator, prazo: str, campos: dict, controlador: str | None
) -> bool:
    """A mesma prioridade pessoal na mesa e na caixa de conferência."""
    if quem_pos_a_data(con, prazo) == ator.pessoa_id:
        return bool(campos.get("a_validar"))
    return ator.pessoa_id in (campos["responsavel"], controlador)


def para_conferir(
    con: sqlite3.Connection, ator: Ator, limite: int = 10, *, foco: str = ""
) -> list[dict[str, Any]]:
    """Entregas que esperam esta pessoa e datas de prazo que ela pode conferir."""
    if ator.papel == "agente":
        return []
    quem = pessoas.nomes(con)
    clausula, p = clausula_visivel(ator)
    base = (
        "SELECT n.id, n.tipo, n.titulo, n.dono_id, n.campos_json, c.titulo AS caso, "
        "max(n.sigiloso, coalesce(c.sigiloso, 0)) AS sigiloso, "
        "c.campos_json AS caso_json FROM nota n LEFT JOIN nota c ON c.id = n.caso_id "
        f"WHERE {clausula} AND "
    )
    itens = []
    for x in con.execute(
        base + "n.tipo = 'documento' AND json_extract(n.campos_json, '$.revisor') = :eu "
        "AND json_extract(n.campos_json, '$.situacao') = 'recebido' ORDER BY n.rowid",
        p,
    ).fetchall():
        c = json.loads(x["campos_json"])
        t = con.execute("SELECT titulo FROM nota WHERE id = ?", (c["trabalho"],)).fetchone()
        itens.append(
            {
                "id": x["id"],
                "tipo": "documento",
                "titulo": x["titulo"],
                "de": quem.get(x["dono_id"], ""),
                "de_ia": ias.ficha(con, x["dono_id"]) is not None,
                "de_fora": x["dono_id"] == c["revisor"],  # só assim alguém confere a si (R-442)
                "trabalho": t["titulo"],
                "trabalho_id": c["trabalho"],
                "recado": c.get("mensagem"),
                "link": c.get("link"),
                "caso": x["caso"],
                "sigiloso": bool(x["sigiloso"]),
            }
        )
    for x in con.execute(
        base + "n.tipo = 'prazo' AND json_extract(n.campos_json, '$.situacao') = 'cadastrado' "
        "ORDER BY json_extract(n.campos_json, '$.data_fatal')",
        p,
    ).fetchall():
        c = json.loads(x["campos_json"])
        do_caso = json.loads(x["caso_json"] or "{}")
        if not minha_data(con, ator, x["id"], c, do_caso.get("controlador")):
            continue
        itens.append(
            {
                "id": x["id"],
                "tipo": "prazo",
                "titulo": x["titulo"],
                "de": quem.get(x["dono_id"], ""),
                "a_validar": c.get("a_validar") or "",
                "data_fatal": c["data_fatal"],
                "quando": dizer_dia(c["data_fatal"]),
                "memoria_calculo": c.get("memoria_calculo"),
                "alem_da_conta": contagem.alem_da_conta(c),
                "teor": (_origem(con, ator, x["id"]) or {}).get("texto"),
                "caso": x["caso"],
                "sigiloso": bool(x["sigiloso"]),
            }
        )
    itens += _dispensados(con, ator, quem, base, p)
    itens += provisao.para_confirmar(con, ator)
    itens.sort(
        key=lambda x: x["tipo"] not in ("prazo", "dispensa")
    )  # data errada custa mais que peça parada
    if foco:
        itens.sort(key=lambda x: x["id"] != foco)
    for x in itens[:limite]:  # João e Maria têm caso com o mesmo nome: o cliente diz qual é
        caso = con.execute("SELECT caso_id FROM nota WHERE id = ?", (x["id"],)).fetchone()
        x["cliente"] = caderno.cliente_do_caso(con, ator, caso["caso_id"] if caso else None)
    return itens[:limite]


def _dispensados(
    con: sqlite3.Connection, ator: Ator, quem: dict[str, str], base: str, p: dict[str, Any]
) -> list[dict[str, Any]]:
    """O que outra pessoa dispensou: segue na lista de quem responde pelo prazo (R-392)."""
    itens = []
    for x in con.execute(
        base + "n.tipo = 'prazo' AND json_extract(n.campos_json, '$.dispensado_por') != :eu "
        "ORDER BY json_extract(n.campos_json, '$.data_fatal')",
        p,
    ).fetchall():
        c, do_caso = json.loads(x["campos_json"]), json.loads(x["caso_json"] or "{}")
        if ator.pessoa_id not in (c["responsavel"], do_caso.get("controlador")):
            continue
        itens.append(
            {
                "id": x["id"],
                "tipo": "dispensa",
                "titulo": x["titulo"],
                "de": quem.get(c["dispensado_por"], ""),
                "data_fatal": c["data_fatal"],
                "quando": dizer_dia(c["data_fatal"]),
                "motivo": c.get("justificativa") or "",
                "caso": x["caso"],
            }
        )
    return itens


# ---------------------------------------------------------------- pegar


def pegar(banco: Path, ator: Ator, nota_id: str, link: str = "") -> dict[str, Any]:
    """Marca que a pessoa começou e devolve o que ela precisa para fazer.

    `link`: onde a minuta está sendo escrita. O escritório inteiro passa a achá-la (R-168).
    Pedido de colega também se pega: quem pediu fica sabendo que está em andamento (R-208)."""
    with db.transacao(banco) as con:
        linha = nota_visivel(con, ator, nota_id)
        if linha["tipo"] == "pedido":
            resultado = _pegar_pedido(con, ator, linha, link.strip())
            caso_id = linha["caso_id"]
        else:
            resultado, caso_id = _pegar_trabalho(con, ator, nota_id, link)
    resultado["contexto"] = contexto.contexto(banco, ator, caso_id) if caso_id else None
    return resultado


def _pegar_pedido(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, link: str
) -> dict[str, Any]:
    campos = pedidos.pegar(con, ator, linha, link)
    area = campos_do_caso(con, linha).get("area")
    return {
        "id": linha["id"],
        "tipo": "pedido",
        "titulo": linha["titulo"],
        "detalhes": linha["corpo_md"],
        "de_fora": "(enviado por" in linha["origem"],
        "ate": campos.get("ate_quando"),
        "fatal": None,
        "passo": f"voltou para corrigir: {campos['devolvido']}" if campos.get("devolvido") else "",
        "de": pessoas.nomes(con).get(linha["dono_id"], ""),
        "avisado": campos["situacao"] == "aceito",
        "link": campos.get("link"),
        "sobre": pedidos.sobre(con, ator, campos),
        "origem": _origem(con, ator, linha["id"]),
        "arquivos": [],
        "minuta": campos.get("entrega"),
        "pasta": pasta_de(con, ator, linha["caso_id"], _cliente_de(con, linha, campos)),
        "padrao": None,
        "modelos": modelos_para(con, ator, linha["titulo"], area),
        "anteriores": pecas_anteriores(con, ator, linha),
    }


def _exigir_fila(con: sqlite3.Connection, ator: Ator, item: str) -> None:
    if ator.papel == "agente" and not ias.na_fila(con, ator.pessoa_id, item=item):
        raise NaoEncontrado("Este trabalho não está na sua fila.")


def iniciar_execucao(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, campos: dict, link: str
) -> dict[str, Any]:
    """Valida o executor e inicia sem montar o contexto completo do caso."""
    nota_id = linha["id"]
    exigir_aberto(linha, campos)
    exigir_escrita(ator, "documento")  # quem pode entregar pode pegar (estagiário inclusive)
    if ator.papel == "agente" and not ias.ficha(con, ator.pessoa_id):
        raise SemPermissao(
            "Esta IA não tem uma pessoa que responda por ela.",
            "Um sócio informa o responsável em `montar_escritorio`.",
            regra="R-134",
        )
    chave = EXECUTOR[linha["tipo"]]
    dono = campos.get(chave)
    nomes = pessoas.nomes(con)
    if dono and dono != ator.pessoa_id:
        raise SemPermissao(
            f"Este trabalho é de {nomes.get(dono)}.",
            "Para só consultar, use `contexto_do_caso`. Para assumir, use `passar`.",
            regra="R-88",
        )
    mudancas: dict[str, Any] = {}
    if not dono:
        if ator.papel == "agente":
            raise SemPermissao("Uma IA só pega trabalho dado a ela.", regra="R-106")
        mudancas[chave] = ator.pessoa_id
    if campos["situacao"] in ("conferido", "a_fazer"):
        mudancas["situacao"] = "em_elaboracao" if linha["tipo"] == "prazo" else "fazendo"
    if link.strip() and link.strip() != campos.get("minuta"):
        mudancas["minuta"] = link.strip()
    if campos.get("fora"):
        mudancas["fora"] = None  # a pessoa voltou a fazer aqui
    if mudancas:
        caderno.aplicar_mudanca(
            con,
            ator,
            linha,
            mudancas,
            liberar=("situacao", "fora", chave),
            acao="pegou",
            conferir_papel=False,
        )
    avisos.visto(con, ator, nota_id)
    return {"id": nota_id, "tipo": linha["tipo"], "campos": {**campos, **mudancas}}


def _pegar_trabalho(
    con: sqlite3.Connection, ator: Ator, nota_id: str, link: str
) -> tuple[dict[str, Any], str | None]:
    _exigir_fila(con, ator, nota_id)
    linha, campos = abrir_trabalho(con, ator, nota_id)
    nota = iniciar_execucao(con, ator, linha, campos, link)
    resultado = {
        "versao": nota_visivel(con, ator, nota_id)["versao"],
        "progresso": progresso.ultimo(con, nota_id),
        "id": nota_id,
        "tipo": linha["tipo"],
        "titulo": linha["titulo"],
        "detalhes": linha["corpo_md"],
        "de_fora": "(enviado por" in linha["origem"],
        "ate": ate(campos),
        "fatal": campos.get("data_fatal"),
        **passo(con, ator, nota),
        "origem": _origem(con, ator, nota_id),
        "arquivos": [] if linha["caso_id"] else _arquivos(entregas_de(con, ator, nota_id)),
        "minuta": nota["campos"].get("minuta"),
        "pasta": pasta_de(con, ator, linha["caso_id"], _cliente_de(con, linha, campos)),
        "padrao": organizacao.para(
            con,
            ator,
            linha,
            sem_prefixo(linha),
            campos.get("cliente"),
            1 + len(entregas_de(con, ator, nota_id, "entrega")),
        ),
        "modelos": modelos_para(con, ator, linha["titulo"], campos_do_caso(con, linha).get("area")),
        "anteriores": pecas_anteriores(con, ator, linha),
    }
    agrupar_ias(con, ator, [resultado])
    return resultado, linha["caso_id"]


def _arquivos(itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": x["id"],
            "titulo": x["titulo"],
            "papel": x["campos"].get("papel"),
            "situacao": x["campos"]["situacao"],
            "motivo": x["campos"].get("motivo"),
            "link": x["campos"].get("link"),
            "mensagem": x["campos"].get("mensagem"),
            "word": _tem_word(x["campos"], x["escrito"]),
        }
        for x in itens
    ]


# ---------------------------------------------------------------- o Word da minuta (R-107)


def _documento(con: sqlite3.Connection, ator: Ator, doc_id: str) -> tuple[sqlite3.Row, dict]:
    linha = nota_visivel(con, ator, doc_id)
    if linha["tipo"] != "documento":
        raise Invalido(
            f"{linha['titulo']} não é um arquivo.", "Os arquivos aparecem em `contexto_do_caso`."
        )
    if ator.papel == "agente" and linha["dono_id"] != ator.pessoa_id:
        minha = con.execute(
            "SELECT 1 FROM nota WHERE tipo = 'tarefa' AND caso_id = ? AND arquivada = 0 "
            "AND json_extract(campos_json, '$.quem') = ? "
            "AND json_extract(campos_json, '$.situacao') != 'feito'",
            (linha["caso_id"], ator.pessoa_id),
        ).fetchone()
        if not minha:
            raise SemPermissao(
                "Uma IA só abre arquivos dos casos em que tem trabalho aberto.", regra="R-106"
            )
    return linha, json.loads(linha["campos_json"])


def _tem_word(campos: dict[str, Any], escrito: Any) -> bool:
    return campos.get("papel") == "entrega" and not campos.get("link") and bool(escrito)


def word(
    banco: Path, ator: Ator, doc_id: str, modelo_peca: Path | None = None
) -> tuple[io.BytesIO, str]:
    """(conteúdo, nome) da minuta entregue em texto. O Word nasce agora e não fica no servidor."""
    with db.transacao(banco) as con:
        linha, campos = _documento(con, ator, doc_id)
        if not _tem_word(campos, linha["corpo_md"]):
            onde = f" Ele está em {campos['link']}" if campos.get("link") else ""
            raise NaoEncontrado(f"{linha['titulo']} não é uma minuta escrita aqui.{onde}")
        caderno.evento(con, ator, "baixou", doc_id)
    return minuta.montar(linha["corpo_md"], modelo_peca), campos["arquivo"]


def link_do_word(banco: Path, ator: Ator, doc_id: str, url_publica: str = "") -> str:
    with db.leitura(banco) as con:
        _documento(con, ator, doc_id)
    r = views.gerar(
        banco,
        ator,
        "arquivo",
        {"documento": doc_id},
        VALIDADE_ARQUIVO_HORAS,
        max_usos=5,
        url_publica=url_publica,
    )
    return r["url"]


# ---------------------------------------------------------------- entregar (R-04, R-05, R-105)


def _pode_entregar(con: sqlite3.Connection, ator: Ator, linha, campos, comprovante: bool) -> None:
    exigir_escrita(ator, "documento")
    if comprovante:
        exigir_decisao(ator)
    exigir_aberto(linha, campos)
    executor = campos.get(EXECUTOR[linha["tipo"]])
    if ator.papel == "agente" and (comprovante or executor != ator.pessoa_id):
        raise SemPermissao(
            "Uma IA entrega só os prazos internos dela, e quem comprova protocolo é uma pessoa.",
            regra="R-106",
        )
    if comprovante and not (
        ator.via == "extensao"  # quem mandou protocolar já foi conferido em `protocolos`
        or executor == ator.pessoa_id
        or ator.papel in ("socio", "controladoria")
        or not executor
    ):
        raise SemPermissao(
            f"Quem encerra é {pessoas.nomes(con).get(executor)}, a controladoria ou um sócio.",
            regra="R-05",
        )

    _exigir_fila(con, ator, linha["id"])


def _escolher_revisor(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, campos: dict, pedido: str | None
) -> str | None:
    def serve(pessoa_id: str | None) -> bool:
        p = avisos.como_ator(con, pessoa_id) if pessoa_id else None
        return bool(
            p
            and p.papel != "agente"
            and pessoa_id != ator.pessoa_id
            and avisos.enxerga(con, pessoa_id, linha["id"])
        )

    def pode_conferir(pessoa_id: str) -> bool:
        p = avisos.como_ator(con, pessoa_id)
        return bool(
            p and p.papel != "agente" and caderno.alcanca(con, ator, pessoa_id, linha["id"])
        )

    if pedido:
        escolhido = pessoas.resolver(con, pedido, ator.pessoa_id)
        if escolhido == ator.pessoa_id:
            raise Invalido("Quem fez não confere o próprio trabalho.", regra="R-04")
        if not pode_conferir(escolhido):
            raise Invalido(
                f"{pessoas.nomes(con).get(escolhido)} não pode conferir: é uma IA ou não tem "
                "acesso a este trabalho.",
                regra="R-04, R-40",
            )
        return escolhido
    responsavel = _responde(con, linha, campos)
    if linha["tipo"] == "prazo":
        ordem = [campos["responsavel"], responsavel]
    elif ator.papel == "agente":  # peça de IA vai a quem responde pelo caso
        dela = ias.ficha(con, ator.pessoa_id)
        ordem = [
            fluxos.revisor(con, linha["id"]),
            responsavel,
            linha["dono_id"],
            dela and dela["responsavel_id"],
        ]
    else:
        ordem = [fluxos.revisor(con, linha["id"]), linha["dono_id"], responsavel]
    ordem.insert(0, campos.get("revisor_padrao"))
    revisor = next((x for x in ordem if serve(x)), None)
    if not revisor and ator.papel == "agente":
        raise Invalido("Falta dizer quem vai conferir.", "Informe `revisor`.", regra="R-106")
    return revisor


def _conferir_comprovante(
    con: sqlite3.Connection, linha: sqlite3.Row, campos: dict, texto: str, protocolado: str
) -> list[str]:
    """Erros caros e fáceis de ver: comprovante de outro processo, protocolo fora do prazo."""
    alertas = []
    if linha["tipo"] == "prazo":
        p = con.execute(
            "SELECT campos_json FROM nota WHERE id = ?", (campos["processo"],)
        ).fetchone()
        numero = re.sub(r"\D", "", json.loads(p["campos_json"])["numero"])
        citados = {re.sub(r"\D", "", x) for x in contagem.CNJ.findall(texto)}
        if citados and len(numero) == 20 and numero not in citados:
            alertas.append(
                "O comprovante cita outro número de processo. Confira se é o arquivo certo."
            )
        if protocolado > campos["data_fatal"]:
            alertas.append(f"O protocolo é de depois da data fatal ({_br(campos['data_fatal'])}).")
        if campos["situacao"] == "cadastrado":
            alertas.append("Este prazo foi cumprido sem que outra pessoa conferisse a data.")
        alertas += fluxos.ao_cumprir(con, linha["id"], campos)
    return alertas


# o que se escreve quando o protocolo não saiu inteiro. "indisponível" é a palavra do tribunal fora
_RISCO = re.compile(
    r"\bsem (?:o |os |a )?(?:anexos?|documentos?|procuracao|guia|assinatura|recibo|protocolo)\b|"
    r"\bindisponi\w+|\bfora do ar\b|\binstabilidade\b|\bnao (?:foi )?(?:protocol|envi|assin|"
    r"anex|sai|consegui)\w*|\b(?:falt(?:a|ou|am|aram)|pendentes?|rascunho|agendad[oa]|"
    r"agendamento|erro|falhou|recusad[oa])\b"
)


def _sinal_de_risco(*textos: str) -> list[str]:
    """Alerta leve, sem travar: quem está com o arquivo na mão é a pessoa (R-309)."""
    achados = []
    for texto in textos:
        achados += [m[0] for m in _RISCO.finditer(pessoas.normalizar(texto))]
    if not achados:
        return []
    return [
        f"O que veio com o comprovante diz “{achados[0]}”. Mostre à pessoa: o protocolo saiu "
        "inteiro? Se não, reabra o prazo com `encerrar`, situacao reaberto."
    ]


def _br(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}"


class _Pedido(NamedTuple):
    """O que a pessoa mandou entregar, já limpo."""

    comprovante: bool
    texto: str
    link: str
    nome: str
    recado: str
    revisor: str | None
    protocolado: str
    de_fora: bool


class _Peca(NamedTuple):
    """De quem é a entrega e como ela se chama."""

    avulso: dict[str, Any] | None  # a tarefa a criar, quando ninguém tinha cadastrado o trabalho
    trabalho: str
    pasta: str  # o cliente
    titulo: str
    nome: str
    rodada: int
    link: str
    da_casa: dict[str, Any] | None  # o nome pelo padrão do escritório


def entregar(
    banco: Path,
    ator: Ator,
    trabalho_id: str,
    *,
    comprovante: bool = False,
    texto: str = "",
    link: str = "",
    nome: str = "",
    recado: str = "",
    revisor: str | None = None,
    protocolado_em: str | None = None,
    modelo_peca: Path | None = None,
    url_publica: str = "",
    de_fora: bool = False,
    versao: int | None = None,
) -> dict[str, Any]:
    """Anexa o resultado ao trabalho: o link do arquivo ou o texto (que se baixa em Word).

    `trabalho_id` pode ser o caso ou o cliente (id ou nome): vale para o que ninguém tinha
    cadastrado, e o Prumo cria a tarefa já com a entrega (R-169). Sem link nem texto, vale o link
    da minuta que já está no trabalho. Com link, o texto do recibo serve para conferir o processo.
    Sem link, a mensagem curta é a evidência guardada."""
    if comprovante:
        exigir_decisao(ator)  # antes de pedir o link: quem só prepara não encerra (R-271)
    protocolado = protocolado_em or hoje().isoformat()
    d = _Pedido(
        *(comprovante, texto.strip(), link.strip(), nome, recado, revisor, protocolado),
        de_fora,
    )
    with db.leitura(banco) as con:
        alvo = caderno.achar(con, ator, trabalho_id, ("caso", "cliente"))
    if versao is not None and comprovante and alvo["tipo"] != "prazo":
        raise Invalido("Escolha um prazo judicial.")
    if alvo["tipo"] == "pedido":  # feito por fora: volta o link ou um resumo
        return pedidos.entregar(banco, ator, alvo, d.link, d.texto or recado, comprovante)
    _exigir_conteudo(d)
    if not (d.link or comprovante) and e_recado(d.texto, alvo["tipo"]):
        return _anotar_recado(banco, ator, alvo, d.texto)
    with db.leitura(banco) as con:
        ja = _repetida(con, ator, alvo, d)
    if ja:
        return ja
    with db.leitura(banco) as con:
        peca = _resolver_peca(con, ator, alvo, d)
    arquivo, corpo = _arquivo_da_entrega(d, peca, modelo_peca)
    with db.transacao(banco) as con:
        if versao is not None:
            caderno.conferir_versao(nota_visivel(con, ator, peca.trabalho), versao)
        feito = _gravar_entrega(con, ator, d, peca, arquivo, corpo)
    # a pessoa recebe o arquivo na própria conversa, sem outra chamada
    abrir = peca.link or (
        not comprovante and url_publica and link_do_word(banco, ator, feito["id"], url_publica)
    )
    no_drive = peca.link and peca.da_casa and not comprovante
    return {
        "id": feito["id"],
        **({"trabalho": feito["trabalho"]} if peca.avulso else {}),
        **({"abrir": abrir} if abrir else {}),
        "arquivo": arquivo["arquivo"],
        "situacao": feito["situacao"],
        "mensagem": feito["mensagem"],
        **({"no_drive": _nome_no_drive(peca.da_casa)} if no_drive else {}),
        **({"alertas": feito["alertas"]} if feito["alertas"] else {}),
    }


# "já mandei a réplica" conta o que se fez: não é a peça, e virar Word enganaria quem confere
_CONTA_QUE_FEZ = re.compile(
    r"\b(?:(?:envi|mand|protocol|entreg|encaminh|termin|finaliz|junt)(?:ei|uei|ou|aram|amos)|"
    r"peticion(?:ei|ou|aram|amos)|fiz|fez|fizeram)\b|"
    r"\b(?:foi|esta|ja) (?:feit|enviad|mandad|protocolad|entregue|encaminhad|juntad|peticionad)"
)
CURTO = 300


def e_recado(texto: str, tipo: str) -> bool:
    """No prazo se entrega peça, e peça não cabe em duas linhas: texto curto é sempre recado, conte
    ele como contar ("A Carla informa que já saiu"). Na tarefa, um texto curto pode ser o trabalho:
    só é recado o que conta que fizeram (R-401)."""
    if not texto or len(texto) > CURTO or "\n\n" in texto or texto.startswith("#"):
        return False
    return tipo == "prazo" or bool(_CONTA_QUE_FEZ.search(pessoas.normalizar(texto)))


def _anotar_recado(banco: Path, ator: Ator, alvo: sqlite3.Row, texto: str) -> dict[str, Any]:
    """O que a pessoa contou fica no trabalho, como comentário, e ele continua aberto (R-382)."""
    caderno.registrar(banco, ator, "comentario", {"sobre": alvo["id"]}, corpo_md=texto)
    falta = {
        "prazo": "O prazo segue aberto. Para cumprir, use `entregar` com comprovante=true "
        "e `texto` curto ou `link` do recibo.",
        "tarefa": "O prazo interno segue aberto. Está pronto? `atualizar` a situacao para feito.",
    }.get(alvo["tipo"], "")
    return {
        "id": alvo["id"],
        "situacao": json.loads(alvo["campos_json"]).get("situacao") or "",
        "mensagem": " ".join(
            f"Anotei em {sem_prefixo(alvo)}. Nenhum arquivo foi criado. {falta} Se o texto era a "
            "própria peça, mande-a inteira.".split()
        ),
    }


def _exigir_conteudo(d: _Pedido) -> None:
    if d.comprovante and not d.link and (not d.texto or len(d.texto) > 2000):
        raise Invalido(
            "Informe o cumprimento em até 2.000 caracteres ou envie o link do comprovante.",
            regra="R-05",
        )
    if d.texto and d.link and not d.comprovante:
        raise Invalido("Entregue uma coisa por vez: `link` ou `texto`.")
    if len(d.texto) > MAX_TEXTO:
        raise Invalido("Este texto é longo demais.", "Escreva no Drive e mande o `link`.")


def _repetida(
    con: sqlite3.Connection, ator: Ator, alvo: sqlite3.Row, d: _Pedido
) -> dict[str, Any] | None:
    dele = json.loads(alvo["campos_json"])
    aberto = dele.get("situacao") not in ENCERRADO.get(alvo["tipo"], ())
    link = d.link or (dele.get("minuta") or "" if aberto and not d.texto else "")
    if not (link or d.texto):
        return None
    return _ja_entregue(con, ator, alvo, d.comprovante, d.texto, link)


def _resolver_peca(con: sqlite3.Connection, ator: Ator, alvo: sqlite3.Row, d: _Pedido) -> _Peca:
    """Confere se pode entregar e resolve cliente, nome e rodada. Ainda não grava."""
    link, trabalho_id = d.link, alvo["id"]
    avulso = _dados_do_avulso(con, ator, alvo, d.nome, link, d.comprovante)
    if avulso:
        pasta = avulso.get("cliente") or json.loads(alvo["campos_json"])["cliente"]
        linha, cliente, rodada, titulo = alvo, avulso.get("cliente"), 1, avulso["o_que"]
    else:
        linha, campos = abrir_trabalho(con, ator, trabalho_id)
        _pode_entregar(con, ator, linha, campos, d.comprovante)
        if not d.comprovante:
            _escolher_revisor(con, ator, linha, campos, d.revisor)
        elif _data(d.protocolado) > hoje():
            raise Invalido("A data do protocolo está no futuro.")
        rodada = 1 + len(entregas_de(con, ator, trabalho_id, "entrega"))
        pasta, titulo = _cliente_de(con, linha, campos), sem_prefixo(linha)
        cliente = campos.get("cliente")
        if not (d.texto or link):
            link = campos.get("minuta") or ""
    # só o nome: `linha` é o caso ou o cliente quando a peça chegou sem trabalho cadastrado
    nome = re.sub(r"\.(docx?|pdf|md|txt)$", "", d.nome.strip()) or titulo
    da_casa = organizacao.para(con, ator, linha, nome, cliente, rodada)
    return _Peca(avulso, trabalho_id, pasta, titulo, nome, rodada, link, da_casa)


def _arquivo_da_entrega(
    d: _Pedido, peca: _Peca, modelo_peca: Path | None
) -> tuple[dict[str, Any], str]:
    """O nome do arquivo e o link; sem link, o texto que vira Word."""
    if peca.link:
        padrao = "Comprovante do protocolo" if d.comprovante else peca.titulo
        return {"arquivo": d.nome.strip()[:200] or padrao, "link": peca.link}, ""
    if d.comprovante:
        return {"arquivo": "Cumprimento informado"}, ""
    if not d.texto:
        raise Invalido(
            "Falta o que entregar.",
            "Mande em `link` o endereço do arquivo no Drive do escritório; sem Drive, o `texto`.",
        )
    minuta.montar(d.texto, modelo_peca)  # se o Word não sai, a recusa é agora e não ao baixar
    titulo = re.sub(r'[\\/:*?"<>|]+', " ", peca.nome)[:120].strip()
    chamado = peca.da_casa["arquivo"] if peca.da_casa else f"{titulo} (v{peca.rodada})"
    return {"arquivo": f"{chamado}.docx"}, d.texto


def _gravar_entrega(
    con: sqlite3.Connection,
    ator: Ator,
    d: _Pedido,
    peca: _Peca,
    arquivo: dict[str, Any],
    corpo: str,
) -> dict[str, Any]:
    """Grava o documento e move o trabalho, conferindo de novo: algo pode ter mudado."""
    trabalho_id, alertas = peca.trabalho, []
    if peca.avulso:
        trabalho_id = caderno.registrar_em(con, ator, "tarefa", peca.avulso)["id"]
        alertas = _abertos_no_caso(con, ator, peca.avulso.get("caso"), trabalho_id)
    linha, campos = abrir_trabalho(con, ator, trabalho_id)
    _pode_entregar(con, ator, linha, campos, d.comprovante)
    revisor = None if d.comprovante else _escolher_revisor(con, ator, linha, campos, d.revisor)
    if not (revisor or d.comprovante) and d.de_fora:
        revisor = ator.pessoa_id  # quem fez foi outra IA: quem levou lê antes de usar (R-442)
    doc = _registrar_documento(con, ator, d, peca.pasta, linha, revisor, arquivo, corpo)
    if d.comprovante:
        situacao = "cumprido" if linha["tipo"] == "prazo" else "feito"
        mensagem = (
            f"Cumprimento registrado. {sem_prefixo(linha)}."
            if not d.link
            else f"Encerrado com comprovante: {sem_prefixo(linha)}."
        )
        alertas = _alertas_do_comprovante(con, ator, linha, campos, d)
    else:
        situacao, mensagem = _depois_da_entrega(con, ator, linha, campos, revisor)
    mudou = {"situacao": situacao} if situacao and situacao != campos["situacao"] else {}
    if campos.get("fora"):
        mudou["fora"] = None  # voltou (R-425)
    do_vencido = _mover_trabalho(con, ator, linha, campos, mudou, d)
    _avisar_da_entrega(con, ator, linha, doc["id"], revisor, d.comprovante and do_vencido is None)
    return {
        "id": doc["id"],
        "trabalho": trabalho_id,
        "situacao": situacao or campos["situacao"],
        "mensagem": mensagem,
        "alertas": [*(do_vencido or []), *alertas],
    }


def _registrar_documento(
    con: sqlite3.Connection,
    ator: Ator,
    d: _Pedido,
    cliente: str,
    linha: sqlite3.Row,
    revisor: str | None,
    arquivo: dict[str, Any],
    corpo: str,
) -> dict[str, Any]:
    novo = {
        **arquivo,
        "trabalho": linha["id"],
        "papel": "comprovante" if d.comprovante else "entrega",
        "mensagem": d.recado.strip()[:2000] or None,
        # o estagiário trabalha no caso sem ver o cadastro do cliente
        "cliente": cliente if cliente and avisos.enxerga(con, ator.pessoa_id, cliente) else None,
        "caso": linha["caso_id"],
    }
    if d.comprovante:
        novo["protocolado_em"] = d.protocolado
        if not d.link:
            novo["mensagem"] = d.texto
    else:
        novo["rodada"] = 1 + len(entregas_de(con, ator, linha["id"], "entrega"))
        novo["revisor"] = revisor
    return caderno.registrar_em(
        con, ator, "documento", novo, corpo_md=corpo, visibilidade=linha["visibilidade"]
    )


def _alertas_do_comprovante(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, campos: dict, d: _Pedido
) -> list[str]:
    alertas = _conferir_comprovante(con, linha, campos, d.texto, d.protocolado)
    alertas += _sinal_de_risco(d.recado, d.nome, d.texto)
    if d.link and linha["tipo"] == "prazo" and not contagem.CNJ.search(d.texto):
        alertas.append("O Prumo não abre links: confira se o comprovante é deste processo.")
    alertas += protocolos.ao_comprovar(con, ator, linha["id"])
    return alertas + propositura.falta_numero(con, linha["caso_id"], d.texto)


def _mover_trabalho(
    con: sqlite3.Connection,
    ator: Ator,
    linha: sqlite3.Row,
    campos: dict,
    mudou: dict[str, Any],
    d: _Pedido,
) -> list[str] | None:
    """Muda a situação. Volta os alertas do prazo que venceu nisto; fora desse caso, `None`."""
    if not mudou:
        return None
    r = caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        mudou,
        liberar=("situacao", "fora"),
        acao="cumpriu" if d.comprovante else "entregou",
        conferir_papel=False,
        marca={"_protocolo": d.protocolado} if d.comprovante else None,
    )
    if linha["tipo"] == "prazo" and cuidados.venceu(campos, {**campos, **mudou}):
        return r["alertas"]
    return None


def _avisar_da_entrega(
    con: sqlite3.Connection,
    ator: Ator,
    linha: sqlite3.Row,
    doc_id: str,
    revisor: str | None,
    cumprido: bool,
) -> None:
    avisos.visto(con, ator, linha["id"])
    for velha in entregas_de(con, ator, linha["id"], "entrega"):  # já corrigiu
        avisos.sem_efeito(con, ator.pessoa_id, "devolvida", velha["id"])
    if revisor:
        avisos.avisar(con, ator, revisor, "conferir", doc_id)
    controlador = campos_do_caso(con, linha).get("controlador")
    if cumprido and linha["tipo"] == "prazo" and controlador:
        avisos.avisar(con, ator, controlador, "cumprido", linha["id"])


def _ja_entregue(
    con: sqlite3.Connection,
    ator: Ator,
    alvo: sqlite3.Row,
    comprovante: bool,
    texto: str,
    link: str,
) -> dict[str, Any] | None:
    """A mesma entrega outra vez: a conexão caiu e a IA repetiu (R-270). A que voltou para corrigir
    não conta: o arquivo do Drive muda sem mudar o link."""
    clausula, p = clausula_visivel(ator)
    x = con.execute(
        "SELECT n.* FROM nota n WHERE n.tipo = 'documento' AND n.dono_id = :eu "
        "AND n.arquivada = 0 AND n.criada_em >= :desde "
        "AND json_extract(n.campos_json, '$.papel') = :papel "
        "AND json_extract(n.campos_json, '$.situacao') != 'recusado' "
        "AND coalesce(json_extract(n.campos_json, '$.link'), '') = :link AND n.corpo_md = :texto "
        "AND (:registro IS NULL OR json_extract(n.campos_json,'$.mensagem')=:registro) "
        "AND (json_extract(n.campos_json, '$.trabalho') = :alvo OR n.caso_id = :alvo "
        "OR (n.caso_id IS NULL AND json_extract(n.campos_json, '$.cliente') = :alvo)) "
        f"AND {clausula} ORDER BY n.criada_em DESC LIMIT 1",
        {
            **p,
            "eu": ator.pessoa_id,
            "desde": caderno.ha_pouco(),
            "papel": "comprovante" if comprovante else "entrega",
            "link": link,
            "texto": "" if link or comprovante else texto,
            "registro": texto if comprovante and not link else None,
            "alvo": alvo["id"],
        },
    ).fetchone()
    if not x:
        return None
    campos = json.loads(x["campos_json"])
    trabalho = caderno.nota_visivel(con, ator, campos["trabalho"])
    como_esta = json.loads(trabalho["campos_json"])["situacao"]
    if trabalho["tipo"] == "tarefa" and como_esta == "fazendo" and ator.escopo == "total":
        return None  # a IA que prepara guardou; agora é a pessoa, concluindo
    return {
        "id": x["id"],
        "trabalho": trabalho["id"],
        "arquivo": campos["arquivo"],
        "situacao": como_esta,
        "repetida": True,
        "mensagem": f"Isto já estava entregue: {sem_prefixo(trabalho)}. Não dupliquei.",
    }


def _nome_no_drive(da_casa: dict[str, Any]) -> str:
    return (
        f"Pelo padrão da casa, o arquivo se chama “{da_casa['arquivo']}”. Se você vê o Drive e o "
        "nome está diferente, diga à pessoa e ofereça a troca; não renomeie sem o ok."
    )


def _dados_do_avulso(
    con: sqlite3.Connection,
    ator: Ator,
    alvo: sqlite3.Row,
    nome: str,
    link: str,
    comprovante: bool,
) -> dict[str, Any] | None:
    """A tarefa a criar quando a entrega é para um caso ou cliente, e não para um trabalho."""
    if alvo["tipo"] not in ("caso", "cliente"):
        return None
    if ator.papel == "agente":
        raise SemPermissao("Uma IA entrega só os prazos internos dela.", regra="R-106")
    exigir_escrita(ator, "tarefa")
    if comprovante:
        raise Invalido(
            "O comprovante encerra um prazo: diga qual.",
            "Veja os abertos em `contexto_do_caso`.",
            regra="R-05",
        )
    if not nome.strip():
        raise Invalido(
            "Falta dizer o que é.", "Mande em `nome`, ex.: Petição inicial, Parecer sobre locação."
        )
    campo = alvo["tipo"]
    if link:  # a IA que não recebeu a resposta tenta de novo: não vira duas tarefas
        clausula, p = clausula_visivel(ator)
        ja = con.execute(
            f"SELECT json_extract(n.campos_json, '$.trabalho') AS t FROM nota n WHERE "
            f"n.tipo = 'documento' AND n.arquivada = 0 AND {clausula} "
            f"AND json_extract(n.campos_json, '$.link') = :link "
            f"AND json_extract(n.campos_json, '$.{campo}') = :alvo "
            f"AND json_extract(n.campos_json, '$.trabalho') IS NOT NULL",
            {**p, "link": link, "alvo": alvo["id"]},
        ).fetchone()
        if ja:
            raise Conflito(
                "Este link já foi entregue aqui.",
                f"Para uma versão nova, entregue no trabalho {ja['t']}.",
            )
    return {"o_que": nome.strip()[:200], "quem": ator.pessoa_id, campo: alvo["id"]}


def _abertos_no_caso(
    con: sqlite3.Connection, ator: Ator, caso_id: str | None, menos: str
) -> list[str]:
    """Peça entregue solta com prazo aberto no caso: talvez fosse dele, que continua correndo."""
    if not caso_id:
        return []
    clausula, p = clausula_visivel(ator)
    abertos = con.execute(
        f"SELECT n.id, n.titulo FROM nota n WHERE n.caso_id = :caso AND n.id != :menos "
        f"AND n.arquivada = 0 AND {clausula} AND ("
        f"(n.tipo = 'prazo' AND json_extract(n.campos_json, '$.situacao') NOT IN "
        f"('cumprido', 'dispensado', 'perdido')) OR (n.tipo = 'tarefa' AND "
        f"json_extract(n.campos_json, '$.situacao') != 'feito' "
        f"AND json_extract(n.campos_json, '$.quem') = :eu)) LIMIT 5",
        {**p, "caso": caso_id, "menos": menos},
    ).fetchall()
    if not abertos:
        return []
    quais = "; ".join(f"{x['titulo']} ({x['id']})" for x in abertos)
    return [f"Continua aberto neste caso: {quais}. Se a peça é de um deles, entregue também nele."]


def _depois_da_entrega(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, campos: dict, revisor: str | None
) -> tuple[str | None, str]:
    quem = pessoas.nomes(con).get(revisor, "")
    if linha["tipo"] == "tarefa":
        if revisor:
            return "aguardando", f"Entregue. {quem} vai conferir."
        if ator.escopo == "prepara":  # sem quem confira, quem conclui é a pessoa (R-271)
            return "fazendo", "Guardado. O prazo interno continua aberto: a pessoa lê e conclui."
        return "feito", "Entregue, e o prazo interno está concluído."
    # prazo sem a data conferida continua cadastrado: a minuta anda, mas a pendência não some
    andando = campos["situacao"] != "cadastrado"
    if revisor:
        return (
            "minuta_em_revisao" if andando else None,
            f"Entregue. {quem} vai conferir. O prazo continua aberto até o comprovante.",
        )
    return (
        "em_elaboracao" if andando else None,
        "Guardado. O prazo continua aberto até chegar o comprovante do protocolo.",
    )


def _data(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise Invalido("Data do protocolo inválida.", "Use AAAA-MM-DD.") from None


# ---------------------------------------------------------------- conferir (R-03, R-04, R-82)


def conferir(
    banco: Path, ator: Ator, nota_id: str, certo: bool, motivo: str = "", url_publica: str = ""
) -> dict[str, Any]:
    """Confere a data de um prazo, uma entrega, um comprovante, o que um colega fez a pedido, um
    documento do cliente ou uma notícia para ele (que volta com o recado pronto para mandar)."""
    motivo = motivo.strip()
    if ator.papel == "agente":
        raise SemPermissao("Quem confere é uma pessoa.", regra="R-106")
    exigir_decisao(ator)
    if not certo and not motivo:
        raise Invalido(
            "Diga o que está errado.", "Pergunte à pessoa e envie em `motivo`, em uma frase."
        )
    with db.transacao(banco) as con:
        linha = nota_visivel(con, ator, nota_id)
        campos = json.loads(linha["campos_json"])
        if linha["tipo"] == "prazo" and campos.get("dispensado_por"):
            return _conferir_dispensa(con, ator, linha, campos, certo, motivo)
        if linha["tipo"] == "prazo":
            return _conferir_data(con, ator, linha, campos, certo, motivo)
        if linha["tipo"] == "pedido":
            return pedidos.devolver(con, ator, linha, certo, motivo)
        if linha["tipo"] == "risco":
            return provisao.decidir(con, ator, linha, campos, certo, motivo)
        if linha["tipo"] == "noticia":
            r = noticias.decidir(con, ator, linha, campos, certo, motivo)
        else:
            return _conferir_arquivo(con, ator, linha, campos, certo, motivo)
    return {**r, **noticias.recado(banco, ator, nota_id, url_publica)} if certo else r


def conferir_varios(banco: Path, ator: Ator, ids: list[str]) -> dict[str, Any]:
    """Um ok para as datas de vários prazos. Cada uma por si: a que não pode fica, com o motivo."""
    ids = list(dict.fromkeys(ids))
    if not 1 <= len(ids) <= esteira.MAX_POR_OK:
        raise Invalido(
            f"São de 1 a {esteira.MAX_POR_OK} por vez.",
            "Mande estas primeiro; depois, as seguintes.",
            regra="R-455",
        )
    if ator.papel == "agente":
        raise SemPermissao("Quem confere é uma pessoa.", regra="R-106")
    exigir_decisao(ator)
    feitas: list[dict[str, Any]] = []
    ficaram: list[dict[str, Any]] = []
    with db.transacao(banco) as con:
        nomes = pessoas.nomes(con)
        for i in ids:
            con.execute("SAVEPOINT uma")
            try:
                linha = nota_visivel(con, ator, i)
                c = json.loads(linha["campos_json"])
                if linha["tipo"] != "prazo" or c.get("dispensado_por"):
                    raise Invalido("Em bloco, só a data de prazo. O resto, um a um.")
                _conferir_data(con, ator, linha, c, True, "")
                quem = nomes.get(c["responsavel"], "")
                feitas.append(
                    {
                        "id": i,
                        "titulo": linha["titulo"],
                        "data_fatal": c["data_fatal"],
                        "responsavel": quem,
                    }
                )
            except ErroPrumo as erro:
                con.execute("ROLLBACK TO uma")
                ficaram.append({"id": i, "porque": erro.mensagem})
            con.execute("RELEASE uma")
    n = len(feitas)
    dita = f"{n} {'data conferida' if n == 1 else 'datas conferidas'} por {ator.nome}."
    return {"feitas": feitas, "ficaram": ficaram, "destino": "prazo", "mensagem": dita}


def _conferir_arquivo(con, ator: Ator, linha, campos: dict, certo: bool, motivo: str) -> dict:
    if linha["tipo"] != "documento":
        raise Invalido(
            "Só se confere prazo, arquivo, pedido, risco ou notícia.",
            "Tarefa: confira a entrega dela, que aparece em `ler`. Ainda não há entrega: "
            "`atualizar` o prazo interno ou comente com @Nome.",
        )
    if campos.get("papel") == "comprovante":
        return _conferir_protocolo(con, ator, linha, campos, certo, motivo)
    if campos["situacao"] not in ("recebido", "falta"):
        raise Conflito(f"Este arquivo já foi {campos['situacao']}.", _mais_nova(con, ator, linha))
    if campos.get("papel") == "entrega":
        return _conferir_entrega(con, ator, linha, campos, certo, motivo)
    # chegou por fora (balcão, WhatsApp) e não serve: continua faltando, no mesmo pedido (R-339)
    da_lista = campos["situacao"] == "falta" or "cobrancas" in campos
    return _conferir_do_cliente(con, ator, linha, certo, motivo, da_lista)


def _mais_nova(con: sqlite3.Connection, ator: Ator, doc: sqlite3.Row) -> str:
    """O código da entrega que vale agora, para a IA não ter de procurar (R-349)."""
    c = json.loads(doc["campos_json"])
    if c.get("papel") != "entrega":
        return ""
    ultima = entregas_de(con, ator, c["trabalho"], "entrega")[0]
    if ultima["id"] == doc["id"]:
        return ""
    falta = "" if ultima["campos"]["situacao"] == "recebido" else ", que também já foi conferida"
    return f"A versão nova é `{ultima['id']}`{falta}."


def _marcar_documento(
    con, ator: Ator, linha, certo: bool, motivo: str, errado: str = "recusado"
) -> None:
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        {"situacao": "conferido" if certo else errado, "motivo": motivo or None},
        liberar=("situacao", "motivo"),
        acao="conferiu" if certo else "devolveu",
        conferir_papel=False,
    )


def _conferir_data(con, ator: Ator, linha, campos: dict, certo: bool, motivo: str) -> dict:
    if campos["situacao"] != "cadastrado":
        raise Conflito(f"A data deste prazo já foi conferida ({campos['situacao']}).")
    autor = quem_pos_a_data(con, linha["id"])
    pela_ia = campos.get("a_validar")  # quem cadastrou pode validar, com a conta à vista (R-461)
    podem = (campos["responsavel"], autor) if pela_ia else (campos["responsavel"],)
    if ator.papel not in ("socio", "controladoria") and ator.pessoa_id not in podem:
        raise SemPermissao(
            "Quem confere a data é o responsável, a controladoria ou um sócio.", regra="R-03"
        )
    if pela_ia and not certo:
        return _voltar_para_a_esteira(con, ator, linha, campos, motivo)
    if certo and not pela_ia and autor == ator.pessoa_id:
        raise SemPermissao(
            "Quem pôs a data não confere a própria conta.",
            "Peça a outra pessoa: o responsável, a controladoria ou um sócio.",
            regra="R-03",
        )
    data = _br(campos["data_fatal"])
    if certo:
        if pela_ia:
            medidas.espera(con, "minutos até: validar a data", linha["criada_em"])
        r = caderno.aplicar_mudanca(
            con,
            ator,
            linha,
            {
                "situacao": "conferido",
                **({"a_validar": None, "validado_por": ator.pessoa_id} if pela_ia else {}),
            },
            liberar=("situacao", "a_validar", "validado_por"),
            acao="validou" if pela_ia else "conferiu",
            conferir_papel=False,
        )
        return {**r, "mensagem": f"Data conferida: {data}."}
    c = caderno.registrar_em(
        con,
        ator,
        "comentario",
        {"sobre": linha["id"]},
        corpo_md=motivo,
        visibilidade=linha["visibilidade"],
    )
    for pessoa in {autor, linha["dono_id"]} - {None}:
        avisos.avisar(con, ator, pessoa, "contestado", c["id"])
    return {
        "id": linha["id"],
        "situacao": "cadastrado",
        "mensagem": "Quem cadastrou foi avisado. O prazo segue aberto até a data ser corrigida.",
    }


def _voltar_para_a_esteira(con, ator: Ator, linha, campos: dict, motivo: str) -> dict:
    """O prazo que a IA cadastrou não estava certo: sai da agenda, com o que veio junto, e a
    publicação volta para “Dúvida”, com o que a pessoa disse. Nada se perde (R-462)."""
    return {
        "id": esteira.tirar_da_agenda(con, ator, linha, motivo),
        "mensagem": f"{linha['titulo']} saiu da agenda. A publicação voltou para “Dúvida”, com o "
        "motivo: `triar` com a data certa, ou com outro destino.",
    }


def _conferir_entrega(con, ator: Ator, doc, campos: dict, certo: bool, motivo: str) -> dict:
    trabalho, t = abrir_trabalho(con, ator, campos["trabalho"])
    if doc["dono_id"] == ator.pessoa_id and campos.get("revisor") != ator.pessoa_id:
        outro = pessoas.nomes(con).get(campos.get("revisor"))
        raise SemPermissao(
            "Quem fez não confere o próprio trabalho.",
            (
                f"Quem confere é {outro}: já está na lista dessa pessoa. "
                if outro
                else "Entregue de novo com o `revisor`, ou peça a um colega. "
            )
            + "Já foi protocolado? `entregar` com o comprovante encerra o trabalho.",
            regra="R-04",
        )
    responsavel = _responde(con, trabalho, t)
    if ator.papel != "socio" and ator.pessoa_id not in (
        campos.get("revisor"),
        responsavel,
        t.get(EXECUTOR[trabalho["tipo"]]),
        trabalho["dono_id"],
    ):
        raise SemPermissao(
            f"Quem confere é {pessoas.nomes(con).get(campos.get('revisor'), 'o responsável')}.",
            regra="R-04",
        )
    if entregas_de(con, ator, trabalho["id"], "entrega")[0]["id"] != doc["id"]:
        raise Conflito("Já existe uma versão mais nova desta entrega.", _mais_nova(con, ator, doc))
    _marcar_documento(con, ator, doc, certo, motivo)
    if trabalho["tipo"] == "tarefa":
        situacao = "feito" if certo else "fazendo"
    else:
        situacao = "em_elaboracao" if t["situacao"] != "cadastrado" else "cadastrado"
    if situacao != t["situacao"] and t["situacao"] not in ENCERRADO[trabalho["tipo"]]:
        caderno.aplicar_mudanca(
            con,
            ator,
            trabalho,
            {"situacao": situacao},
            liberar=("situacao",),
            acao="conferiu" if certo else "devolveu",
            conferir_papel=False,
        )
    avisos.avisar(con, ator, doc["dono_id"], "aprovada" if certo else "devolvida", doc["id"])
    if not certo:
        fim = "Devolvido para corrigir."
    elif trabalho["tipo"] == "prazo":
        fim = "Aprovado. Falta protocolar e enviar o comprovante."
    else:
        fim = "Aprovado, e o prazo interno está concluído."
        autor = avisos.como_ator(con, doc["dono_id"])
        if autor and autor.papel == "agente":
            fim += " Se há mensagem para o cliente, quem envia é uma pessoa."
    return {"id": doc["id"], "trabalho": trabalho["id"], "situacao": situacao, "mensagem": fim}


def _conferir_protocolo(con, ator: Ator, doc, campos: dict, certo: bool, motivo: str) -> dict:
    """Comprovante errado reabre o trabalho: o prazo não pode ficar cumprido sem prova."""
    if ator.papel not in ("socio", "controladoria") and ator.pessoa_id != doc["dono_id"]:
        raise SemPermissao("Quem confere comprovante é a controladoria ou um sócio.", regra="R-05")
    if certo and ator.pessoa_id == doc["dono_id"]:
        raise SemPermissao("Quem enviou o comprovante não o confere.", regra="R-04")
    if campos["situacao"] == "recusado" or (certo and campos["situacao"] == "conferido"):
        raise Conflito(f"Este comprovante já foi {campos['situacao']}.")
    _marcar_documento(con, ator, doc, certo, motivo)
    if certo:
        return {"id": doc["id"], "mensagem": "Comprovante conferido."}
    trabalho, t = abrir_trabalho(con, ator, campos["trabalho"])
    outros = [
        x
        for x in entregas_de(con, ator, trabalho["id"], "comprovante")
        if x["campos"]["situacao"] != "recusado"
    ]
    if t["situacao"] in ("cumprido", "feito") and not outros:
        caderno.aplicar_mudanca(
            con,
            ator,
            trabalho,
            {"situacao": _situacao_ao_reabrir(con, trabalho)},
            liberar=("situacao",),
            acao="reabriu",
            conferir_papel=False,
        )
    executor = t.get(EXECUTOR[trabalho["tipo"]])
    for pessoa in {doc["dono_id"], executor} - {None}:
        avisos.avisar(con, ator, pessoa, "devolvida", doc["id"])
    return {
        "id": doc["id"],
        "trabalho": trabalho["id"],
        "mensagem": f"Comprovante recusado. {trabalho['titulo']} voltou a ficar em aberto.",
    }


def _situacao_ao_reabrir(con: sqlite3.Connection, trabalho: sqlite3.Row) -> str:
    """Volta ao que era antes de encerrar: prazo nunca conferido volta como cadastrado (R-03)."""
    if trabalho["tipo"] == "tarefa":
        return "fazendo"
    linha = con.execute(
        "SELECT json_extract(antes_json, '$.situacao') AS s FROM evento WHERE nota_id = ? "
        "AND json_extract(depois_json, '$.situacao') IN ('cumprido', 'dispensado', 'perdido') "
        "ORDER BY id DESC LIMIT 1",
        (trabalho["id"],),
    ).fetchone()
    return "cadastrado" if not linha or linha["s"] == "cadastrado" else "em_elaboracao"


def _conferir_do_cliente(con, ator: Ator, doc, certo: bool, motivo: str, da_lista: bool) -> dict:
    """`da_lista`: foi pedido ao cliente. Veio errado, volta a faltar: senão, some da cobrança."""
    exigir_escrita(ator, "documento")
    errado = "falta" if da_lista else "recusado"
    _marcar_documento(con, ator, doc, certo, motivo, errado)
    # a tarefa "Conferir N documentos" se encerra com o último
    for t in con.execute(
        "SELECT v.origem_id AS id FROM vinculo v JOIN nota n ON n.id = v.origem_id "
        "WHERE v.destino_id = ? AND v.rotulo = 'conferir' AND n.tipo = 'tarefa' "
        "AND json_extract(n.campos_json, '$.situacao') != 'feito'",
        (doc["id"],),
    ).fetchall():
        falta = con.execute(
            "SELECT 1 FROM vinculo v JOIN nota d ON d.id = v.destino_id WHERE v.origem_id = ? "
            "AND v.rotulo = 'conferir' "
            "AND json_extract(d.campos_json, '$.situacao') = 'recebido'",
            (t["id"],),
        ).fetchone()
        if not falta:
            caderno.aplicar_mudanca(
                con,
                ator,
                nota_visivel(con, ator, t["id"]),
                {"situacao": "feito"},
                conferir_papel=False,
            )
    return {
        "id": doc["id"],
        "situacao": "conferido" if certo else errado,
        "mensagem": "Documento conferido."
        + ("" if json.loads(doc["campos_json"]).get("link") else " Anote em `link` onde ele está.")
        if certo
        else "Voltou para a lista do que falta. Peça outro ao cliente com `link_para_cliente`."
        if da_lista
        else "Documento recusado. Peça outro ao cliente.",
    }


# ---------------------------------------------------------------- encerrar sem protocolo (R-05)


def encerrar(
    banco: Path,
    ator: Ator,
    item_id: str,
    situacao: str,
    motivo: str = "",
    confirmar: str = "",
) -> dict[str, Any]:
    """O que não vai ser feito: prazo, pedido ou documento que o cliente não precisa mais mandar,
    cada um com as suas saídas (R-239)."""
    exigir_decisao(ator)
    with db.transacao(banco) as con:
        linha = nota_visivel(con, ator, item_id)
        tipo = linha["tipo"]
        if tipo == "documento":
            return cobrancas.dispensar(con, ator, linha, situacao, motivo.strip())
    if tipo == "pedido":
        if situacao not in ("recusado", "cancelado"):
            raise Invalido(
                f"Pedido não fica '{situacao}'.",
                "Não pode fazer: recusado. Quem pediu desistiu: cancelado. Já fez: `entregar`. "
                "Falta corrigir o que voltou: `conferir` com certo=false e o motivo.",
                regra="R-87",
            )
        return pedidos.responder(banco, ator, item_id, situacao, motivo)
    if tipo == "tarefa":
        raise Invalido(
            "Tarefa se muda com `atualizar`: `situacao` feito, ou a fazer para reabrir.",
            "Falta corrigir o que entregaram: `conferir` a entrega com certo=false e o motivo.",
        )
    if situacao in ("recusado", "cancelado"):
        raise Invalido(
            f"Só pedido fica '{situacao}'.", "Prazo: dispensado, perdido ou reaberto.", regra="R-05"
        )
    if situacao == "perdido" and tipo == "prazo":
        codigo = chaves.da_previa("perdido", ator.pessoa_id, item_id, linha["versao"])
        if not confirmou(ator, confirmar, codigo):
            return _antes_de_perder(linha, codigo)
    return encerrar_prazo(banco, ator, item_id, situacao, motivo)


def _antes_de_perder(linha: sqlite3.Row, codigo: str) -> dict[str, Any]:
    """Um "pode" solto não registra prazo perdido: vencido e aberto costuma ser prazo cumprido sem
    comprovante (R-434)."""
    campos = json.loads(linha["campos_json"])
    exigir_aberto(linha, campos)
    return {
        "id": linha["id"],
        "situacao": campos["situacao"],
        "mensagem": f"Nada foi gravado. Pergunte à pessoa, com estas palavras: “{linha['titulo']}, "
        f"com data fatal em {contagem.dizer(campos['data_fatal'])}, foi perdido, ou foi cumprido e "
        "falta o comprovante?” Cumprido: `entregar` com o comprovante. Não corre mais: situacao "
        "dispensado. Perdido mesmo, dito por ela: repita com "
        f"confirmar='{codigo}'. Os sócios são avisados.",
    }


def encerrar_prazo(
    banco: Path,
    ator: Ator,
    prazo_id: str,
    situacao: str,
    justificativa: str,
    *,
    versao: int | None = None,
) -> dict[str, Any]:
    """Dispensado, perdido ou reaberto, com motivo opcional."""
    exigir_decisao(ator)
    justificativa = justificativa.strip()
    if situacao not in ("dispensado", "perdido", "reaberto"):
        raise Invalido("Use dispensado, perdido ou reaberto.", "Cumprido exige comprovante.")
    if not justificativa:
        justificativa = "Motivo não informado."
    with db.transacao(banco) as con:
        limites.exigir_calma(con, ator)
        linha, campos = abrir_trabalho(con, ator, prazo_id)
        if versao is not None:
            caderno.conferir_versao(linha, versao)
        if linha["tipo"] != "prazo":
            raise Invalido(
                "Só o processual se encerra assim. Prazo interno se conclui com `atualizar`."
            )
        encerrado = campos["situacao"] in ENCERRADO["prazo"]
        chefia = ator.papel in ("socio", "controladoria")
        if situacao == "reaberto":
            if not encerrado:
                raise Conflito("Este prazo já está aberto.")
            # o que outro dispensou no lugar dele, o responsável traz de volta sozinho (R-392)
            de_outro = campos.get("dispensado_por") not in (None, ator.pessoa_id)
            if not chefia and not (de_outro and ator.pessoa_id == campos["responsavel"]):
                raise SemPermissao("Quem reabre é a controladoria ou um sócio.", regra="R-05")
            nova = "cadastrado"  # a data volta a pedir conferência
        else:
            exigir_aberto(linha, campos)
            if ator.papel == "agente" or not (chefia or ator.pessoa_id == campos["responsavel"]):
                raise SemPermissao(
                    "Quem encerra é o responsável, a controladoria ou um sócio.", regra="R-05"
                )
            nova = situacao
        r = _encerrar_em(con, ator, linha, campos, situacao, nova, justificativa)
    return {
        "id": prazo_id,
        "situacao": nova,
        "mensagem": f"{linha['titulo']}: {situacao}.{r}",
    }


def _encerrar_em(
    con, ator: Ator, linha, campos: dict, situacao: str, nova: str, justificativa: str
) -> str:
    """Grava e avisa. O prazo que outra pessoa dispensou não some da lista de quem responde por ele:
    fica marcado até essa pessoa, ou quem controla, dizer que está certo (R-392)."""
    dele, prazo_id = campos["responsavel"], linha["id"]
    alheio = dele != ator.pessoa_id and avisos.como_ator(con, dele) is not None
    marca = espera.frear(con, ator, dele) if situacao != "reaberto" else {}
    falta_ok = alheio and situacao == "dispensado"
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        {
            "situacao": nova,
            "justificativa": justificativa,
            "dispensado_por": ator.pessoa_id if falta_ok else None,
        },
        liberar=("situacao", "justificativa", "dispensado_por"),
        acao="reabriu" if situacao == "reaberto" else f"marcou como {situacao}",
        conferir_papel=False,
        marca=marca,
    )
    if situacao == "perdido":
        socios = {p["id"] for p in pessoas.listar(con) if p["papel"] == "socio"}
        outros = (socios | {dele}) - {ator.pessoa_id}
        for p in outros:
            avisos.avisar(con, ator, p, "perdido", prazo_id)
        dito = " Fica no fechamento de hoje."  # quem trabalha só não tem a quem avisar
        return dito + (" Os outros sócios e o responsável foram avisados." if outros else "")
    if situacao == "reaberto":
        if quem := campos.get("dispensado_por"):
            avisos.avisar(con, ator, quem, "reaberto", prazo_id)
        return ""
    if not falta_ok:
        return ""
    for p in {dele} | avisos.quem_controla(con, ator, prazo_id, todos=False):
        avisos.avisar(con, ator, p, "dispensou", prazo_id)
    nome = pessoas.nomes(con)[dele]
    return f" Avisei {nome}: continua na lista dessa pessoa até ela dizer que está certo."


def _conferir_dispensa(con, ator: Ator, linha, campos: dict, certo: bool, motivo: str) -> dict:
    controla = ator.papel in ("socio", "controladoria")
    if ator.pessoa_id == campos["dispensado_por"]:
        raise SemPermissao(
            "Quem dispensou não confirma a própria dispensa.",
            "Quem confirma é o responsável, a controladoria ou outro sócio.",
            regra="R-392",
        )
    if not controla and ator.pessoa_id != campos["responsavel"]:
        raise SemPermissao(
            "Quem confirma é o responsável, a controladoria ou um sócio.", regra="R-392"
        )
    if not certo:
        _encerrar_em(con, ator, linha, campos, "reaberto", "cadastrado", motivo)
        return {
            "id": linha["id"],
            "situacao": "cadastrado",
            "mensagem": f"{linha['titulo']} voltou a correr, com possível fatal em "
            f"{_br(campos['data_fatal'])}. Quem tinha dispensado foi avisado.",
        }
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        {"dispensado_por": None},
        liberar=("dispensado_por",),
        acao="confirmou a dispensa",
        conferir_papel=False,
    )
    return {"id": linha["id"], "situacao": "dispensado", "mensagem": "Dispensa confirmada."}


# ---------------------------------------------------------------- a página do trabalho


def ficha(banco: Path, ator: Ator, nota_id: str) -> dict[str, Any]:
    """O que a tela do trabalho mostra: em que pé está, versões e arquivos do caso."""
    with db.leitura(banco) as con:
        linha, campos = abrir_trabalho(con, ator, nota_id)
        quem = pessoas.nomes(con)
        entregas = [
            {
                **x,
                "de": quem.get(e["dono_id"], ""),
                "meu": e["dono_id"] == ator.pessoa_id,
                "protocolado_em": e["campos"].get("protocolado_em"),
            }
            for e in entregas_de(con, ator, nota_id)
            for x in _arquivos([e])
        ]
        clausula, p = clausula_visivel(ator)
        do_caso = con.execute(
            f"SELECT n.id, n.titulo, n.campos_json, n.corpo_md != '' AS escrito FROM nota n "
            f"WHERE n.tipo = 'documento' "
            f"AND n.caso_id = :caso AND {clausula} "
            f"AND coalesce(json_extract(n.campos_json, '$.trabalho'), '') != :t "
            f"AND json_extract(n.campos_json, '$.situacao') NOT IN ('falta', 'dispensado') "
            f"ORDER BY n.rowid DESC LIMIT 30",
            {**p, "caso": linha["caso_id"], "t": nota_id},
        ).fetchall()
        caso = con.execute("SELECT titulo FROM nota WHERE id = ?", (linha["caso_id"],)).fetchone()
        processo = con.execute(
            "SELECT json_extract(campos_json, '$.numero') AS n FROM nota WHERE id = ?",
            (campos.get("processo"),),
        ).fetchone()
        nota = {"id": nota_id, "tipo": linha["tipo"], "campos": campos}
        return {
            "id": nota_id,
            "tipo": linha["tipo"],
            "titulo": sem_prefixo(linha),
            "detalhes": linha["corpo_md"],
            "de_fora": "(enviado por" in linha["origem"],
            "caso": caso["titulo"] if caso else None,
            "caso_id": linha["caso_id"],
            "lados": etiquetas.dos_casos(con, ator, [linha["caso_id"] or ""]).get(linha["caso_id"]),
            "processo": processo["n"] if processo else None,
            "encerrado": campos["situacao"] in ENCERRADO[linha["tipo"]],
            "pode_sair": campos.get(EXECUTOR[linha["tipo"]]) == ator.pessoa_id
            and not caderno.sigilosa(con, linha),
            "situacao": campos["situacao"],
            "fatal": campos.get("data_fatal"),
            "ate": ate(campos),
            "passo": passo(con, ator, nota)["passo"],
            "origem": _origem(con, ator, nota_id),
            "entregas": entregas,
            "minuta": campos.get("minuta"),
            "pasta": pasta_de(con, ator, linha["caso_id"], _cliente_de(con, linha, campos)),
            "arquivos": _arquivos(
                [{**dict(x), "campos": json.loads(x["campos_json"])} for x in do_caso]
            ),
        }


def assumir(banco: Path, ator: Ator, trabalho_id: str) -> dict[str, Any]:
    """A versão devolvida pertence à mesma transação que iniciou o trabalho."""
    with db.transacao(banco) as con:
        resultado, caso = _pegar_trabalho(con, ator, trabalho_id, "")
    resultado["contexto"] = contexto.contexto(banco, ator, caso) if caso else None
    return resultado


def entregar_minuta(
    banco: Path,
    ator: Ator,
    trabalho_id: str,
    versao: int,
    tentativa: str,
    modelo_peca: Path | None,
    texto: str = "",
    link: str = "",
    nome: str = "",
    recado: str = "",
    revisor: str | None = None,
) -> dict[str, Any]:
    """Uma entrega para revisão por versão. Revalidar acesso até para repetir o recibo."""
    d = _Pedido(False, texto.strip(), link.strip(), nome, recado, revisor, "", False)
    _exigir_conteudo(d)
    if not (d.texto or d.link):
        raise Invalido("Envie o texto da minuta ou o link do arquivo.")
    chave = hashlib.sha256(tentativa.encode()).hexdigest()
    conteudo = hashlib.sha256(json.dumps(d).encode()).hexdigest()
    exigir_escrita(ator, "documento")

    def conferir(con):
        linha, campos = abrir_trabalho(con, ator, trabalho_id)
        if campos.get(EXECUTOR[linha["tipo"]]) != ator.pessoa_id:
            raise SemPermissao("Somente o responsável pode enviar esta minuta.")
        anterior = con.execute(
            "SELECT * FROM recibo_minuta WHERE pessoa_id=? AND tentativa=?",
            (ator.pessoa_id, chave),
        ).fetchone()
        if anterior:
            if (anterior["trabalho"], anterior["versao"], anterior["conteudo"]) != (
                trabalho_id,
                versao,
                conteudo,
            ):
                raise Conflito("A chave desta tentativa já foi usada com outros dados.")
            nota_visivel(con, ator, anterior["documento"])
            return linha, anterior["documento"]
        if (
            linha["versao"] != versao
            or con.execute(
                "SELECT 1 FROM recibo_minuta WHERE trabalho=? AND versao=?", (trabalho_id, versao)
            ).fetchone()
        ):
            raise Conflito("O trabalho mudou. Consulte a fila e confira a entrega.")
        if campos["situacao"] not in ("fazendo", "em_elaboracao", "aguardando") or (
            campos["situacao"] == "aguardando" and ator.papel != "agente"
        ):
            raise Conflito("Assuma o trabalho e verifique se está em elaboração.")
        if not _escolher_revisor(con, ator, linha, campos, revisor):
            raise Invalido("Informe uma pessoa para conferir a minuta.")
        return linha, None

    def recibo(documento):
        return {"id": documento, "trabalho": trabalho_id, "versao_recebida": versao}

    with db.leitura(banco) as con:
        alvo, anterior = conferir(con)
        if anterior:
            return recibo(anterior)
        peca = _resolver_peca(con, ator, alvo, d)
    arquivo, corpo = _arquivo_da_entrega(d, peca, modelo_peca)
    with db.transacao(banco) as con:
        _, anterior = conferir(con)
        if anterior:
            return recibo(anterior)
        feito = _gravar_entrega(con, ator, d, peca, arquivo, corpo)
        con.execute(
            "INSERT INTO recibo_minuta (pessoa_id,tentativa,trabalho,versao,conteudo,documento) "
            "VALUES (?,?,?,?,?,?)",
            (ator.pessoa_id, chave, trabalho_id, versao, conteudo, feito["id"]),
        )
        return recibo(feito["id"])
