"""Risco de perda de cada processo, como ele terminou, e a fotografia do mês (R-325 a R-329).

A IA sugere, o advogado do caso confirma, e cada avaliação nova guarda a anterior. No fim do mês, o
servidor fotografa os processos em que o cliente é réu: o relatório de novembro lido em março é o
mesmo que foi entregue. Classificar em remota, possível ou provável segue o CPC 25; o que lançar no
balanço é da contabilidade do cliente. Terminado o processo, o risco dá lugar ao desfecho: perda
consolidada ou perda evitada pela defesa.
"""

import json
import sqlite3
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from temis import caderno, db, dinheiro, pessoas
from temis.acesso import Ator, clausula_visivel
from temis.dinheiro import reais
from temis.erros import Conflito, Invalido, JaExiste, SemPermissao
from temis.relogio import agora, hoje, local

CHANCES = {"provavel": "provável", "possivel": "possível", "remota": "remota"}
# como terminou: sai da conta do risco e entra na do mês em que foi confirmado (R-329)
FIM = {"consolidada": "perda consolidada", "evitada": "perda evitada"}
SEM = "sem avaliação"
VALEU = ("confirmado", "anterior")
PAPEIS = ("socio", "controladoria", "advogado")  # quem lê o relatório; o advogado, dos seus casos
NO_PROCESSO = "json_extract(n.campos_json, '$.processo') = :processo"


def _br(d: str | None) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}" if d else ""


def dizer(c: dict[str, Any]) -> str:
    como = FIM.get(c["chance"]) or f"perda {CHANCES[c['chance']]}"
    mais = f", R$ {reais(c['evitado'])} evitados pela defesa" if c.get("evitado") else ""
    return f"{como}, R$ {reais(c['valor'])}{mais}"


def _evitou(y: dict[str, Any]) -> float:
    return (y["valor"] if y["chance"] == "evitada" else y.get("evitado")) or 0


# ---------------------------------------------------------------- sugerir e confirmar


def conferir(
    con: sqlite3.Connection, campos: dict[str, Any], antigos: dict[str, Any] | None
) -> None:
    """Uma sugestão de cada vez por processo, e a que valeu não muda (R-326)."""
    if campos.get("evitado") and campos["chance"] != "consolidada":
        raise Invalido(
            "`evitado` acompanha só a perda consolidada.",
            "Venceu de vez: chance=evitada, com o que deixou de perder em `valor`.",
            regra="R-329",
        )
    if antigos is None:
        aberta = con.execute(
            "SELECT n.id, n.versao FROM nota n WHERE n.tipo = 'risco' AND n.arquivada = 0 AND "
            f"{NO_PROCESSO} AND json_extract(n.campos_json, '$.situacao') = 'sugerido'",
            {"processo": campos["processo"]},
        ).fetchone()
        if aberta:
            raise JaExiste(
                f"Já há uma avaliação deste processo à espera do ok: {aberta['id']} (versão "
                f"{aberta['versao']}).",
                "Mude essa com `atualizar`, ou peça ao advogado do caso que decida.",
                regra="R-326",
            )
        return
    avaliacao = ("processo", "chance", "valor", "evitado", "por_que")
    if all(campos.get(c) == antigos.get(c) for c in avaliacao):
        return
    if antigos["situacao"] in VALEU:
        raise Conflito(
            "Avaliação confirmada não muda: já entrou em relatório.",
            "Registre outra. Confirmada, ela toma o lugar desta, e as duas ficam no histórico.",
            regra="R-326",
        )
    if antigos["situacao"] == "recusado" == campos["situacao"]:
        campos["situacao"] = "sugerido"  # corrigida: volta para o ok
        campos.pop("motivo", None)


def pode_confirmar(con: sqlite3.Connection, ator: Ator, caso_id: str | None) -> bool:
    if ator.papel == "socio":
        return True
    caso = con.execute("SELECT campos_json FROM nota WHERE id = ?", (caso_id,)).fetchone()
    return bool(caso) and json.loads(caso["campos_json"])["responsavel"] == ator.pessoa_id


def decidir(
    con: sqlite3.Connection,
    ator: Ator,
    linha: sqlite3.Row,
    campos: dict[str, Any],
    certo: bool,
    motivo: str,
) -> dict[str, Any]:
    """O ok é do advogado que responde pelo caso, ou de um sócio (R-326)."""
    if not pode_confirmar(con, ator, linha["caso_id"]):
        raise SemPermissao(
            "Quem confirma o risco é o advogado responsável pelo caso, ou um sócio.",
            "Avise essa pessoa: a avaliação já está na lista dela.",
            regra="R-326",
        )
    if campos["situacao"] != "sugerido":
        raise Conflito(f"Esta avaliação já está como {campos['situacao']}.", "Registre outra.")
    if not certo:
        caderno.aplicar_mudanca(
            con,
            ator,
            linha,
            {"situacao": "recusado", "motivo": motivo},
            liberar=("situacao", "motivo"),
            acao="recusou",
        )
        return {"id": linha["id"], "situacao": "recusado", "mensagem": "Não vale. Corrija e mande."}
    anterior = None
    for x in con.execute(
        f"SELECT * FROM nota n WHERE n.tipo = 'risco' AND n.arquivada = 0 AND {NO_PROCESSO} "
        "AND json_extract(n.campos_json, '$.situacao') = 'confirmado'",
        {"processo": campos["processo"]},
    ).fetchall():
        anterior = json.loads(x["campos_json"])
        caderno.regravar(con, ator, x["id"], {"situacao": "anterior"}, "trocou a avaliação")
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        {
            "situacao": "confirmado",
            "confirmado_por": ator.pessoa_id,
            "confirmado_em": hoje().isoformat(),
        },
        liberar=("situacao", "confirmado_por", "confirmado_em"),
        acao="confirmou",
    )
    era = f" Antes: {dizer(anterior)}." if anterior else ""
    entra = "Entra no relatório de risco deste mês."
    if campos["chance"] in FIM:
        entra = "Sai da conta do risco e entra nos desfechos deste mês."
    if campos["chance"] == "consolidada":
        entra += " O que há a pagar é um `valor`, com vencimento: registre, se ainda não está lá."
    if campos["chance"] in FIM and (aberto := _em_curso(con, campos["processo"])):
        entra += (
            f" O processo segue {aberto['situacao']} no Têmis. Pergunte se já pode encerrar: "
            f"`atualizar` `{campos['processo']}`, situacao encerrado."
        )
    return {
        "id": linha["id"],
        "situacao": "confirmado",
        "mensagem": f"Confirmado: {dizer(campos)}.{era} {entra}",
    }


def _em_curso(con: sqlite3.Connection, processo_id: str) -> dict[str, Any] | None:
    x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (processo_id,)).fetchone()
    c = json.loads(x["campos_json"]) if x else {}
    return c if c.get("situacao") in ("ativo", "suspenso") else None


def _das_notas(
    con: sqlite3.Connection, ator: Ator, onde: str, params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    clausula, p = clausula_visivel(ator)
    quem = pessoas.nomes(con)
    r = []
    for x in con.execute(
        "SELECT n.id, n.campos_json, n.dono_id, n.caso_id, c.titulo AS caso, p.titulo AS numero "
        "FROM nota n LEFT JOIN nota c ON c.id = n.caso_id "
        "LEFT JOIN nota p ON p.id = json_extract(n.campos_json, '$.processo') "
        f"WHERE n.tipo = 'risco' AND {clausula} AND {onde} ORDER BY n.rowid DESC",
        {**p, **(params or {})},
    ):
        c = json.loads(x["campos_json"])
        r.append({**dict(x), **c, "id": x["id"], "de": quem.get(x["dono_id"], "")})
    return r


def para_confirmar(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """As sugestões que esperam esta pessoa: a do advogado do caso, e não a de todo sócio."""
    sugeridas = _das_notas(con, ator, "json_extract(n.campos_json, '$.situacao') = 'sugerido'")
    r = []
    for x in sugeridas:
        caso = con.execute("SELECT campos_json FROM nota WHERE id = ?", (x["caso_id"],)).fetchone()
        if json.loads(caso["campos_json"])["responsavel"] == ator.pessoa_id:
            r.append(
                {
                    "id": x["id"],
                    "tipo": "risco",
                    "titulo": f"Risco do processo {x['numero']}",
                    "terminou": x["chance"] in FIM,
                    "avaliacao": dizer(x),
                    "por_que": x["por_que"],
                    "de": x["de"],
                    "meu": x["dono_id"] == ator.pessoa_id,
                    "caso": x["caso"],
                }
            )
    return r


def do_caso(con: sqlite3.Connection, ator: Ator, caso_id: str) -> list[dict[str, Any]]:
    """O que vale e o que espera o ok, para quem pode ver."""
    onde = (
        "n.caso_id = :caso AND json_extract(n.campos_json, '$.situacao') "
        "IN ('confirmado', 'sugerido')"
    )
    return _das_notas(con, ator, onde, {"caso": caso_id})


# ---------------------------------------------------------------- a fotografia do mês


def _fim(mes: str) -> str:
    ano, m = int(mes[:4]), int(mes[5:7])
    return date(ano, m, monthrange(ano, m)[1]).isoformat()


def _seguinte(mes: str) -> str:
    return (date.fromisoformat(_fim(mes)) + timedelta(days=1)).isoformat()[:7]


def _anterior(mes: str) -> str:
    return (date.fromisoformat(f"{mes}-01") - timedelta(days=1)).isoformat()[:7]


def retrato(con: sqlite3.Connection, dia: str) -> list[dict[str, Any]]:
    """Os processos em curso em que o cliente é réu, ou que alguém avaliou, com o risco que valia no
    `dia`, e os que terminaram no mês dele, mesmo já encerrados. É do servidor: quem mostra filtra
    pelo que a pessoa vê."""
    valia: dict[str, dict[str, Any]] = {}
    for x in con.execute(
        "SELECT id, campos_json FROM nota WHERE tipo = 'risco' AND arquivada = 0 "
        f"AND json_extract(campos_json, '$.situacao') IN {VALEU} "
        "AND json_extract(campos_json, '$.confirmado_em') <= ? "
        "ORDER BY json_extract(campos_json, '$.confirmado_em'), rowid",
        (dia,),
    ):
        c = json.loads(x["campos_json"])
        valia[c["processo"]] = {
            **{"risco_id": x["id"], "chance": c["chance"], "valor": c["valor"]},
            **{"evitado": c.get("evitado"), "em": c["confirmado_em"]},
        }
    r = []
    for x in con.execute(
        "SELECT p.id, p.caso_id, p.campos_json, c.campos_json AS caso FROM nota p "
        "JOIN nota c ON c.id = p.caso_id WHERE p.tipo = 'processo' AND p.arquivada = 0 "
        "AND c.arquivada = 0 AND p.visibilidade = 'escritorio' AND c.visibilidade = 'escritorio' "
        "ORDER BY p.rowid"
    ):
        c, caso = json.loads(x["campos_json"]), json.loads(x["caso"])
        em_curso = c["situacao"] in ("ativo", "suspenso") and caso["situacao"] != "encerrado"
        # recurso e incidente seguem o principal, a menos que alguém os tenha avaliado à parte
        entra = x["id"] in valia or (caso.get("polo") == "passivo" and not c.get("processo_pai"))
        vale = valia.get(x["id"], dict.fromkeys(("risco_id", "chance", "valor", "evitado", "em")))
        if vale["chance"] in FIM:  # conta uma vez, no mês em que se confirmou
            em_curso = vale["em"][:7] == dia[:7]
        if em_curso and entra:
            r.append(
                {
                    "processo_id": x["id"],
                    "caso_id": x["caso_id"],
                    "cliente_id": caso.get("cliente"),
                    "causa": c.get("valor_da_causa"),
                    **vale,
                }
            )
    return r


def _antes_no_mes(con: sqlite3.Connection, mes: str) -> dict[str, dict[str, Any]]:
    """Por avaliação confirmada no mês, a que valia logo antes dela, se também é deste mês. A
    comparação com o mês anterior não a enxerga: diria "sem avaliação" (R-340)."""
    ultima: dict[str, dict[str, Any]] = {}
    r = {}
    for x in con.execute(
        "SELECT id, campos_json FROM nota WHERE tipo = 'risco' AND arquivada = 0 "
        f"AND json_extract(campos_json, '$.situacao') IN {VALEU} "
        "AND substr(json_extract(campos_json, '$.confirmado_em'), 1, 7) = ? "
        "ORDER BY json_extract(campos_json, '$.confirmado_em'), rowid",
        (mes,),
    ):
        c = json.loads(x["campos_json"])
        if antes := ultima.get(c["processo"]):
            r[x["id"]] = antes
        ultima[c["processo"]] = c
    return r


def fechar_meses(banco: Path) -> list[str]:
    """Todo dia, de madrugada: fotografa o mês que acabou, uma vez. Servidor que ficou desligado
    fecha os que faltaram. A primeira fotografia é a do mês da primeira avaliação (R-327)."""
    with db.transacao(banco) as con:
        passado = _anterior(hoje().isoformat()[:7])
        ultimo = con.execute("SELECT max(mes) AS m FROM mes_fechado").fetchone()["m"]
        if ultimo:
            mes = _seguinte(ultimo)
        else:
            avaliou = con.execute(
                "SELECT 1 FROM nota WHERE tipo = 'risco' AND arquivada = 0 "
                "AND json_extract(campos_json, '$.confirmado_em') <= ?",
                (_fim(passado),),
            ).fetchone()
            mes = passado if avaliou else _seguinte(passado)
        feitos = []
        while mes <= passado:
            for x in retrato(con, _fim(mes)):
                con.execute(
                    "INSERT INTO fotografia (mes, processo_id, caso_id, cliente_id, risco_id, "
                    "chance, valor, evitado, causa) VALUES (:mes, :processo_id, :caso_id, "
                    ":cliente_id, :risco_id, :chance, :valor, :evitado, :causa)",
                    {**x, "mes": mes},
                )
            con.execute("INSERT INTO mes_fechado VALUES (?, ?)", (mes, agora()))
            feitos.append(mes)
            mes = _seguinte(mes)
    return feitos


def do_mes(con: sqlite3.Connection, mes: str) -> tuple[list[dict[str, Any]], str | None]:
    """(processos, quando foi fechado). O mês corrente e o que ainda não fechou saem de agora."""
    fechado = con.execute("SELECT fechado_em FROM mes_fechado WHERE mes = ?", (mes,)).fetchone()
    if fechado:
        linhas = con.execute("SELECT * FROM fotografia WHERE mes = ?", (mes,))
        return [dict(x) for x in linhas], fechado["fechado_em"]
    if mes < _anterior(hoje().isoformat()[:7]):
        primeira = con.execute("SELECT min(mes) AS m FROM mes_fechado").fetchone()["m"]
        raise Invalido(
            f"Não há fotografia de {mes[5:]}/{mes[:4]}.",
            f"A primeira é de {primeira[5:]}/{primeira[:4]}."
            if primeira
            else "O Têmis guarda uma por mês, a partir da primeira avaliação confirmada.",
            regra="R-327",
        )
    return retrato(con, min(_fim(mes), hoje().isoformat())), None


# ---------------------------------------------------------------- o relatório


# o valor em risco vem antes: no celular, as últimas colunas ficam fora da tela
GERAL = ("", "Processos", "Valor em risco", "No mês anterior", "Diferença", "Valor da causa")
POR_CLIENTE = ("Cliente", "Processos", *(x.capitalize() for x in CHANCES.values()), "Sem avaliação")
UM_A_UM = (
    *("Processo", "Chance de perda", "Valor em risco", "O que mudou", "Confirmado em"),
    *("Por quê", "Valor da causa"),
)
SAIRAM = ("Processo", "Estava como", "Valor em risco", "Por que saiu")
DESFECHOS = ("", "Neste mês", "Processos", "No ano", "Processos no ano")
TERMINARAM = (
    *("Processo", "Como terminou", "Quanto perdeu", "Quanto a defesa evitou", "Estava como"),
    *("Por quê", "Confirmado em"),
)
IMPACTO = ("O quê", "Caso", "Valor", "Quando", "Situação")
NO_BALANCO = {"provavel": "Provável (provisão)", "possivel": "Possível (nota explicativa)"}
PESA = ("bloqueio", "penhora", "acordo", "condenacao", "custas", "deposito")


def exigir(ator: Ator) -> None:
    if ator.papel not in PAPEIS:
        raise SemPermissao(
            "O risco dos processos é dos sócios, da controladoria e do advogado de cada caso.",
            "Peça o relatório a um deles.",
            regra="R-325",
        )


def _diferenca(a: float | None, b: float | None) -> str:
    dif = (a or 0) - (b or 0)
    return f"{'mais' if dif > 0 else 'menos'} {reais(abs(dif))}" if round(dif, 2) else ""


def relatorio(x: Any) -> list[tuple]:
    """Partes de `relatorios`: o mês, comparado com o anterior. `x` é a leitura de lá."""
    mes, ator = x.p["ate"][:7], x.ator

    def meu(linha: dict[str, Any]) -> bool:
        caso = x.casos.get(linha["caso_id"])
        if not caso or x.p.get("caso") not in (None, linha["caso_id"]):
            return False
        dele = caso["campos"].get("responsavel")
        return (
            (ator.papel != "advogado" or dele == ator.pessoa_id)
            and x.de(dele)
            and x.p.get("cliente") in (None, linha["cliente_id"])
        )

    todos, x.fechado = do_mes(x.con, mes)
    linhas = [y for y in todos if meu(y)]
    x.fora = len(todos) - len(linhas)
    fins = [y for y in linhas if y["chance"] in FIM]
    linhas = [y for y in linhas if y["chance"] not in FIM]
    try:
        antes, _ = do_mes(x.con, _anterior(mes))
    except Invalido:
        antes = []  # é o primeiro mês
    fins_antes = [y for y in antes if meu(y) and y["chance"] in FIM]
    antes = {y["processo_id"]: y for y in antes if meu(y) and y["chance"] not in FIM}
    x.compara, x.fins = bool(antes), bool(fins)
    detalhe = {n["id"]: n["campos"] for n in x.notas("risco")}
    no_mes = _antes_no_mes(x.con, mes)

    def nome(y: dict[str, Any]) -> str:
        caso = x.nomes.get(y["caso_id"], "")
        return " · ".join(p for p in (x.nomes.get(y["processo_id"], ""), caso) if p)

    def soma(lista: Any, campo: str = "valor") -> float:
        return round(sum(y[campo] or 0 for y in lista), 2)

    def geral(rotulo: str, chance: Any) -> tuple:
        agora_, era = (
            [y for y in z if chance in ("todos", y["chance"])] for z in (linhas, antes.values())
        )
        total = soma(agora_), soma(era)
        return (
            rotulo,
            len(agora_),
            reais(total[0]) if total[0] else "",
            reais(total[1]) if total[1] else "",
            _diferenca(*total) if x.compara else "",
            reais(soma(agora_, "causa") or None),
        )

    def mudou(y: dict[str, Any]) -> str:
        era, partes = antes.get(y["processo_id"]), []
        if not era:
            partes += ["entrou"] if x.compara else []
        else:
            if era["chance"] != y["chance"]:
                foi = CHANCES.get(era["chance"])
                partes.append(f"no mês anterior, {foi}" if foi else "primeira avaliação")
            if dif := _diferenca(y["valor"], era["valor"]):
                partes.append(dif)
        if ja := no_mes.get(y["risco_id"]):
            partes.append(f"em {_br(ja['confirmado_em'])[:5]} era {_como(ja)}")
        return ", ".join(partes)

    def um(y: dict[str, Any]) -> tuple:
        d = detalhe.get(y["risco_id"], {})
        return (
            nome(y),
            CHANCES.get(y["chance"], SEM),
            reais(y["valor"]),
            mudou(y),
            _br(d.get("confirmado_em")),
            d.get("por_que", ""),
            reais(y["causa"]),
        )

    ordem = {c: i for i, c in enumerate(CHANCES)}
    linhas.sort(key=lambda y: (ordem.get(y["chance"], 9), -(y["valor"] or 0)))
    ficaram = {y["processo_id"] for y in linhas}
    partes: list[tuple] = [
        (
            "Resumo",
            [
                *(geral(NO_BALANCO.get(c, d.capitalize()), c) for c, d in CHANCES.items()),
                geral("Sem avaliação", None),
                geral("Total", "todos"),
            ],
        )
    ]
    if not x.p.get("cliente") and not x.p.get("caso"):
        clientes: dict[str, list[dict[str, Any]]] = {}
        for y in linhas:
            clientes.setdefault(y["cliente_id"] or "", []).append(y)
        partes.append(
            (
                "Por cliente",
                [
                    (
                        x.nomes.get(i, "Sem cliente"),
                        len(ys),
                        *(reais(soma(z for z in ys if z["chance"] == c) or None) for c in CHANCES),
                        sum(z["chance"] is None for z in ys) or "",
                    )
                    for i, ys in clientes.items()
                ],
                POR_CLIENTE,
            )
        )
    partes.append(("Processo por processo", [um(y) for y in linhas], UM_A_UM))
    no_ano = _por_processo([*_do_ano(x, mes, fins_antes, meu), *fins])
    if no_ano := [
        y for i, y in no_ano.items() if i not in ficaram
    ]:  # voltou a ser risco: não conta
        partes.append(("Como terminaram", _desfechos(fins, no_ano), DESFECHOS))
    if fins:
        partes.append(
            (
                "Terminaram neste mês",
                [
                    _terminou(
                        nome(y),
                        y,
                        no_mes.get(y["risco_id"]) or antes.get(y["processo_id"]),
                        detalhe.get(y["risco_id"], {}),
                    )
                    for y in fins
                ],
                TERMINARAM,
            )
        )
    ficaram |= {y["processo_id"] for y in fins}
    sairam = [y for i, y in antes.items() if i not in ficaram]
    x.sem_fim = sum(y["chance"] is not None for y in sairam)
    if sairam:
        partes.append(
            (
                "Saíram da conta",
                [
                    (nome(y), CHANCES.get(y["chance"], SEM), reais(y["valor"]), _saiu(x, y))
                    for y in sairam
                ],
                SAIRAM,
            )
        )
    if impacto := _impacto(x, mes, ator):
        partes.append(("O que o cliente pagou ou tem a pagar", impacto, IMPACTO))
    com_processo = {
        n["caso_id"]
        for n in x.notas("processo")
        if n["campos"]["situacao"] in ("ativo", "suspenso")
    }
    x.sem_polo = sum(
        i in com_processo
        and not c["campos"].get("polo")
        and c["campos"]["situacao"] == "ativo"
        and meu({"caso_id": i, "cliente_id": c["campos"].get("cliente")})
        for i, c in x.casos.items()
    )
    return partes


def _por_processo(linhas: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {y["processo_id"]: y for y in linhas}


def _do_ano(x: Any, mes: str, do_anterior: list[dict[str, Any]], meu: Any) -> list[dict[str, Any]]:
    """Os desfechos de janeiro até o mês anterior, em ordem: corrigido depois, vale o último."""
    anterior = _anterior(mes)
    fotos = x.con.execute(
        "SELECT * FROM fotografia WHERE mes >= ? AND mes < ? "
        f"AND chance IN {tuple(FIM)} ORDER BY mes",
        (f"{mes[:4]}-01", anterior),
    )
    r = [y for y in map(dict, fotos) if meu(y)]
    return r + (do_anterior if anterior[:4] == mes[:4] else [])


def _desfechos(no_mes: list[dict[str, Any]], no_ano: list[dict[str, Any]]) -> list[tuple]:
    def linha(rotulo: str, quanto: Any) -> tuple:
        r: list[Any] = [rotulo]
        for ys in (no_mes, no_ano):
            valores = [v for y in ys if (v := quanto(y)) is not None]
            r += [reais(round(sum(valores), 2)) if valores else "", len(valores) or ""]
        return tuple(r)

    return [
        linha("Perda consolidada", lambda y: y["valor"] if y["chance"] == "consolidada" else None),
        linha(
            "Perda evitada pela defesa",
            lambda y: _evitou(y) if y["chance"] == "evitada" or _evitou(y) else None,
        ),
    ]


def _como(era: dict[str, Any]) -> str:
    como = CHANCES.get(era["chance"]) or FIM.get(era["chance"], SEM)
    return como + (f", {reais(era['valor'])}" if era["valor"] else "")


def _terminou(nome: str, y: dict[str, Any], era: dict[str, Any] | None, d: dict[str, Any]) -> tuple:
    return (
        nome,
        FIM[y["chance"]],
        reais(y["valor"]) if y["chance"] == "consolidada" else "",
        reais(_evitou(y)) if _evitou(y) else "",
        _como(era) if era else "",
        d.get("por_que", ""),
        _br(d.get("confirmado_em")),
    )


def _saiu(x: Any, y: dict[str, Any]) -> str:
    linha = x.con.execute(
        "SELECT p.arquivada, json_extract(p.campos_json, '$.situacao') AS situacao, "
        "json_extract(c.campos_json, '$.situacao') AS caso FROM nota p JOIN nota c "
        "ON c.id = p.caso_id WHERE p.id = ?",
        (y["processo_id"],),
    ).fetchone()
    if not linha or linha["arquivada"]:
        return "apagado do Têmis"
    if linha["situacao"] in ("arquivado", "encerrado"):
        return f"processo {linha['situacao']}"
    return "caso encerrado" if linha["caso"] == "encerrado" else "o cliente deixou de ser réu nele"


def _impacto(x: Any, mes: str, ator: Ator) -> list[tuple]:
    """Bloqueio, penhora, condenação e acordo do cliente que nasceram, venceram ou foram pagos no
    mês. É a situação de hoje: não entra na fotografia."""
    r = []
    for n in x.notas("valor"):
        c = n["campos"]
        dele = x.do_caso(n, "responsavel")
        if c.get("paga") != "cliente" and c["natureza"] not in ("bloqueio", "penhora"):
            continue
        if c["natureza"] not in PESA or not x.de(dele):
            continue
        if ator.papel == "advogado" and dele != ator.pessoa_id:
            continue
        caso = x.nomes.get(n["caso_id"] or "", "")
        neste = [
            p for p in dinheiro.recebimentos(c) if (p.get("pago_em") or p["vence"] or "")[:7] == mes
        ]
        for p in neste:
            pago = p.get("pago_em")
            r.append(
                (
                    dinheiro.nome(c, {**p, "valor": None}),
                    caso,
                    reais(p["valor"]),
                    _br(pago or p["vence"]),
                    "pago" if pago else c["situacao"],
                )
            )
        if not neste and local(n["criada_em"])[:7] == mes:
            dia = _br(local(n["criada_em"])[:10])
            r.append((c["descricao"], caso, reais(c.get("valor")), dia, c["situacao"]))
    return r


def nota(x: Any) -> str:
    """O que os números não dizem (R-328)."""
    mes = x.p["ate"][:7]
    if x.fechado:
        partes = [
            f"Fotografia do fim do mês, tirada em {_br(local(x.fechado)[:10])}: não muda mais"
        ]
    elif mes == hoje().isoformat()[:7]:
        partes = ["Mês ainda aberto: a fotografia sai na virada, e até lá os números mudam"]
    else:
        partes = ["A fotografia deste mês ainda não foi tirada: sai de madrugada"]
    partes.append(
        "Pela regra contábil (CPC 25), perda provável pede provisão, possível vai em nota "
        "explicativa e remota não se divulga. Quem lança é a contabilidade do cliente"
    )
    partes.append("O valor é o que o advogado confirmou, sem juros nem correção posteriores")
    if x.fins:
        partes.append(
            "Perda consolidada deixa de ser risco e vira conta a pagar; na evitada, a provisão que "
            "houver é revertida"
        )
    if x.sem_fim:
        quais = "1 processo saiu" if x.sem_fim == 1 else f"{x.sem_fim} processos saíram"
        partes.append(f"{quais} sem dizer como terminou: perda consolidada ou evitada?")
    if x.sem_polo:
        casos = "1 caso em curso" if x.sem_polo == 1 else f"{x.sem_polo} casos em curso"
        partes.append(f"Fora da conta: {casos} sem dizer se o cliente é autor ou réu")
    if x.fora and x.fechado and x.ator.papel != "advogado" and set(x.p) == {"tipo", "de", "ate"}:
        partes.append(f"{x.fora} processos deste mês não aparecem: sigilosos ou apagados depois")
    return ". ".join(partes)
