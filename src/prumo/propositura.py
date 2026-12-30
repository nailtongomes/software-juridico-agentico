"""O caso antes do processo: até quando propor e o que falta para distribuir (R-320 a R-322).

A data é do advogado: o Prumo não calcula prescrição, porque ela para, volta e muda com o pedido.
Guarda a data e o porquê, mostra na agenda e lembra, até o processo ser registrado.
"""

import json
import sqlite3
from datetime import date
from typing import Any

from prumo import caderno, contagem, pessoas
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Invalido
from prumo.pessoas import normalizar
from prumo.relogio import dizer_dia, hoje

TODO_DIA = 60  # faltando até isto, lembra todo dia
TODA_SEGUNDA = 180  # antes, uma vez por semana: todo dia, ninguém leria mais
DO_SOCIO = 30  # os sócios veem também a dos outros
ALERTAS = 5
ATE = "json_extract(n.campos_json, '$.propor_ate')"


def _br(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}"


def conferir(campos: dict[str, Any], antigos: dict[str, Any] | None) -> None:
    """Data de prescrição sem a conta não dá para conferir, e a errada custa a ação."""
    antes = antigos or {}
    nova = campos.get("propor_ate")
    if not nova or nova == antes.get("propor_ate"):
        return
    porque = campos.get("propor_porque")
    if not porque or (antes.get("propor_ate") and porque == antes.get("propor_porque")):
        raise Invalido(
            "Falta dizer como a data limite foi contada.",
            "Mande também `propor_porque`, com as palavras do advogado: de que dia, quanto tempo e "
            "por qual regra. Ex.: 2 anos do fim do contrato, em 10/03/2025 (CF, art. 7º, XXIX).",
            regra="R-320",
        )


def _datas(
    con: sqlite3.Connection, ator: Ator, onde: str = "1", params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    clausula, p = clausula_visivel(ator)
    quem = pessoas.nomes(con)
    r = []
    for x in con.execute(
        "SELECT n.id, n.titulo, n.campos_json, n.versao, n.atualizada_em, n.sigiloso FROM nota n "
        f"WHERE n.tipo = 'caso' AND {ATE} IS NOT NULL AND {clausula} "
        f"AND json_extract(n.campos_json, '$.situacao') != 'encerrado' AND {onde} ORDER BY {ATE}",
        {**p, **(params or {})},
    ):
        c = json.loads(x["campos_json"])
        r.append(
            {
                **{k: x[k] for k in ("id", "titulo", "versao", "atualizada_em", "sigiloso")},
                "data": c["propor_ate"],
                "porque": c.get("propor_porque", ""),
                "responsavel": c["responsavel"],
                "controlador": c.get("controlador"),
                "quem": quem.get(c["responsavel"], ""),
            }
        )
    return r


def na_agenda(
    con: sqlite3.Connection, ator: Ator, dono: str | None, ini: str, fim: str
) -> list[dict[str, Any]]:
    """As datas do período, na agenda de quem responde pelo caso."""
    do_dono = "AND json_extract(n.campos_json, '$.responsavel') = :dono" if dono else ""
    onde = f"{ATE} BETWEEN :ini AND :fim {do_dono}"
    return [
        {**x, "marca": "propor", "o_que": x["titulo"], "responsavel": x["quem"]}
        for x in _datas(con, ator, onde, {"ini": ini, "fim": fim, "dono": dono})
    ]


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Do caso que é seu, ou que controla; os sócios, de todos, quando está perto (R-320)."""
    if ator.papel == "agente":
        return []
    r = []
    for x in _datas(con, ator):
        faltam = (date.fromisoformat(x["data"]) - hoje()).days
        meu = ator.pessoa_id in (x["responsavel"], x["controlador"])
        perto = faltam <= TODO_DIA or (faltam <= TODA_SEGUNDA and hoje().weekday() == 0)
        if not (perto if meu else ator.papel == "socio" and faltam <= DO_SOCIO):
            continue
        de_quem = "" if ator.pessoa_id == x["responsavel"] else f", com {x['quem']}"
        verbo = "Passou" if faltam < 0 else "Vence"
        r.append(
            f"**Data limite para propor a ação.** {verbo} {dizer_dia(x['data'])} "
            f"({_br(x['data'])}): {x['titulo']}{de_quem}. Conta: {x['porque'].rstrip('.')}. "
            f"Já distribuiu? `registrar` o processo neste caso ({x['id']})."
        )
    return r[:ALERTAS] + ([f"E mais {len(r) - ALERTAS} datas limite."] if len(r) > ALERTAS else [])


def distribuiu(
    con: sqlite3.Connection, ator: Ator, caso_id: str | None, processo: dict[str, Any]
) -> list[str]:
    """O processo existe: a data limite sai da agenda, dizendo que saiu. Na dúvida, fica (R-321)."""
    linha = con.execute("SELECT campos_json FROM nota WHERE id = ?", (caso_id,)).fetchone()
    ate = json.loads(linha["campos_json"]).get("propor_ate") if linha else None
    if not ate:
        return []
    porque = ""
    if processo.get("processo_pai"):
        porque = "este é desdobramento de outro processo"
    elif not contagem.tribunal_do(processo["numero"]):
        porque = "o número não é de processo judicial, e pedido administrativo nem sempre basta"
    elif ator.sozinha:
        porque = "quem registrou foi uma IA que trabalha sozinha"
    if porque:
        return [
            f"A data limite para propor ({_br(ate)}) continua na agenda, porque {porque}. Se a "
            f"ação já foi proposta, tire `propor_ate` do caso ({caso_id})."
        ]
    caderno.regravar(con, ator, caso_id, {"propor_ate": None}, "distribuiu")
    r = [
        f"A data limite para propor ({_br(ate)}) saiu da agenda: o processo está registrado. Ainda "
        "falta outra ação neste caso? Ponha `propor_ate` de novo."
    ]
    if (dia := processo.get("ajuizado_em") or "") > ate:
        r.insert(
            0,
            f"**Atenção:** o ajuizamento ({_br(dia)}) é depois da data limite anotada "
            f"({_br(ate)}). Mostre isto agora ao advogado do caso.",
        )
    return r


def _tem_processo(con: sqlite3.Connection, caso_id: str) -> bool:
    achou = "SELECT 1 FROM nota WHERE caso_id = ? AND tipo = 'processo' AND arquivada = 0"
    return con.execute(achou, (caso_id,)).fetchone() is not None


def falta_numero(con: sqlite3.Connection, caso_id: str | None, texto: str) -> list[str]:
    """Protocolou e o caso não tem processo: sem o número, nenhuma publicação chega (R-321)."""
    if not caso_id or _tem_processo(con, caso_id):
        return []
    achado = contagem.CNJ.search(texto)
    numero = f"o processo {achado[0]}" if achado else "o processo, com o número do comprovante"
    return [
        f"Este caso ainda não tem processo. Se foi a distribuição, `registrar` {numero}, neste "
        f"caso ({caso_id}): sem ele, nenhuma publicação chega aqui."
    ]


def antes_de_propor(con: sqlite3.Connection, ator: Ator, caso_id: str) -> dict[str, Any] | None:
    """O que já há e o que falta num caso sem processo (R-322). Com processo, nada."""
    if _tem_processo(con, caso_id):
        return None
    caso = json.loads(caderno.nota_visivel(con, ator, caso_id)["campos_json"])
    if caso.get("situacao") == "encerrado":
        return None
    clausula, p = clausula_visivel(ator)
    documentos = [
        json.loads(x["campos_json"])
        for x in con.execute(
            f"SELECT n.campos_json FROM nota n WHERE n.tipo = 'documento' AND {clausula} "
            "AND (n.caso_id = :caso OR (n.caso_id IS NULL "
            "AND json_extract(n.campos_json, '$.cliente') = :cliente))",
            {**p, "caso": caso_id, "cliente": caso.get("cliente")},
        )
    ]

    def como_esta(palavra: str) -> str | None:
        tem = [d["situacao"] for d in documentos if palavra in normalizar(d["arquivo"])]
        return next((s for s in ("conferido", "recebido", "falta") if s in tem), None)

    return {
        "contrato": como_esta("honorarios"),
        "procuracao": como_esta("procuracao"),
        "faltam": sum(d["situacao"] == "falta" for d in documentos),
        "polo": caso.get("polo"),
        "propor_ate": caso.get("propor_ate"),
        "porque": caso.get("propor_porque"),
    }


def procuracao_e_contrato(con: sqlite3.Connection, ator: Ator, caso_id: str) -> list[str]:
    """Ao cadastrar um caso: a tarefa de mandar os dois ao cliente, com os que servem de base
    (R-449). O arquivo mora no Drive; aqui fica quem manda, até quando e os links."""
    caso = json.loads(caderno.nota_visivel(con, ator, caso_id)["campos_json"])
    if pessoas.e_da_equipe(con, caderno.nota_visivel(con, ator, caso["cliente"])["titulo"]):
        return []  # causa própria: o advogado não manda procuração a si mesmo (R-497)
    clausula, p = clausula_visivel(ator)
    base = []
    for x in con.execute(
        f"SELECT n.titulo, n.campos_json FROM nota n WHERE {clausula} AND ("
        "(n.tipo = 'documento' AND json_extract(n.campos_json, '$.cliente') = :cliente) OR "
        "(n.tipo = 'conhecimento' AND json_extract(n.campos_json, '$.categoria') = 'modelo')) "
        "AND json_extract(n.campos_json, '$.link') IS NOT NULL ORDER BY n.tipo DESC, n.rowid DESC",
        {**p, "cliente": caso.get("cliente")},
    ):
        titulo = normalizar(x["titulo"])
        if "procuracao" in titulo or "honorarios" in titulo:
            base.append(f"{x['titulo']}: {json.loads(x['campos_json'])['link']}")
    anteriores = f" Anteriores e modelos: {'; '.join(base[:4])}." if base else ""
    return [
        "Procuração e contrato já foram? Se não, ofereça `registrar` o prazo interno “Enviar "
        "procuração e "
        f"contrato”, com quem manda e até quando.{anteriores}"
    ]
