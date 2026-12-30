"""Agenda: listar o dia e a semana, remarcar, reorganizar e transferir compromissos.

A agenda tem dono (R-30). O dono, os sócios, a controladoria e a secretaria reorganizam e
transferem (R-96). Reorganizar não cancela nem edita: muda o dia, a ordem (os horários do dia
trocam de dono) ou a pessoa. Toda mudança vira evento ("remarcou", "transferiu").
"""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from prumo import caderno, contagem, cuidados, db, pessoas, propositura
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.caderno import AGENDA_DE_OUTROS, nota_visivel
from prumo.erros import Invalido, SemPermissao
from prumo.relogio import DIAS, data_hora, hoje

DIAS_CURTOS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
RECEBEM_TRANSFERENCIA = ("socio", "advogado")
ROTULO_TIPO = {
    "audiencia": "audiência",
    "reuniao": "reunião",
    "pericia": "perícia",
    "atendimento": "atendimento",
    "outro": "outro",
}


def rotulo_do_tipo(tipo: str | None) -> str:
    tipo = tipo or "outro"
    return ROTULO_TIPO.get(tipo) or tipo[:1].lower() + tipo[1:]  # o que a casa acrescentou


def inicio_da_semana(d: date | None = None) -> date:
    d = d or hoje()
    return d - timedelta(days=d.weekday())


def primeiro_dia() -> date:
    """Onde a agenda abre: na segunda desta semana. No fim de semana, em hoje: a que acabou não
    serve a ninguém, e o plantão de hoje continua à vista (R-407)."""
    return hoje() if hoje().weekday() >= 5 else inicio_da_semana()


ENCERRADOS_PRAZO = ("cumprido", "dispensado", "perdido")


def rotulo_dia(d: date) -> str:
    return f"{DIAS[d.weekday()]}, {d.day:02d}/{d.month:02d}"


def iniciais(nome: str) -> str:
    partes = [p for p in nome.split() if p[:1].isalpha()]
    return (partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")).upper() if partes else "?"


def pode_mover(ator: Ator, dono: str | None) -> bool:
    return ator.escopo == "total" and (dono == ator.pessoa_id or ator.papel in AGENDA_DE_OUTROS)


def texto_para_copiar(item: dict[str, Any]) -> str:
    d = date.fromisoformat(item["data"])
    linhas = [
        f"{DIAS_CURTOS[d.weekday()]} {d.day:02d}/{d.month:02d} às {item['hora']} — {item['o_que']}"
    ]
    if item.get("processo"):
        linhas.append(f"Processo {item['processo']}")
    if item.get("caso"):
        linhas.append(f"Caso: {item['caso']}")
    if item.get("local"):
        linhas.append(f"Local: {item['local']}")
    linhas.append(f"Responsável: {item['dono_nome']}")
    return "\n".join(linhas)


def _dono_filtro(con: sqlite3.Connection, ator: Ator, pessoa: str | None) -> str | None:
    """None = escritório inteiro; senão, o id da pessoa."""
    if pessoa in (None, "", "eu"):
        return ator.pessoa_id
    if pessoa in ("escritorio", "todos"):
        return None
    return pessoas.resolver(con, pessoa, ator.pessoa_id)


MAX_DIAS = 92  # um trimestre


def listar(
    banco: Path,
    ator: Ator,
    pessoa: str | None = None,
    inicio: str | None = None,
    dias: int = 7,
) -> dict[str, Any]:
    dias = max(1, min(int(dias), MAX_DIAS))
    primeiro = date.fromisoformat(inicio) if inicio else hoje()
    ultimo = primeiro + timedelta(days=dias - 1)
    clausula, params = clausula_visivel(ator)
    with db.leitura(banco) as con:
        dono = _dono_filtro(con, ator, pessoa)
        nomes = pessoas.nomes(con)
        equipe = pessoas.listar(con)
        filtro_dono = "AND json_extract(n.campos_json, '$.dono') = :dono" if dono else ""
        comps = con.execute(
            f"SELECT n.id, n.versao, n.campos_json, n.caso_id, c.titulo AS caso_titulo, "
            f"p.titulo AS processo_numero FROM nota n "
            f"LEFT JOIN nota c ON c.id = n.caso_id "
            f"LEFT JOIN nota p ON p.id = json_extract(n.campos_json, '$.processo') "
            f"WHERE n.tipo = 'compromisso' AND {clausula} {filtro_dono} "
            f"AND substr(json_extract(n.campos_json, '$.quando'), 1, 10) BETWEEN :ini AND :fim "
            f"ORDER BY json_extract(n.campos_json, '$.quando')",
            {**params, "dono": dono, "ini": primeiro.isoformat(), "fim": ultimo.isoformat()},
        ).fetchall()
        ocupados = _ocupados(con, ator, clausula, params, dono, primeiro, ultimo)
        filtro_resp = "AND json_extract(n.campos_json, '$.responsavel') = :dono" if dono else ""
        prazos = con.execute(
            f"SELECT n.id, n.titulo, n.campos_json, n.caso_id, p.titulo AS processo_numero "
            f"FROM nota n LEFT JOIN nota p ON p.id = json_extract(n.campos_json, '$.processo') "
            f"WHERE n.tipo = 'prazo' AND {clausula} {filtro_resp} "
            f"AND json_extract(n.campos_json, '$.situacao') NOT IN {ENCERRADOS_PRAZO} "
            f"AND (json_extract(n.campos_json, '$.data_fatal') BETWEEN :ini AND :fim "
            f"  OR json_extract(n.campos_json, '$.data_interna') BETWEEN :ini AND :fim "
            f"  OR json_extract(n.campos_json, '$.data_inicial') BETWEEN :ini AND :fim)",
            {**params, "dono": dono, "ini": primeiro.isoformat(), "fim": ultimo.isoformat()},
        ).fetchall()
        filtro_fora = "AND json_extract(n.campos_json, '$.pessoa') = :dono" if dono else ""
        fora = con.execute(
            f"SELECT n.campos_json FROM nota n WHERE n.tipo = 'ausencia' AND {clausula} "
            f"{filtro_fora} AND json_extract(n.campos_json, '$.inicio') <= :fim "
            f"AND json_extract(n.campos_json, '$.fim') >= :ini",
            {**params, "dono": dono, "ini": primeiro.isoformat(), "fim": ultimo.isoformat()},
        ).fetchall()

        datas_do_caso = outras_datas(con, ator, dono, primeiro.isoformat(), ultimo.isoformat())
        datas_do_caso += _sem_destino(con, ator, dono, primeiro.isoformat(), ultimo.isoformat())
        clientes = {
            x["id"]: caderno.cliente_do_caso(con, ator, x["caso_id"]) or _do_caso(con, x)
            for x in prazos
        }
        seguinte = None
        if not (comps or prazos or datas_do_caso):  # semana vazia: para onde ir
            seguinte = con.execute(
                "SELECT substr(json_extract(n.campos_json, '$.quando'), 1, 10) AS data, "
                f"n.titulo, n.id FROM nota n WHERE n.tipo = 'compromisso' AND {clausula} "
                f"{filtro_dono} AND data > :fim UNION ALL "
                "SELECT json_extract(n.campos_json, '$.data_fatal') AS data, n.titulo, n.id "
                f"FROM nota n WHERE n.tipo = 'prazo' AND {clausula} {filtro_resp} AND data > :fim "
                f"AND json_extract(n.campos_json, '$.situacao') NOT IN {ENCERRADOS_PRAZO} "
                "ORDER BY data LIMIT 1",
                {**params, "dono": dono, "fim": ultimo.isoformat()},
            ).fetchone()

    grade: dict[str, dict[str, Any]] = {}
    for i in range(dias):
        d = primeiro + timedelta(days=i)
        grade[d.isoformat()] = {
            "data": d.isoformat(),
            "rotulo": rotulo_dia(d),
            "fim_de_semana": d.weekday() >= 5,
            "hoje": d == hoje(),
            "compromissos": [],
            "prazos": [],
            "ausencias": [],
            "marco": contagem.voltam_a_correr(d),
        }
    for linha in fora:
        c = json.loads(linha["campos_json"])
        cobre = nomes.get(c.get("cobre"))
        texto = f"{nomes.get(c['pessoa'])} fora" + (f" · {cobre} cobre" if cobre else "")
        for dia, celula in grade.items():
            if c["inicio"] <= dia <= c["fim"]:
                celula["ausencias"].append({"texto": texto, "coberta": bool(cobre)})
    for linha in comps:
        c = json.loads(linha["campos_json"])
        data, hora = c["quando"][:10], c["quando"][11:16]
        dono_id = c.get("dono")
        item = {
            "id": linha["id"],
            "versao": linha["versao"],
            "o_que": c.get("o_que"),
            "data": data,
            "hora": hora or "00:00",
            "duracao_min": c.get("duracao_min"),
            "tipo": c.get("tipo") or "outro",
            "tipo_rotulo": rotulo_do_tipo(c.get("tipo")),
            "local": c.get("local"),
            "dono": dono_id,
            "dono_nome": nomes.get(dono_id, dono_id),
            "dono_iniciais": iniciais(nomes.get(dono_id, "?")),
            "caso": linha["caso_titulo"],
            "processo": linha["processo_numero"],
            "pode_mover": pode_mover(ator, dono_id),
        }
        item["texto"] = texto_para_copiar(item)
        d = date.fromisoformat(data)
        item["resumo"] = " · ".join(
            x
            for x in (
                f"{DIAS_CURTOS[d.weekday()]} {d.day:02d}/{d.month:02d} às {item['hora']}",
                item["local"],
                item["caso"],
                item["dono_nome"],
            )
            if x
        )
        grade[data]["compromissos"].append(item)
    for item in ocupados:
        grade[item["data"]]["compromissos"].append(item)
    if ocupados:
        for celula in grade.values():
            celula["compromissos"].sort(key=lambda x: x["hora"])
    for linha in prazos:
        c = json.loads(linha["campos_json"])
        for campo, marca in _datas(c):
            data = c.get(campo)
            if data in grade:
                grade[data]["prazos"].append(
                    {
                        "id": linha["id"],
                        "o_que": c.get("descricao"),
                        "cliente": clientes[linha["id"]],
                        "marca": marca,
                        "processo": linha["processo_numero"],
                        "responsavel": nomes.get(c.get("responsavel"), ""),
                        "situacao": c.get("situacao"),
                    }
                )
    for x in datas_do_caso:
        grade[x["data"]]["prazos"].append(
            {
                **{k: x[k] for k in ("id", "o_que", "marca", "responsavel")},
                **{"cliente": "", "processo": None, "situacao": None},
            }
        )
    return {
        "inicio": primeiro.isoformat(),
        "fim": ultimo.isoformat(),
        "dono": dono,
        "dono_nome": nomes.get(dono, "Escritório") if dono else "Escritório",
        "dias": list(grade.values()),
        "seguinte": dict(seguinte) if seguinte else None,
        "equipe": [p for p in equipe if p["papel"] in RECEBEM_TRANSFERENCIA],
    }


def _do_caso(con: sqlite3.Connection, linha: sqlite3.Row) -> str:
    x = con.execute("SELECT titulo FROM nota WHERE id = ?", (linha["caso_id"],)).fetchone()
    return x["titulo"] if x else ""


def outras_datas(
    con: sqlite3.Connection, ator: Ator, dono: str | None, ini: str, fim: str
) -> list[dict[str, Any]]:
    """O que não é prazo de processo e custa caro perder: até quando propor a ação (R-320)."""
    return propositura.na_agenda(con, ator, dono, ini, fim)


def _sem_destino(
    con: sqlite3.Connection, ator: Ator, dono: str | None, ini: str, fim: str
) -> list[dict[str, Any]]:
    """A publicação que ninguém tratou, no dia em que o prazo dela pode vencer (R-463)."""
    from prumo import chegou  # chegou também usa o que a agenda usa

    if ator.papel == "agente":
        return []
    return [
        {
            "id": x["id"],
            "o_que": f"{x['titulo']}, {x['caso'] or 'sem caso'}",
            "marca": "publicacao",
            "responsavel": x["responsavel_nome"],
            "data": x["provavel"],
        }
        for x in chegou.pendentes(con, ator)
        if ini <= x["provavel"] <= fim
        and (not dono or x["responsavel"] == dono or (dono == ator.pessoa_id and x["meu"]))
    ]


def _datas(c: dict[str, Any]) -> list[tuple[str, str]]:
    """As datas do prazo que aparecem: a fatal sempre, e as que a pessoa escolheu usar (R-205)."""
    datas = [("data_fatal", "fatal")]
    if c.get("trabalhar_com") != "fatal":
        datas.append(("data_interna", "interna"))
    if c.get("trabalhar_com") == "inicial":
        datas.append(("data_inicial", "inicial"))
    return datas


def _ocupados(
    con: sqlite3.Connection,
    ator: Ator,
    clausula: str,
    params: dict[str, str],
    dono: str | None,
    primeiro: date,
    ultimo: date,
) -> list[dict[str, Any]]:
    """Horário tomado por caso que a pessoa não acompanha: só o quando e o quem (R-193).

    Sem isto, ela marcaria em cima. O que é privado ou sigiloso não aparece nem assim."""
    if not pessoas.so_os_seus(con, ator):
        return []
    nomes = pessoas.nomes(con)
    itens = []
    for x in con.execute(
        "SELECT n.campos_json FROM nota n LEFT JOIN nota c ON c.id = n.caso_id "
        "WHERE n.tipo = 'compromisso' AND n.arquivada = 0 AND n.visibilidade = 'escritorio' "
        "AND coalesce(c.sigiloso, 0) = 0 AND coalesce(c.visibilidade, 'escritorio') = 'escritorio' "
        "AND (:dono IS NULL OR json_extract(n.campos_json, '$.dono') = :dono) "
        "AND substr(json_extract(n.campos_json, '$.quando'), 1, 10) BETWEEN :ini AND :fim "
        f"AND NOT coalesce({clausula}, 0)",
        {**params, "dono": dono, "ini": primeiro.isoformat(), "fim": ultimo.isoformat()},
    ):
        c = json.loads(x["campos_json"])
        data, hora = c["quando"][:10], c["quando"][11:16]
        nome = nomes.get(c.get("dono"), "?")
        itens.append(
            {
                "ocupado": True,
                "o_que": "Ocupado",
                "data": data,
                "hora": hora or "00:00",
                "duracao_min": c.get("duracao_min"),
                "dono": c.get("dono"),
                "dono_nome": nome,
                "dono_iniciais": iniciais(nome),
            }
        )
    return itens


def _mover_em(
    con: sqlite3.Connection,
    ator: Ator,
    compromisso_id: str,
    quando: str | None = None,
    dono: str | None = None,
    versao: int | None = None,
    ver_agenda: bool = True,
) -> dict[str, Any]:
    linha = nota_visivel(con, ator, compromisso_id)
    if linha["tipo"] != "compromisso":
        raise Invalido(f"{compromisso_id} não é um compromisso.")
    caderno.conferir_versao(linha, versao)
    campos = json.loads(linha["campos_json"])
    if not pode_mover(ator, campos.get("dono")):
        raise SemPermissao(
            "Só o dono da agenda, os sócios, a controladoria e a secretaria reorganizam este "
            "compromisso.",
            "Peça ao dono da agenda.",
            regra="R-30, R-96",
        )
    mudancas: dict[str, Any] = {}
    acao = "remarcou"
    if quando:
        try:
            mudancas["quando"] = data_hora(quando)
        except ValueError:
            raise Invalido(
                f"Não entendi a data “{quando}”.", "Use AAAA-MM-DDTHH:MM, ex.: 2027-03-09T14:30."
            ) from None
    if dono:
        novo = pessoas.resolver(con, dono, ator.pessoa_id)
        papel = con.execute("SELECT papel, nome FROM pessoa WHERE id = ?", (novo,)).fetchone()
        if papel["papel"] not in RECEBEM_TRANSFERENCIA:
            raise Invalido(
                f"{papel['nome']} é {papel['papel']}: compromissos se transferem para "
                "advogados ou sócios.",
                regra="R-96",
            )
        if linha["caso_id"] and not caderno.alcanca(con, ator, novo, linha["caso_id"]):
            raise SemPermissao(
                f"{papel['nome']} não tem acesso ao caso deste compromisso.",
                "Inclua a pessoa como participante do caso antes de transferir.",
                regra="R-40, R-95",
            )
        mudancas["dono"] = novo
        acao = "transferiu" if novo != campos.get("dono") else acao
    if not mudancas:
        raise Invalido("Diga o novo `quando` (AAAA-MM-DDTHH:MM) ou o novo `dono`.")
    r = caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        mudancas,
        liberar=("quando", "dono"),
        acao=acao,
        ver_agenda=ver_agenda,
    )
    # para a tela oferecer "Desfazer"
    return {**r, "antes": {"id": linha["id"], "quando": campos["quando"]}}


def mover(
    banco: Path,
    ator: Ator,
    compromisso_id: str,
    quando: str | None = None,
    dono: str | None = None,
    versao: int | None = None,
) -> dict[str, Any]:
    """Remarca (novo `quando`) e/ou transfere (novo `dono`) um compromisso."""
    exigir_decisao(ator)
    with db.transacao(banco) as con:
        return _mover_em(con, ator, compromisso_id, quando, dono, versao)


def atualizar_em(
    con: sqlite3.Connection,
    ator: Ator,
    compromisso_id: str,
    versao: int | None,
    campos: dict[str, Any] | None = None,
    **textos: str | None,
) -> dict[str, Any]:
    """Muda o compromisso. Dia, hora e dono seguem a regra da agenda (R-96); o resto, a da nota."""
    atuais = json.loads(nota_visivel(con, ator, compromisso_id)["campos_json"])
    campos = dict(campos or {})
    mover = {
        c: campos.pop(c) for c in ("quando", "dono") if campos.get(c) and campos[c] != atuais.get(c)
    }
    r: dict[str, Any] = {}
    if campos or any(t is not None for t in textos.values()):
        # antes de transferir: se o caso também muda, quem recebe precisa alcançar o caso novo
        r = caderno.atualizar_em(con, ator, compromisso_id, versao, campos, **textos)
        versao = r.get("versao", versao)
    if mover:
        antes = r
        r = _mover_em(con, ator, compromisso_id, **mover, versao=versao)
        r["mudou"] = sorted({*antes.get("mudou", []), *r["mudou"]})
        if alertas := [*antes.get("alertas", []), *r.get("alertas", [])]:
            r["alertas"] = alertas
    return r


def reorganizar(banco: Path, ator: Ator, data: str, ordem: list[str]) -> dict[str, Any]:
    """Arrastar e soltar: `ordem` é a lista final dos compromissos no dia `data`.

    Quem veio de outro dia chega no mesmo horário. Depois, os horários do dia são redistribuídos
    na nova ordem (o conjunto de horários não muda; muda quem fica em cada um).
    """
    exigir_decisao(ator)
    date.fromisoformat(data)
    mudados: list[dict[str, Any]] = []
    vieram: list[str] = []
    antes: dict[str, str] = {}
    with db.transacao(banco) as con:
        horas: dict[str, str] = {}
        for cid in ordem:
            linha = nota_visivel(con, ator, cid)
            quando = json.loads(linha["campos_json"]).get("quando", "")
            dia, _, hora = quando.partition("T")
            horas[cid] = hora[:5] or "09:00"
            antes[cid] = quando
            if dia != data:
                mudados.append(_mover_em(con, ator, cid, f"{data}T{horas[cid]}", ver_agenda=False))
                vieram.append(cid)
        horarios = sorted(horas.values())
        for cid, hora in zip(ordem, horarios, strict=True):
            if horas[cid] != hora:
                mudados.append(_mover_em(con, ator, cid, f"{data}T{hora}", ver_agenda=False))
        alertas = []
        for cid in vieram:  # só agora cada um está no seu lugar
            campos = json.loads(nota_visivel(con, ator, cid)["campos_json"])
            alertas += cuidados.da_agenda(con, ator, campos, cid)
    return {
        "data": data,
        "mudados": [m["id"] for m in mudados],
        **({"alertas": list(dict.fromkeys(alertas))} if alertas else {}),
        "antes": [{"id": c, "quando": antes[c]} for c in dict.fromkeys(m["id"] for m in mudados)],
        "mensagem": "Agenda reorganizada." if mudados else "Nada mudou.",
    }
