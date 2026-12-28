"""Pendências: o que ficou ambíguo, em conflito ou sem caminho espera a decisão de alguém (R-284).

A IA que não tem certeza pergunta, em vez de adivinhar ou deixar o assunto morrer na conversa.
Enquanto ninguém responde, nada muda: o prazo continua contando e a publicação, sem destino.
"""

import json
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from prumo import avisos, caderno, contagem, db, pessoas
from prumo.acesso import Ator, clausula_visivel, exigir_escrita
from prumo.catalogo import igual
from prumo.erros import Conflito, Invalido, JaExiste, SemPermissao
from prumo.relogio import dizer_dia, hoje, local

TIPO, PRUMO = "pendencia", "prumo"
GESTORES = ("socio", "controladoria")
DIAS = 2  # úteis, para responder
NOVA = ("publicacao", "chegada")
ENCERRADOS = ("cumprido", "dispensado", "perdido", "feito")
DECISAO = ("situacao", "resposta", "decidida_por", "decidida_em")


def ao_prumo(tipo: str, campos: dict[str, Any] | None) -> bool:
    """A pergunta não é para a equipe: é um pedido a quem faz o Prumo (R-166)."""
    return igual(tipo).startswith(TIPO) and igual((campos or {}).get("para") or "") == PRUMO


# ---------------------------------------------------------------- abrir


def abrir(
    banco: Path,
    ator: Ator,
    campos: dict[str, Any] | None = None,
    titulo: str | None = None,
    corpo_md: str = "",
    visibilidade: str = "escritorio",
) -> dict[str, Any]:
    exigir_escrita(ator, TIPO)
    c = {k: v for k, v in (campos or {}).items() if v not in (None, "", [])}
    c.setdefault("o_que", (titulo or "").strip())
    corpo_md = corpo_md or str(c.pop("detalhes", ""))
    ditos = [*_lista(c.pop("sobre", [])), *_lista(c.pop("tambem", [])), *_lista(c.pop("caso", []))]
    with db.transacao(banco) as con:
        itens = {x["id"]: x for x in (caderno.achar(con, ator, d) for d in ditos)}
        if ja := _ja_aberta(con, ator, c["o_que"], list(itens)):
            return ja
        if any(x["visibilidade"] == "privado" for x in itens.values()):
            visibilidade = "privado"
        _um_sigilo_por_vez(con, itens)
        if itens:
            c["sobre"], *resto = itens
            c |= {"tambem": resto} if resto else {}
        c["para"] = (
            pessoas.resolver(con, c["para"], ator.pessoa_id)
            if c.get("para")
            else _quem_decide(con, ator, itens, visibilidade == "privado")
        )
        c.setdefault("ate_quando", ate_quando(itens))
        r = caderno.registrar_em(
            con, ator, TIPO, c, corpo_md=corpo_md, visibilidade=visibilidade, servico=False
        )
        nome = pessoas.nomes(con)[c["para"]]
    return {
        **r,
        "mensagem": f"Pergunta registrada para {nome}, até {dizer_dia(c['ate_quando'])}. Enquanto "
        "ninguém responde, nada muda: prazo continua contando."
        # "fala com quem faz o sistema" virava pergunta interna, e a IA dizia que mandou
        + (
            " Fica só no escritório: para pedir a quem faz o Prumo, registre com para='prumo'."
            if PRUMO in igual(f"{c['o_que']} {corpo_md}")
            else ""
        ),
    }


def _lista(valor: Any) -> list[str]:
    return [str(x) for x in valor] if isinstance(valor, list) else [str(valor)]


def _ja_aberta(
    con: sqlite3.Connection, ator: Ator, o_que: str, itens: list[str]
) -> dict[str, Any] | None:
    """Duas IAs acham a mesma dúvida: uma pergunta só."""
    for n in _abertas(con, ator):
        c = n["campos"]
        if _miolo(c["o_que"]) != _miolo(o_que) or set(_itens(c)) != set(itens):
            continue
        if n["dono_id"] == ator.pessoa_id:
            return {
                "id": n["id"],
                "tipo": TIPO,
                "repetida": True,
                "mensagem": f"Esta pergunta já estava em aberto ({n['id']}). Não dupliquei.",
            }
        raise JaExiste(
            f"Esta pergunta já está em aberto ({n['id']}), com {pessoas.nomes(con)[c['para']]}.",
            "Soube de algo novo? `atualizar`, ou `pendencias` com a resposta.",
            regra="R-284",
        )
    return None


def _miolo(texto: str) -> str:
    return re.sub(r"\W|_", "", igual(texto))


def _um_sigilo_por_vez(con: sqlite3.Connection, itens: dict[str, sqlite3.Row]) -> None:
    """Quem vê um dos casos leria, na mesma pergunta, o que é do outro."""
    casos = {x["caso_id"] or (x["id"] if x["tipo"] == "caso" else None) for x in itens.values()}
    if len(casos) < 2:
        return
    for caso in casos - {None}:
        if con.execute("SELECT sigiloso FROM nota WHERE id = ?", (caso,)).fetchone()["sigiloso"]:
            raise Invalido(
                "Um dos itens é de caso sigiloso.",
                "Pergunte dele em separado, para os outros não verem.",
                regra="R-41, R-284",
            )


def _quem_decide(
    con: sqlite3.Connection, ator: Ator, itens: dict[str, sqlite3.Row], privado: bool
) -> str:
    """Quem responde pelo caso; sem caso, a pessoa da conversa, ou a que responde pela IA."""
    eu_sou_gente = ator.papel != "agente"
    if privado and eu_sou_gente:
        return ator.pessoa_id
    candidatos = []
    for x in itens.values():
        caso = caderno._campos_da(con, x["caso_id"] or x["id"])
        candidatos.append(caso.get("responsavel"))
    if eu_sou_gente:
        candidatos.append(ator.pessoa_id)
    else:
        ia = con.execute(
            "SELECT responsavel_id FROM ia WHERE pessoa_id = ?", (ator.pessoa_id,)
        ).fetchone()
        candidatos.append(ia["responsavel_id"] if ia else None)
    gente = {p["id"]: p["papel"] for p in pessoas.listar(con) if p["papel"] != "agente"}
    for papel in GESTORES:
        candidatos += [i for i, dele in gente.items() if dele == papel]
    for quem in candidatos:
        if quem in gente and all(avisos.enxerga(con, quem, i) for i in itens):
            return quem
    raise Invalido("Não achei quem possa decidir isto.", "Diga `para` quem é a pergunta.")


def ate_quando(itens: dict[str, sqlite3.Row]) -> str:
    d, faltam = hoje(), DIAS
    while faltam:
        d += timedelta(days=1)
        faltam -= not contagem.nao_util(d, [])
    datas = [d.isoformat()]
    for x in itens.values():
        c = json.loads(x["campos_json"])
        if x["tipo"] == "prazo" and c["situacao"] not in ENCERRADOS:
            datas.append(contagem.data_de_trabalho(c))
    return max(hoje().isoformat(), min(datas))


# ---------------------------------------------------------------- decidir


def resolver(banco: Path, ator: Ator, nota_id: str, resposta: str) -> dict[str, Any]:
    """A decisão de uma pessoa fecha. A IA que trabalha sozinha deixa a resposta pronta (R-285)."""
    exigir_escrita(ator, TIPO)
    resposta = resposta.strip()
    with db.transacao(banco) as con:
        linha = caderno.nota_visivel(con, ator, nota_id)
        if linha["tipo"] != TIPO:
            raise Invalido(f"{nota_id} não é uma pendência.", "Sem nada, `pendencias` lista todas.")
        c = json.loads(linha["campos_json"])
        resposta = _a_opcao(c, resposta)
        nomes = pessoas.nomes(con)
        if c["situacao"] == "resolvida":
            if igual(resposta) == igual(c["resposta"]):
                return {
                    "id": linha["id"],
                    "repetida": True,
                    "mensagem": "Já estava decidida assim.",
                }
            raise Conflito(
                f"{nomes[c['decidida_por']]} já decidiu: “{c['resposta']}”.",
                "Mudou? Abra outra pergunta e diga por quê.",
                regra="R-285",
            )
        if ator.sozinha:
            caderno.aplicar_mudanca(con, ator, linha, {"sugestao": resposta}, acao="sugeriu")
            return {
                "id": linha["id"],
                "mensagem": f"Deixei a resposta pronta. Quem decide é {nomes[c['para']]}.",
            }
        _exigir_quem_decide(con, ator, linha, c, nomes)
        r = caderno.aplicar_mudanca(
            con,
            ator,
            linha,
            {
                "situacao": "resolvida",
                "resposta": resposta,
                "decidida_por": ator.pessoa_id,
                "decidida_em": hoje().isoformat(),
            },
            liberar=DECISAO,
            acao="decidiu",
            conferir_papel=False,
        )
        avisos.visto(con, ator, linha["id"])
        avisos.sem_efeito(con, c["para"], TIPO, linha["id"])
        for quem in {linha["dono_id"], c["para"]}:
            avisos.avisar(con, ator, quem, "pendencia_decidida", linha["id"])
        itens = _legiveis(con, ator, c)
    fazer = [x["id"] for x in itens if not x["pronto"]]
    return {
        **r,
        "mensagem": f"Decidido: {resposta}"
        + (f"\nFalta fazer isso em: {', '.join(fazer)}." if fazer else "")
        + "\nVale para as próximas vezes? Ofereça guardar como regra da casa (`tipos` casa).",
    }


def _a_opcao(c: dict[str, Any], resposta: str) -> str:
    """ "2" vira a segunda opção; "concordo", a sugestão."""
    opcoes = c.get("opcoes", [])
    if resposta.isdigit() and 0 < int(resposta) <= len(opcoes):
        return opcoes[int(resposta) - 1]
    if c.get("sugestao") and igual(resposta).strip(".!") in ("concordo", "sim", "ok", "pode"):
        return c["sugestao"]
    if not resposta or (resposta.isdigit() and opcoes):
        raise Invalido("Falta a `resposta`.", "Diga o que a pessoa decidiu, ou o número da opção.")
    return next((o for o in opcoes if igual(o) == igual(resposta)), resposta)


def _exigir_quem_decide(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, c: dict[str, Any], nomes: dict
) -> None:
    if ator.papel in GESTORES or ator.pessoa_id in (c["para"], linha["dono_id"]):
        return
    if caderno._campos_da(con, linha["caso_id"]).get("responsavel") == ator.pessoa_id:
        return
    if c["para"] in _de_quem_cubro(con, ator):
        return
    raise SemPermissao(
        f"Quem decide isto é {nomes[c['para']]}.",
        "Tem algo que ajuda? `registrar` um comentario na pendência.",
        regra="R-285",
    )


def _de_quem_cubro(con: sqlite3.Connection, ator: Ator) -> set[str]:
    dia = hoje().isoformat()
    return {
        x["quem"]
        for x in con.execute(
            "SELECT json_extract(campos_json, '$.pessoa') AS quem FROM nota "
            "WHERE tipo = 'ausencia' AND arquivada = 0 "
            "AND json_extract(campos_json, '$.cobre') = ? "
            "AND ? BETWEEN json_extract(campos_json, '$.inicio') "
            "AND json_extract(campos_json, '$.fim')",
            (ator.pessoa_id, dia),
        )
    }


# ---------------------------------------------------------------- mostrar


def _itens(c: dict[str, Any]) -> list[str]:
    return [x for x in (c.get("sobre"), *c.get("tambem", [])) if x]


def _abertas(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    clausula, p = clausula_visivel(ator)
    return [
        {**dict(x), "campos": json.loads(x["campos_json"])}
        for x in con.execute(
            "SELECT n.*, (SELECT titulo FROM nota WHERE id = n.caso_id) AS caso FROM nota n "
            f"WHERE n.tipo = '{TIPO}' AND json_extract(n.campos_json, '$.situacao') = 'aberta' "
            f"AND {clausula} ORDER BY json_extract(n.campos_json, '$.ate_quando'), n.rowid",
            p,
        )
    ]


def _legiveis(con: sqlite3.Connection, ator: Ator, c: dict[str, Any]) -> list[dict[str, Any]]:
    """De que a pergunta trata, só o que a pessoa pode ver; `pronto`: já se resolveu na origem."""
    clausula, p = clausula_visivel(ator)
    r = []
    for i in _itens(c):
        x = con.execute(
            f"SELECT n.id, n.tipo, n.titulo, n.campos_json FROM nota n WHERE n.id = :id "
            f"AND {clausula}",
            {**p, "id": i},
        ).fetchone()
        if x:
            campos = json.loads(x["campos_json"])
            estado = campos.get("destino") or campos.get("situacao")
            pronto = estado != "nova" if x["tipo"] in NOVA else estado in ENCERRADOS
            r.append({"id": x["id"], "tipo": x["tipo"], "titulo": x["titulo"], "pronto": pronto})
    return r


def _mostrar(con: sqlite3.Connection, ator: Ator, n: dict[str, Any], nomes: dict) -> dict[str, Any]:
    c, itens = n["campos"], _legiveis(con, ator, n["campos"])
    return {
        "id": n["id"],
        "o_que": c["o_que"],
        "detalhes": n["corpo_md"],
        "opcoes": c.get("opcoes", []),
        "sugestao": c.get("sugestao"),
        "de": nomes.get(n["dono_id"], ""),
        "de_mim": n["dono_id"] == ator.pessoa_id,
        "para": nomes.get(c["para"], ""),
        "para_id": c["para"],
        "quando": dizer_dia(c["ate_quando"]) if c.get("ate_quando") else "",
        "atrasada": bool(c.get("ate_quando")) and c["ate_quando"] < hoje().isoformat(),
        "caso": n["caso"],
        "caso_id": n["caso_id"],
        "itens": itens,
        "resolvida_na_origem": bool(itens) and all(x["pronto"] for x in itens),
        "resposta": c.get("resposta"),
        "decidiu": nomes.get(c.get("decidida_por"), ""),
    }


def abertas(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Todas as que a pessoa vê; `minha`: espera por ela.

    Passou da data, sobe também para a controladoria e os sócios."""
    nomes, cubro = pessoas.nomes(con), _de_quem_cubro(con, ator)
    r = []
    for n in _abertas(con, ator):
        x = _mostrar(con, ator, n, nomes)
        if ator.papel == "agente":  # investiga e deixa a resposta pronta, menos nas dela
            x["minha"] = not x["sugestao"] and not x["de_mim"]
        else:
            x["minha"] = x["para_id"] in {ator.pessoa_id, *cubro} or (
                x["atrasada"] and ator.papel in GESTORES
            )
        r.append(x)
    return r


def do_ator(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    return [x for x in abertas(con, ator) if x["minha"]]


def decididas(con: sqlite3.Connection, ator: Ator, dias: int = 7) -> list[dict[str, Any]]:
    clausula, p = clausula_visivel(ator)
    nomes = pessoas.nomes(con)
    desde: date = hoje() - timedelta(days=dias)
    linhas = con.execute(
        "SELECT n.*, (SELECT titulo FROM nota WHERE id = n.caso_id) AS caso FROM nota n "
        f"WHERE n.tipo = '{TIPO}' AND json_extract(n.campos_json, '$.decidida_em') >= :desde "
        f"AND {clausula} ORDER BY n.atualizada_em DESC LIMIT 10",
        {**p, "desde": desde.isoformat()},
    ).fetchall()
    return [
        _mostrar(con, ator, {**dict(x), "campos": json.loads(x["campos_json"])}, nomes)
        for x in linhas
    ]


def por_item(con: sqlite3.Connection, ator: Ator) -> dict[str, dict[str, str]]:
    """O que já tem pergunta em aberto: outra IA não decide por cima sem saber."""
    return {
        i: {"id": n["id"], "o_que": n["campos"]["o_que"]}
        for n in _abertas(con, ator)
        for i in _itens(n["campos"])
    }


def medir(con: sqlite3.Connection, desde: str) -> dict[str, Any]:
    """Se perguntar está ajudando: quanto demora, quem responde e sobre o que mais se pergunta."""
    linhas = con.execute(
        "SELECT n.criada_em, n.campos_json, s.tipo AS sobre FROM nota n LEFT JOIN nota s "
        "ON s.id = json_extract(n.campos_json, '$.sobre') "
        f"WHERE n.tipo = '{TIPO}' AND n.arquivada = 0 AND n.criada_em >= ?",
        (desde,),
    ).fetchall()
    campos = [json.loads(x["campos_json"]) for x in linhas]
    dias = sorted(
        (date.fromisoformat(c["decidida_em"]) - date.fromisoformat(local(x["criada_em"])[:10])).days
        for x, c in zip(linhas, campos, strict=True)
        if c.get("decidida_em")
    )
    sobre: dict[str, int] = {}
    for x in linhas:
        sobre[x["sobre"] or "sem item"] = sobre.get(x["sobre"] or "sem item", 0) + 1
    return {
        "abertas": len(linhas) - len(dias),
        "decididas": len(dias),
        "dias": dias[len(dias) // 2] if dias else None,
        "como_sugerido": sum(
            bool(c.get("sugestao")) and igual(c["resposta"]) == igual(c["sugestao"])
            for c in campos
            if c.get("resposta")
        ),
        "sobre": dict(sorted(sobre.items(), key=lambda i: -i[1])),
    }
