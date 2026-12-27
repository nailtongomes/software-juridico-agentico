"""O que pede a atenção de uma pessoa agora e o que mudou desde a última consulta (R-201, R-209).

A IA de cada um consulta de tempos em tempos. Ela guarda o `cursor` que veio e o manda na vez
seguinte: volta só o que é novo, do que a pessoa pode ver, com quem fez e por qual IA. O e-mail e
o alarme de fim de dia saem da mesma lista.
"""

import hashlib
import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from temis import avisos, conexao, contagem, db, espera, pessoas, recados
from temis import pendencias as das_pendencias
from temis.acesso import Ator
from temis.erros import Invalido
from temis.relogio import agora, hoje, local

URGENTES = (
    *("contestado", "data_do_diario", "perdido", "protocolo_falhou", "protocolo_conferir"),
    *("mexeu_vencido", "devolvida"),
)
LIMITE = 50
CURSOR = re.compile(r"(\d{1,15})\.(\d{1,15})\.(\d{4}-\d\d-\d\d)\.([0-9a-f]{10})")
DO_ZERO = "Chame sem `desde` para começar de novo, com tudo o que ainda não foi visto."


# ---------------------------------------------------------------- o que pede atenção agora


def pendencias(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """`chave` não muda enquanto o assunto for o mesmo: quem consulta sabe o que já tratou."""
    vistos = avisos.novos(con, ator, LIMITE)
    return [
        # o que já vai ao e-mail do cadastro não vai duas vezes
        *(x for x in _do_cuidado(con, ator) if not x.pop("_por_email")),
        *prazos(con, ator),
        *_sem_resposta(con, ator),
        *(_da_novidade(con, n) for n in vistos),
    ]


def _do_cuidado(con: sqlite3.Connection, ator: Ator, desde: int = 0) -> list[dict[str, Any]]:
    """Mudança grande contando e o que mexeram no próprio cadastro (R-387, R-391)."""
    r = [
        {
            "chave": f"espera:{x['id']}",
            "urgente": True,
            "frase": f"{x['texto']}. Para segurar, responda antes",
            "id": x["id"],
            "tipo": "espera",
            "titulo": x["frase"],
            "_fora": "",
            "_por_email": True,
        }
        for x in espera.abertas(con, ator, desde)
        if not x["minha"]
    ]
    for x in recados.novos(con, ator, desde):
        r.append(
            {
                "chave": f"recado:{x['id']}",
                "urgente": x["urgente"],
                "frase": x["texto"],
                "id": x["id"],
                "tipo": "recado",
                "titulo": "Sobre o seu acesso e o seu cadastro",
                "_fora": "",
                "_por_email": x["por_email"],
                "_carta": x["fora"],
            }
        )
    return r


def _sem_resposta(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """A pergunta passou da data sem ninguém decidir: sobe, uma vez, a quem pode (R-285)."""
    return [
        _item(
            con,
            {"id": x["id"], "tipo": "pendencia", "titulo": x["o_que"]},
            f"pendencia:{x['id']}:{x['quando']}",
            f"Sem decisão desde {x['quando']}, com {x['para']}",
            True,
        )
        for x in das_pendencias.do_ator(con, ator)
        if x["atrasada"]
    ]


def _meus_prazos(con: sqlite3.Connection, ator: Ator, onde: str, p: dict) -> list[dict[str, Any]]:
    """Abertos, de quem faz, de quem cobre e de quem controla; do sócio, com `:todos`."""
    c = conexao.campo
    return conexao.notas(
        con,
        ator,
        f"n.tipo = 'prazo' AND {conexao.PRAZO_ABERTO} AND {onde} AND (:todos OR "
        f"{c('responsavel')} = :eu "
        "OR EXISTS (SELECT 1 FROM nota c WHERE c.id = n.caso_id "
        "AND json_extract(c.campos_json, '$.controlador') = :eu) "
        "OR EXISTS (SELECT 1 FROM nota a WHERE a.tipo = 'ausencia' AND a.arquivada = 0 "
        "AND json_extract(a.campos_json, '$.cobre') = :eu "
        f"AND json_extract(a.campos_json, '$.pessoa') = {c('responsavel')} "
        "AND :dia BETWEEN json_extract(a.campos_json, '$.inicio') "
        "AND json_extract(a.campos_json, '$.fim')))",
        {"todos": False, "dia": hoje().isoformat(), **p},
        c("data_fatal"),
        LIMITE,
    )


def prazos(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Vencidos, de hoje e do próximo dia útil."""
    dia = hoje()
    ate = {"ate": _proximo_util(con, dia).isoformat()}
    r = []
    for n in _meus_prazos(con, ator, f"{conexao.campo('data_fatal')} <= :ate", ate):
        fatal = date.fromisoformat(n["campos"]["data_fatal"])
        br = f"{fatal:%d/%m}"
        if fatal < dia:
            # vencido e sem comprovante: uma vez por dia, até alguém resolver
            fase, frase = f"vencido:{dia}", f"Venceu em {br} e está sem comprovante"
        elif fatal == dia:
            fase, frase = "hoje", f"Vence hoje, {br}"
        else:
            fase, frase = "vespera", f"Vence no próximo dia útil, {br}"
        r.append(_item(con, n, f"prazo:{n['id']}:{fatal}:{fase}", frase, True))
    return r


def alarmes(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Fim do dia: o que vence hoje e segue sem comprovante. O sócio recebe os de todos (R-210)."""
    onde = f"{conexao.campo('data_fatal')} = :dia"
    nomes = pessoas.nomes(con)
    r = []
    for n in _meus_prazos(con, ator, onde, {"todos": ator.papel == "socio"}):
        c = n["campos"]
        com = "" if c["responsavel"] == ator.pessoa_id else f", com {nomes.get(c['responsavel'])}"
        chave = f"prazo:{n['id']}:{c['data_fatal']}:alarme"
        frase = f"Vence hoje{com}, e está sem comprovante"
        r.append(_item(con, n, chave, frase, True))
    return r


def _da_novidade(con: sqlite3.Connection, n: dict[str, Any]) -> dict[str, Any]:
    chave = f"aviso:{n['aviso']}:{n['quando']}"
    r = _item(con, n, chave, n["frase"], n["motivo"] in URGENTES)
    extras = {
        "quem": n["quem"],
        "por_onde": n["por_onde"],
        "quando": local(n["quando"]),
        "texto": n["trecho"],
        "link": n["link"],
        "_motivo": n["motivo"],
    }
    return {**r, **{k: v for k, v in extras.items() if v}}


def _item(
    con: sqlite3.Connection, n: dict[str, Any], chave: str, frase: str, urgente: bool
) -> dict[str, Any]:
    return {
        "chave": chave,
        "urgente": urgente,
        "frase": frase,
        "id": n["id"],
        "tipo": n["tipo"],
        "titulo": n["titulo"],
        "_fora": dizivel(con, n["id"]),
    }


def dizivel(con: sqlite3.Connection, nota_id: str) -> str:
    """O que se pode dizer da nota fora do Têmis: o que fazer. Sem caso, sem cliente (R-199)."""
    x = con.execute(
        "SELECT n.visibilidade, coalesce(c.sigiloso, 0) AS sigiloso, "
        "CASE n.tipo WHEN 'prazo' THEN json_extract(n.campos_json, '$.descricao') "
        "ELSE json_extract(n.campos_json, '$.o_que') END AS o_que "
        "FROM nota n LEFT JOIN nota c ON c.id = n.caso_id WHERE n.id = ?",
        (nota_id,),
    ).fetchone()
    return "" if x["sigiloso"] or x["visibilidade"] == "privado" else (x["o_que"] or "")


def _proximo_util(con: sqlite3.Connection, dia: date) -> date:
    feriados = contagem.feriados_de(con, None)
    dia += timedelta(days=1)
    while contagem.nao_util(dia, feriados):
        dia += timedelta(days=1)
    return dia


# ---------------------------------------------------------------- o que mudou (R-209)


def consultar(banco: Path, ator: Ator, desde: str = "") -> dict[str, Any]:
    """Sem `desde`, tudo o que pede atenção agora. Com ele, só o que mudou, em ordem."""
    with db.leitura(banco) as con:
        # antes de ler o resto: o que entrar no meio aparece agora ou na próxima, nunca se perde
        fim = con.execute(
            "SELECT (SELECT coalesce(max(ordem), 0) FROM aviso) AS ordem, "
            "(SELECT coalesce(max(id), 0) FROM evento) AS evento"
        ).fetchone()
        ate = fim["ordem"]
        if desde.strip():
            antes = _entender(con, ator, desde.strip(), fim)
            itens, onde = _prazos_que_mudaram(con, ator, antes), "a.ordem > :de"
            itens += _das_ias(con, ator, antes[1]) + _do_cuidado(con, ator, antes[1])
        else:
            antes = (0,)
            itens = [
                *_do_cuidado(con, ator),
                *prazos(con, ator),
                *_sem_resposta(con, ator),
                *_das_ias(con, ator),
            ]
            onde = "a.visto_em IS NULL AND a.ordem > :de"
        # do mais antigo ao mais novo: o que não couber vem na próxima
        novos, parou = avisos.ler(
            con,
            ator,
            f"{onde} AND a.ordem <= :ate",
            {"de": antes[0], "ate": ate},
            "a.ordem",
            LIMITE,
        )
        itens += [_da_novidade(con, n) for n in novos]
    r: dict[str, Any] = {
        "agora": agora(),
        "avisos": [{k: v for k, v in x.items() if not k.startswith("_")} for x in itens],
        "cursor": _cursor(ator, parou or ate, fim["evento"], hoje()),
    }
    if parou:
        r["tem_mais"] = True
    return r


def _prazos_que_mudaram(
    con: sqlite3.Connection, ator: Ator, antes: tuple[int, int, date]
) -> list[dict[str, Any]]:
    """O prazo fica urgente sozinho, com o passar dos dias: no primeiro pedido do dia vêm todos."""
    _, evento, dia = antes
    itens = prazos(con, ator)
    if dia < hoje():
        return itens
    mexidos = {
        x["nota_id"]
        for x in con.execute("SELECT DISTINCT nota_id FROM evento WHERE id > ?", (evento,))
    }
    return [x for x in itens if x["id"] in mexidos]


def _das_ias(con: sqlite3.Connection, ator: Ator, desde: int = 0) -> list[dict[str, Any]]:
    """O que as IAs de fora trouxeram. Sem `desde`, só o que ainda espera um sócio (R-380)."""
    if ator.papel != "socio":
        return []
    r = []
    for x in con.execute(
        "SELECT e.id, e.acao, e.agente, e.depois_json, i.situacao, i.conferencia FROM evento e "
        "LEFT JOIN importacao i ON i.id = json_extract(e.depois_json, '$.importacao') "
        "WHERE e.id > ? AND e.acao IN ('trouxe dados', 'trouxe do tribunal') ORDER BY e.id "
        "DESC LIMIT ?",
        (desde, LIMITE),
    ):
        d, espera = json.loads(x["depois_json"]), x["situacao"] == "espera"
        if x["acao"] == "trouxe dados":
            if not espera:  # alguém já gravou ou descartou
                continue
            quantos = json.loads(x["conferencia"] or "{}").get("linhas") or ""
            frase = "trouxe dados, à espera de um sócio: `importar` com o id mostra"
        elif not desde or not d["novos"]:
            continue
        else:
            quantos, frase = d["novos"], "trouxe do tribunal"
        titulo = f"{quantos} {d['assunto'].replace('_', ' ')}".strip()
        r.append(
            {
                "chave": f"ia:{x['id']}",
                "urgente": False,
                "frase": f"{x['agente'] or 'Uma IA'} {frase}",
                "id": d.get("importacao", ""),
                "tipo": "importacao",
                "titulo": titulo + (f" de {d['de']}" if d["de"] else ""),
            }
        )
    return r[::-1]


def _marca(ator: Ator, corpo: str) -> str:
    """O cursor é de uma pessoa: o de outra, ou o de outro escritório, não confere."""
    return hashlib.sha256(f"{ator.pessoa_id}.{corpo}".encode()).hexdigest()[:10]


def _cursor(ator: Ator, ordem: int, evento: int, dia: date) -> str:
    corpo = f"{ordem}.{evento}.{dia}"
    return f"{corpo}.{_marca(ator, corpo)}"


def _entender(
    con: sqlite3.Connection, ator: Ator, desde: str, fim: sqlite3.Row
) -> tuple[int, int, date]:
    """O cursor da última vez ou, no lugar dele, uma data com ou sem hora."""
    if m := CURSOR.fullmatch(desde):
        if m[4] != _marca(ator, desde.rpartition(".")[0]):
            raise Invalido("Este `cursor` não é desta pessoa.", DO_ZERO, regra="R-209")
        ordem, evento = int(m[1]), int(m[2])
        if ordem > fim["ordem"] or evento > fim["evento"]:
            # o servidor voltou de uma cópia: seguir daqui calaria o que é novo
            raise Invalido("Este `cursor` é de depois do que há aqui.", DO_ZERO, regra="R-209")
        return ordem, evento, date.fromisoformat(m[3])
    try:
        momento = datetime.fromisoformat(desde)
    except ValueError:
        raise Invalido(
            "Não entendi o `desde`.",
            "Mande o `cursor` que veio na última consulta, ou uma data. " + DO_ZERO,
            regra="R-209",
        ) from None
    if not momento.tzinfo:
        momento = momento.replace(tzinfo=ZoneInfo("America/Sao_Paulo"))
    quando = momento.astimezone(UTC).isoformat(timespec="seconds")
    x = con.execute(
        "SELECT (SELECT coalesce(max(ordem), 0) FROM aviso WHERE quando < :q) AS ordem, "
        "(SELECT coalesce(max(id), 0) FROM evento WHERE quando < :q) AS evento",
        {"q": quando},
    ).fetchone()
    return x["ordem"], x["evento"], date.fromisoformat(local(quando)[:10])
