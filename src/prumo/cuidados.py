"""O que não se proíbe, mas não passa calado: data sem expediente, agenda em choque e prazo mexido
depois de vencer (R-346 a R-348).

A advocacia tem exceção para tudo: audiência no sábado, plantão, prazo penal no recesso. Por isso
nada aqui recusa. O alerta volta a quem gravou e fica no histórico da nota, em `antes_json`, com o
nome começando por `_`: não é campo, é o que se sabia na hora.
"""

import json
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

from prumo import contagem, pessoas
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Invalido
from prumo.relogio import hoje, local

SEM_DURACAO = 60  # minutos, quando ninguém disse quanto o compromisso demora
ENCERRADO = ("cumprido", "dispensado", "perdido")
# campo → como se diz. O andamento do trabalho (minuta, conferência) não é mexer no prazo
VIGIADOS = {
    "data_fatal": "data fatal",
    "descricao": "o que é",
    "processo": "processo",
    "responsavel": "responsável",
    "situacao": "situação",
}


def _br(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}"


# ---------------------------------------------------------------- datas (R-346)


def sem_expediente(d: date, feriados: list[contagem.Feriado], recesso: bool = True) -> str:
    """Por que o fórum não abre neste dia. Vazio: abre."""
    motivos = []
    if nome := contagem.feriado_em(d, feriados):
        motivos.append(f"feriado ({nome})")
    elif d.weekday() >= 5:
        motivos.append("fim de semana")
    if recesso and contagem.no_recesso(d):
        motivos.append("recesso, de 20/12 a 20/01")
    return " e ".join(motivos)


def _seguinte(d: date, feriados: list[contagem.Feriado]) -> date:
    while sem_expediente(d, feriados):
        d += timedelta(days=1)
    return d


def recusar_passado(tipo: str, campos: dict[str, Any]) -> None:
    """Prazo que já nasce vencido é erro de digitação ou histórico, e histórico entra pela
    importação, que lista os vencidos um a um (R-580). O que veio de publicação não passa aqui."""
    campo = {"prazo": "data_fatal", "tarefa": "ate_quando"}.get(tipo)
    dita = str(campos.get(campo) or "")[:10] if campo else ""
    if dita and dita < hoje().isoformat() and not campos.get("publicacao"):
        raise Invalido(
            f"Esta data já passou: {contagem.dizer(dita)}. Confira o dia e o ano.",
            "Prazo antigo só entra por `importar`.",
            regra="R-580",
        )


def ja_passou(campos: dict[str, Any]) -> list[str]:
    """Publicação lida tarde ou data corrigida: grava, porque esconder seria pior, e diz alto."""
    if campos["data_fatal"] >= hoje().isoformat():
        return []
    return [
        f"A data fatal já passou: {contagem.dizer(campos['data_fatal'])}. Abra este prazo agora e "
        "veja com o advogado o que ainda cabe."
    ]


def da_data(con: sqlite3.Connection, campos: dict[str, Any], quais: tuple[str, ...]) -> list[str]:
    """`quais`: as datas do prazo que alguém escreveu. A que o Prumo contou já cai em dia útil."""
    processo = con.execute(
        "SELECT campos_json FROM nota WHERE id = ?", (campos.get("processo"),)
    ).fetchone()
    feriados = contagem.feriados_de(con, json.loads(processo["campos_json"]) if processo else None)
    ditos = []
    fatal = date.fromisoformat(campos["data_fatal"])
    motivo = sem_expediente(fatal, feriados)
    if "data_fatal" in quais and motivo and fatal >= hoje():
        dito = (
            f"A data fatal, {contagem.dizer(campos['data_fatal'])}, cai em dia sem expediente: "
            f"{motivo}. O próximo dia útil é {_seguinte(fatal, feriados):%d/%m/%Y}. Gravei como "
            "veio: confirme com a pessoa."
        )
        if contagem.no_recesso(fatal):
            dito += " Prazo que não para no recesso, como o penal, pode estar certo."
        ditos.append(dito)
    if "data_interna" in quais and (dela := campos.get("data_interna")):
        d = date.fromisoformat(dela)
        # quem tem prazo correndo no recesso trabalha no recesso
        motivo = sem_expediente(d, feriados, recesso=not contagem.no_recesso(fatal))
        if motivo and hoje() <= d < fatal:
            ditos.append(
                f"A data de deixar pronto, {contagem.dizer(dela)}, cai em dia sem expediente: "
                f"{motivo}."
            )
    return ditos


def da_publicacao(con: sqlite3.Connection, saiu: str) -> list[str]:
    """O dia em que saiu no diário manda na conta inteira: um dia errado muda o prazo (R-411)."""
    motivo = sem_expediente(date.fromisoformat(saiu), contagem.feriados_de(con, None))
    if not motivo:
        return []
    return [
        f"O diário de {contagem.dizer(saiu)} é de dia sem expediente: {motivo}. O prazo é contado "
        "desse dia: confirme com a pessoa em que dia a publicação saiu."
    ]


# ---------------------------------------------------------------- agenda (R-347)


def da_agenda(
    con: sqlite3.Connection, ator: Ator, campos: dict[str, Any], menos: str = ""
) -> list[str]:
    """Dia sem expediente, outro compromisso na mesma hora ou ausência de quem vai. `menos`: o
    próprio compromisso, quando está mudando."""
    quando, dono = campos["quando"], campos["dono"]
    dia = date.fromisoformat(quando[:10])
    if dia < hoje():
        return []
    ditos = []
    # reunião no recesso é comum; audiência, não
    motivo = sem_expediente(
        dia, contagem.feriados_de(con, None), recesso=campos.get("tipo") == "audiencia"
    )
    if motivo:
        ditos.append(f"{contagem.dizer(quando[:10]).capitalize()}: {motivo}. Confirme o dia.")
    nome = pessoas.nomes(con).get(dono, "a pessoa")
    clausula, p = clausula_visivel(ator)
    p |= {"dono": dono, "dia": dia.isoformat(), "menos": menos}
    for x in con.execute(
        f"SELECT n.campos_json FROM nota n WHERE n.tipo = 'ausencia' AND {clausula} "
        "AND json_extract(n.campos_json, '$.pessoa') = :dono "
        "AND :dia BETWEEN json_extract(n.campos_json, '$.inicio') "
        "AND json_extract(n.campos_json, '$.fim')",
        p,
    ):
        c = json.loads(x["campos_json"])
        ditos.append(f"{nome} estará fora de {_br(c['inicio'])} a {_br(c['fim'])}.")
    if len(quando) > 10:
        ditos += _na_mesma_hora(con, clausula, p, campos, nome)
    return ditos


def _periodo(c: dict[str, Any]) -> tuple[datetime, datetime]:
    ini = datetime.fromisoformat(c["quando"][:16])
    return ini, ini + timedelta(minutes=c.get("duracao_min") or SEM_DURACAO)


def _na_mesma_hora(
    con: sqlite3.Connection, clausula: str, p: dict[str, Any], campos: dict[str, Any], nome: str
) -> list[str]:
    """O que a pessoa não pode ver aparece só como ocupado; privado e sigiloso, nem isso (R-193)."""
    ini, fim = _periodo(campos)
    ditos = []
    for x in con.execute(
        f"SELECT n.id, n.titulo, n.campos_json, coalesce({clausula}, 0) AS vejo "
        "FROM nota n LEFT JOIN nota k ON k.id = n.caso_id "
        "WHERE n.tipo = 'compromisso' AND n.arquivada = 0 AND n.id != :menos "
        "AND json_extract(n.campos_json, '$.dono') = :dono "
        "AND substr(json_extract(n.campos_json, '$.quando'), 1, 10) = :dia "
        f"AND (coalesce({clausula}, 0) OR (n.visibilidade = 'escritorio' "
        "AND coalesce(k.sigiloso, 0) = 0 AND coalesce(k.visibilidade, 'escritorio') = "
        "'escritorio')) ORDER BY json_extract(n.campos_json, '$.quando')",
        p,
    ):
        c = json.loads(x["campos_json"])
        if len(c["quando"]) <= 10:
            continue
        de, ate = _periodo(c)
        if de < fim and ini < ate:
            qual = f"“{x['titulo']}” (`{x['id']}`)" if x["vejo"] else "outro compromisso"
            ditos.append(f"{nome} já tem {qual} às {de:%H:%M} neste dia: um em cima do outro.")
    return ditos


# ---------------------------------------------------------------- mexer depois de vencer (R-348)


def venceu(antes: dict[str, Any], depois: dict[str, Any]) -> bool:
    """Mudou o que importa num prazo que já tinha passado da data e não estava resolvido.

    Registrar como perdido não conta: é o que se espera, e os sócios já são avisados."""
    if antes["data_fatal"] >= hoje().isoformat():
        return False
    era, ficou = antes["situacao"], depois["situacao"]
    if era in ("cumprido", "dispensado") or ficou == "perdido":
        return False
    if any(antes.get(c) != depois.get(c) for c in VIGIADOS if c != "situacao"):
        return True
    return era != ficou and (era == "perdido" or ficou in ENCERRADO)


def _mexidas(
    con: sqlite3.Connection, onde: str, p: dict[str, Any], limite: int
) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT e.id, e.quando, e.pessoa_id, e.antes_json, e.depois_json, n.id AS nota, n.titulo, "
        "n.campos_json, (SELECT c.titulo FROM nota c WHERE c.id = n.caso_id) AS caso "
        "FROM evento e JOIN nota n ON n.id = e.nota_id "
        f"WHERE json_extract(e.antes_json, '$._venceu') IS NOT NULL AND {onde} "
        "ORDER BY e.id DESC LIMIT :limite",
        {**p, "limite": limite},
    ).fetchall()


def _dizer(x: sqlite3.Row, nomes: dict[str, str]) -> str:
    """'data fatal era 22/01/2027, ficou 05/02/2027, sem motivo'."""
    antes, depois = json.loads(x["antes_json"]), json.loads(x["depois_json"])
    ditos = []
    for campo, dito in VIGIADOS.items():
        if campo not in antes or campo == "situacao":
            continue
        era, ficou = antes[campo] or "", depois.get(campo) or ""
        if campo == "data_fatal":
            motivo = depois.get("motivo_da_data") or json.loads(x["campos_json"]).get(
                "motivo_da_data"
            )
            fim = f": {motivo}" if motivo else ", sem motivo"
            ditos.append(f"{dito} era {_br(era)}, ficou {_br(ficou)}{fim}")
        elif campo == "responsavel":
            ditos.append(f"{dito} era {nomes.get(era, '?')}, ficou {nomes.get(ficou, '?')}")
        elif campo == "processo":  # o de antes pode ser de um caso que quem lê não vê
            ditos.append("mudou de processo")
        else:
            ditos.append(f"{dito} era “{era}”, ficou “{ficou}”")
    era, ficou = antes.get("situacao"), depois.get("situacao")
    if ficou == "dispensado":
        ditos.append(f"dispensado: {depois.get('justificativa') or 'sem justificativa'}")
    elif ficou == "cumprido":
        dia = antes.get("_protocolo")
        quando = f"protocolo declarado em {_br(dia)}, " if dia else ""
        ditos.append(f"{quando}comprovante registrado em {_br(local(x['quando']))}")
    elif era == "perdido":
        ditos.append("estava como perdido e foi reaberto")
    return "; ".join(ditos)


def do_prazo(con: sqlite3.Connection, prazo_id: str, limite: int = 3) -> str:
    """O que mudou neste prazo depois de vencer, do mais novo ao mais velho, para o aviso."""
    achadas = _mexidas(con, "e.nota_id = :id", {"id": prazo_id}, limite)
    if not achadas:
        return ""
    nomes = pessoas.nomes(con)
    era = json.loads(achadas[0]["antes_json"])["_venceu"]
    return f"Venceu em {_br(era)}. " + " / ".join(_dizer(x, nomes) for x in achadas)


def mexidos(con: sqlite3.Connection, ator: Ator, desde: str) -> list[dict[str, Any]]:
    """Para quem controla: cada mudança, por quem a fez."""
    clausula, p = clausula_visivel(ator)
    nomes = pessoas.nomes(con)
    achadas = _mexidas(con, f"e.quando > :desde AND {clausula}", {**p, "desde": desde}, 200)
    itens = [
        {
            "id": x["nota"],
            "titulo": x["titulo"].removeprefix("Prazo: "),
            "caso": x["caso"] or "",
            "quem": nomes.get(x["pessoa_id"], ""),
            "quando": f"venceu em {_br(json.loads(x['antes_json'])['_venceu'])}",
            "falta": _dizer(x, nomes),
        }
        for x in achadas
    ]
    return sorted(itens, key=lambda x: x["quem"])


def contar_mexidos(con: sqlite3.Connection, ator: Ator, desde: str) -> str:
    """Ao lado dos perdidos: sem isto, mexer no vencido faria a semana parecer limpa."""
    clausula, p = clausula_visivel(ator)
    conta: Counter[str] = Counter()
    for x in _mexidas(con, f"e.quando > :desde AND {clausula}", {**p, "desde": desde}, 1000):
        antes, depois = json.loads(x["antes_json"]), json.loads(x["depois_json"])
        ficou = depois.get("situacao")
        if "data_fatal" in antes:
            conta["com a data mudada"] += 1
        elif ficou == "dispensado":
            conta["dispensado"] += 1
        elif ficou == "cumprido":
            conta["com comprovante só depois"] += 1
        else:
            conta["com outra mudança"] += 1
    if not conta:
        return ""
    return "já vencidos: " + ", ".join(f"{n} {dito}" for dito, n in conta.most_common())


def ao_encerrar(con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row) -> list[str]:
    """Fechar caso ou processo não encerra os prazos dele, e quem fecha precisa saber (R-375)."""
    clausula, p = clausula_visivel(ator)
    alvo = "json_extract(n.campos_json, '$.processo') = :id"
    if linha["tipo"] == "caso":
        alvo = "n.caso_id = :id"
    correm = con.execute(
        "SELECT n.id, n.titulo, json_extract(n.campos_json, '$.data_fatal') AS fatal FROM nota n "
        f"WHERE n.tipo = 'prazo' AND n.arquivada = 0 AND {alvo} AND {clausula} AND "
        "json_extract(n.campos_json, '$.situacao') NOT IN ('cumprido', 'dispensado', 'perdido') "
        "ORDER BY fatal",
        {**p, "id": linha["id"]},
    ).fetchall()
    if not correm:
        return []
    ditos = [
        f"{x['titulo'].removeprefix('Prazo: ')}, {_br(x['fatal'])} ({x['id']})" for x in correm
    ]
    resto = f" e mais {len(ditos) - 4}" if len(ditos) > 4 else ""
    return [
        f"Encerrado com prazo correndo: {'; '.join(ditos[:4])}{resto}. Continua na agenda de quem "
        "cuida. Conte à pessoa e pergunte: outro advogado assumiu, ou alguém daqui ainda cumpre?"
    ]
