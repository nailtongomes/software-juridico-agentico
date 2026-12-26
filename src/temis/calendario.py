"""A agenda da pessoa no calendário do celular: feed `.ics`, só de leitura (R-60, R-145).

O endereço vai para o Google, a Microsoft ou a Apple, que leem de tempos em tempos. Por isso leva o
mínimo: o quê, quando e onde. Caso sigiloso aparece só como "sigiloso", para o horário não sumir.
"""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from temis import agenda, db, views
from temis.acesso import Ator, clausula_visivel
from temis.agenda import ENCERRADOS_PRAZO, ROTULO_TIPO
from temis.relogio import FUSO, agora, hoje

ATRAS, ADIANTE = 30, 400
MARCAS = {"propor": "ÚLTIMO DIA PARA PROPOR", "receber": "A receber", "pagar": "A pagar"}


def criar(banco: Path, ator: Ator, url_publica: str = "") -> dict[str, Any]:
    return views.gerar(banco, ator, "calendario", url_publica=url_publica)


def trocar(banco: Path, ator: Ator, url_publica: str = "") -> dict[str, Any]:
    """Endereço vazou: todos os da pessoa param e nasce outro."""
    with db.transacao(banco) as con:
        con.execute(
            "UPDATE link SET revogado_em = ? WHERE pessoa_id = ? AND modelo = 'calendario' "
            "AND revogado_em IS NULL",
            (agora(), ator.pessoa_id),
        )
    return criar(banco, ator, url_publica)


def enderecos(url: str) -> dict[str, str]:
    """Onde a pessoa toca para assinar, em cada calendário."""
    feed = f"{url}/agenda.ics"
    webcal = "webcal://" + feed.split("://", 1)[-1]
    return {
        "feed": feed,
        "apple": webcal,
        "google": "https://calendar.google.com/calendar/r?cid=" + quote(webcal, safe=""),
        "outlook": "https://outlook.office.com/calendar/0/addfromweb?url=" + quote(feed, safe=""),
    }


# ---------------------------------------------------------------- o arquivo (RFC 5545)


def _escapar(texto: str) -> str:
    t = texto.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return " ".join(t.split())


def _dobrar(linha: str) -> str:
    """Até 75 bytes por linha, sem partir um caractere acentuado."""
    partes, atual, tamanho = [], "", 0
    for c in linha:
        n = len(c.encode())
        if tamanho + n > 74:
            partes.append(atual)
            atual, tamanho = "", 0
        atual += c
        tamanho += n
    return "\r\n ".join([*partes, atual])


def _utc(quando: datetime) -> str:
    return quando.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _evento(uid: str, x: Any, resumo: str, quando: list[str], local: str = "") -> list[str]:
    return [
        "BEGIN:VEVENT",
        f"UID:{uid}@temis",
        f"SEQUENCE:{x['versao']}",
        f"DTSTAMP:{_utc(datetime.fromisoformat(x['atualizada_em']))}",
        f"SUMMARY:{_escapar(resumo)}",
        *quando,
        *([f"LOCATION:{_escapar(local)}"] if local else []),
        "END:VEVENT",
    ]


def _dia_inteiro(dia: str) -> list[str]:
    d = date.fromisoformat(dia)
    return [
        f"DTSTART;VALUE=DATE:{d:%Y%m%d}",
        f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}",
        "TRANSP:TRANSPARENT",  # prazo não ocupa o dia
    ]


def feed(banco: Path, ator: Ator) -> str:
    clausula, p = clausula_visivel(ator)
    p |= {
        "ini": (hoje() - timedelta(days=ATRAS)).isoformat(),
        "fim": (hoje() + timedelta(days=ADIANTE)).isoformat(),
    }
    base = (
        "SELECT n.id, n.versao, n.atualizada_em, n.campos_json, n.visibilidade, "
        "coalesce(c.sigiloso, 0) AS sigiloso "
        f"FROM nota n LEFT JOIN nota c ON c.id = n.caso_id WHERE {clausula} AND "
    )
    linhas: list[str] = []
    with db.leitura(banco) as con:
        for x in con.execute(
            base + "n.tipo = 'compromisso' AND json_extract(n.campos_json, '$.dono') = :eu "
            "AND substr(json_extract(n.campos_json, '$.quando'), 1, 10) BETWEEN :ini AND :fim "
            "ORDER BY json_extract(n.campos_json, '$.quando')",
            p,
        ):
            c = json.loads(x["campos_json"])
            comeca = datetime.fromisoformat(c["quando"])
            comeca = comeca if comeca.tzinfo else comeca.replace(tzinfo=FUSO)
            fim = comeca + timedelta(minutes=c.get("duracao_min") or 60)
            tipo = ROTULO_TIPO.get(c.get("tipo"), "")
            tipo = tipo.capitalize() if tipo and tipo != "outro" else "Compromisso"
            resumo = f"{tipo} (sigiloso)" if x["sigiloso"] else c["o_que"]
            quando = [f"DTSTART:{_utc(comeca)}", f"DTEND:{_utc(fim)}"]
            linhas += _evento(
                x["id"], x, resumo, quando, "" if x["sigiloso"] else c.get("local", "")
            )
        for x in con.execute(
            base + "n.tipo = 'prazo' AND json_extract(n.campos_json, '$.responsavel') = :eu "
            f"AND json_extract(n.campos_json, '$.situacao') NOT IN {ENCERRADOS_PRAZO} "
            "AND json_extract(n.campos_json, '$.data_fatal') BETWEEN :ini AND :fim "
            "ORDER BY json_extract(n.campos_json, '$.data_fatal')",
            p,
        ):
            c = json.loads(x["campos_json"])
            o_que = "sigiloso" if x["sigiloso"] else c["descricao"]
            duvida = " (escolha a data)" if c.get("opcoes") else ""
            duvida = duvida or " (data a conferir)" if c["situacao"] == "cadastrado" else ""
            linhas += _evento(
                x["id"], x, f"PRAZO FATAL: {o_que}{duvida}", _dia_inteiro(c["data_fatal"])
            )
            if c.get("trabalhar_com") == "inicial" and c.get("data_inicial"):
                linhas += _evento(
                    f"{x['id']}-c", x, f"Começar: {o_que}", _dia_inteiro(c["data_inicial"])
                )
            if (
                c.get("trabalhar_com") != "fatal"
                and c.get("data_interna")
                and c["data_interna"] != c["data_fatal"]
            ):
                linhas += _evento(
                    f"{x['id']}-i", x, f"Deixar pronto: {o_que}", _dia_inteiro(c["data_interna"])
                )
        for x in agenda.outras_datas(con, ator, ator.pessoa_id, p["ini"], p["fim"]):
            o_que = "sigiloso" if x["sigiloso"] else x["o_que"]
            resumo = f"{MARCAS[x['marca']]}: {o_que}"
            chave = x.get("chave") or f"{x['id']}-p"
            linhas += _evento(chave, x, resumo, _dia_inteiro(x["data"]))
    tudo = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Têmis//Agenda//PT",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Têmis",
        "X-PUBLISHED-TTL:PT1H",
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
        *linhas,
        "END:VCALENDAR",
    ]
    return "\r\n".join(_dobrar(x) for x in tudo) + "\r\n"
