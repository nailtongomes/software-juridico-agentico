"""O dinheiro do caso até o fim: parcelas de acordo, alvará, RPV e repasse (R-323 e R-324).

Não é o financeiro do escritório: é o que o processo rende ou custa, para nada se perder depois da
sentença. O Pauta não calcula juros nem correção. Quem diz que pagou é uma pessoa.
"""

import json
import sqlite3
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from pauta import contagem, pessoas
from pauta.acesso import Ator, clausula_visivel
from pauta.erros import Conflito, Invalido
from pauta.relogio import dizer_dia, hoje

PELO_ESCRITORIO = ("acordo", "condenacao", "alvara", "rpv", "precatorio", "deposito")
AVISAR_ANTES = 3  # dias, do que é nosso lado que paga
DO_SOCIO = 7  # dias de atraso: os sócios veem também o dos outros
ALERTAS = 5
ABERTO = ("previsto", "devido")


def reais(v: float | None) -> str:
    """1234.5 → '1.234,50'."""
    return "" if v is None else f"{v:,.2f}".translate(str.maketrans(",.", ".,"))


def _br(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}"


def _dia(valor: Any, campo: str) -> str:
    try:
        dia = date.fromisoformat(str(valor)[:10])
    except ValueError:
        raise Invalido(f"Não entendi `{campo}`: {str(valor)[:20]}.", "Use AAAA-MM-DD.") from None
    if dia > hoje():
        raise Invalido(f"`{campo}` está no futuro.", "Só se registra o que já aconteceu.")
    return dia.isoformat()


# ---------------------------------------------------------------- registrar e mudar


def dividir(total: Any, vezes: Any, primeira: Any) -> list[dict[str, Any]]:
    """Mensais e iguais; o centavo que sobra vai na última, e a soma dá o total."""
    if isinstance(vezes, bool) or not isinstance(vezes, int) or not 2 <= vezes <= 120:
        raise Invalido("`vezes` é o número de parcelas, de 2 a 120.")
    if not isinstance(total, int | float) or total <= 0 or not primeira:
        raise Invalido(
            "Para dividir em parcelas, faltam o total e a primeira data.",
            "Mande `valor` (o total), `vezes` e `data_prevista` (a primeira). Parcelas diferentes "
            "entre si: `parcelas`.",
            regra="R-323",
        )
    try:
        comeca = date.fromisoformat(str(primeira)[:10])
    except ValueError:
        raise Invalido("Não entendi `data_prevista`.", "Use AAAA-MM-DD.") from None
    centavos = int((Decimal(str(total)) * 100).to_integral_value())
    cada = centavos // vezes
    return [
        {
            "vence": contagem.somar_meses(comeca, i).isoformat(),
            "valor": (cada + (centavos - cada * vezes if i == vezes - 1 else 0)) / 100,
        }
        for i in range(vezes)
    ]


def preparar(mudar: dict[str, Any], antes: dict[str, Any]) -> dict[str, Any]:
    """O que veio, já com as parcelas feitas e o pagamento no lugar. `vezes`, `pagou` e `repassou`
    são pedidos, e não ficam na nota."""
    mudar = dict(mudar)
    vezes, pagou, repassou = (mudar.pop(c, None) for c in ("vezes", "pagou", "repassou"))
    junto = {**antes, **mudar}
    parcelas = deepcopy(junto.get("parcelas")) or []
    if vezes is not None:
        if any(p.get("pago_em") for p in parcelas):
            raise Conflito(
                "Já há parcela paga: dividir de novo apagaria o pagamento.",
                "Mudou o acordo? Mande `parcelas` inteira, com `pago_em` nas pagas.",
                regra="R-323",
            )
        parcelas = dividir(junto.get("valor"), vezes, junto.get("data_prevista"))
    if not all(isinstance(p, dict) and p.get("vence") for p in parcelas):
        return mudar  # a validação do tipo explica o que falta
    if parcelas:
        mudar |= _em_parcelas(parcelas, mudar, antes, pagou, junto)
    else:
        mudar |= _de_uma_vez(mudar, antes, pagou)
    if repassou is not None:
        mudar |= _repassar({**antes, **mudar}, _dia(repassou, "repassou"))
    return mudar


def _em_parcelas(
    parcelas: list[dict[str, Any]],
    mudar: dict[str, Any],
    antes: dict[str, Any],
    pagou: Any,
    junto: dict[str, Any],
) -> dict[str, Any]:
    parcelas.sort(key=lambda p: str(p["vence"]))
    if pagou is not None:
        if isinstance(pagou, bool) or not isinstance(pagou, int) or not 1 <= pagou <= len(parcelas):
            raise Invalido(f"`pagou` é o número da parcela, de 1 a {len(parcelas)}.")
        p = parcelas[pagou - 1]
        if p.get("pago_em"):
            raise Conflito(f"A parcela {pagou} já constava paga em {_br(p['pago_em'])}.")
        p["pago_em"] = _dia(mudar.get("pago_em") or hoje().isoformat(), "pago_em")
    abertas = [p["vence"] for p in parcelas if not p.get("pago_em")]
    disse = mudar.get("pago_em") or mudar.get("situacao") == "pago" != antes.get("situacao")
    if abertas and disse and pagou is None:
        raise Invalido(
            "Qual parcela foi paga?", "Mande `pagou` com o número dela, uma de cada vez."
        )
    if mudar.get("data_prevista") and mudar["data_prevista"] not in [p["vence"] for p in parcelas]:
        raise Invalido(
            "O vencimento é de cada parcela.",
            "Mande `parcelas` inteira, com os dias que valem agora.",
            regra="R-323",
        )
    r: dict[str, Any] = {"parcelas": parcelas, "pago_em": None}
    soma = sum(Decimal(str(p.get("valor") or 0)) for p in parcelas)
    if "valor" in mudar and "parcelas" not in antes | mudar:
        r["valor"] = mudar["valor"]  # acabou de ser dividido
    elif "valor" in mudar and round(float(soma) - float(mudar["valor"] or 0), 2):
        raise Invalido(
            f"As parcelas somam R$ {reais(float(soma))}, e não R$ {reais(mudar['valor'])}.",
            "Mande `parcelas` com as que valem agora; o total sai delas.",
            regra="R-323",
        )
    else:
        r["valor"] = float(soma)
    r["data_prevista"] = abertas[0] if abertas else None
    if not abertas:
        r["situacao"] = "pago"
        r["pago_em"] = max(p["pago_em"] for p in parcelas)
    elif not mudar.get("situacao") and antes.get("situacao") in (None, "previsto", "pago"):
        r["situacao"] = "devido"  # parcela combinada já é certa
    return r


def _de_uma_vez(mudar: dict[str, Any], antes: dict[str, Any], pagou: Any) -> dict[str, Any]:
    pago = mudar.get("situacao") == "pago" or pagou is not None or bool(mudar.get("pago_em"))
    if pago:
        dia = mudar.get("pago_em") or antes.get("pago_em") or hoje().isoformat()
        return {"situacao": "pago", "pago_em": _dia(dia, "pago_em")}
    if mudar.get("situacao") and antes.get("pago_em"):  # estava pago, e não era
        return {"pago_em": None, "repassado_em": None}
    return {}


def _repassar(c: dict[str, Any], dia: str) -> dict[str, Any]:
    if not a_repassar(c):
        raise Conflito(
            "Não há o que repassar aqui.",
            "Primeiro o pagamento (`pagou` ou situacao pago) e quanto é do cliente (`repassar`).",
            regra="R-324",
        )
    if not c.get("parcelas"):
        return {"repassado_em": dia}
    feitas = [{**p, "repassado_em": dia} if _falta_repassar(p) else p for p in c["parcelas"]]
    return {"parcelas": feitas}


def conferir(con: sqlite3.Connection, campos: dict[str, Any]) -> None:
    """Quem paga e quem recebe sai do lado do cliente; o repasse não passa do que entrou."""
    if not campos.get("processo") and not campos.get("caso"):
        raise Invalido("De qual caso é este valor?", "Mande `processo` ou `caso`.")
    if campos["natureza"] == "acordo" and not campos.get("paga") and not campos.get("recebe"):
        polo = con.execute(
            "SELECT json_extract(c.campos_json, '$.polo') AS polo FROM nota n JOIN nota c "
            "ON c.id = n.caso_id WHERE n.id = ?",
            (campos.get("processo") or campos["caso"],),
        ).fetchone()
        lados = {"ativo": ("parte_contraria", "cliente"), "passivo": ("cliente", "parte_contraria")}
        if polo and polo["polo"] in lados:
            campos["paga"], campos["recebe"] = lados[polo["polo"]]
    maior = max((r["valor"] or 0 for r in recebimentos(campos)), default=0)
    if (campos.get("repassar") or 0) > maior > 0:
        raise Invalido(
            f"`repassar` (R$ {reais(campos['repassar'])}) é mais do que entra de cada vez "
            f"(R$ {reais(maior)}).",
            "É a parte do cliente em cada recebimento, e não a soma.",
            regra="R-324",
        )


# ---------------------------------------------------------------- o que está em aberto


def recebimentos(c: dict[str, Any]) -> list[dict[str, Any]]:
    """O que não tem parcelas é uma parcela só: daqui em diante, tudo se trata igual."""
    if c.get("parcelas"):
        return [{"n": i, **p} for i, p in enumerate(c["parcelas"], 1)]
    unica = {"n": 1, "vence": c.get("data_prevista"), "valor": c.get("valor")}
    return [{**unica, "pago_em": c.get("pago_em"), "repassado_em": c.get("repassado_em")}]


def _falta_repassar(p: dict[str, Any]) -> bool:
    return bool(p.get("pago_em")) and not p.get("repassado_em")


def a_repassar(c: dict[str, Any]) -> list[dict[str, Any]]:
    return [p for p in recebimentos(c) if _falta_repassar(p)] if c.get("repassar") else []


def sem_destino(c: dict[str, Any]) -> bool:
    """Entrou dinheiro que costuma ser do cliente, e ninguém disse quanto é dele."""
    return (
        c["natureza"] in PELO_ESCRITORIO
        and c.get("paga") != "cliente"
        and c.get("recebe") in (None, "cliente")
        and "repassar" not in c
        and any(p.get("pago_em") for p in recebimentos(c))
    )


def nosso_lado_paga(c: dict[str, Any]) -> bool:
    return c.get("paga") in ("cliente", "escritorio")


def nome(c: dict[str, Any], p: dict[str, Any]) -> str:
    parcela = f" ({p['n']} de {len(c['parcelas'])})" if c.get("parcelas") else ""
    quanto = f": R$ {reais(p['valor'])}" if p.get("valor") is not None else ""
    return f"{c['descricao']}{parcela}{quanto}"


def dizer(c: dict[str, Any]) -> str:
    """'R$ 5.000,00, acordo, devido; 2 de 10 pagas, a próxima em 10/02/2027'."""
    partes = [f"R$ {reais(c['valor'])}"] if c.get("valor") is not None else []
    partes += [f"{c['percentual']:g}%"] if c.get("percentual") else []
    partes += [c["natureza"].replace("_", " "), c["situacao"]]
    texto = ", ".join(partes)
    if c.get("parcelas"):
        pagas = sum(bool(p.get("pago_em")) for p in c["parcelas"])
        texto += f"; {pagas} de {len(c['parcelas'])} pagas"
    if c["situacao"] in ABERTO and c.get("data_prevista"):
        prevista = _br(c["data_prevista"])
        texto += f", a próxima em {prevista}" if c.get("parcelas") else f"; previsto: {prevista}"
    if faltam := a_repassar(c):
        texto += f"; **falta repassar R$ {reais(c['repassar'] * len(faltam))} ao cliente**"
    elif sem_destino(c):
        texto += "; **entrou, e falta dizer quanto é do cliente (`repassar`)**"
    return texto


def _valores(
    con: sqlite3.Connection, ator: Ator, onde: str = "1", params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    clausula, p = clausula_visivel(ator)
    quem = pessoas.nomes(con)
    r = []
    for x in con.execute(
        "SELECT n.id, n.campos_json, n.versao, n.atualizada_em, n.dono_id, c.titulo AS caso, "
        "c.sigiloso, json_extract(c.campos_json, '$.responsavel') AS responsavel, "
        "k.titulo AS cliente FROM nota n LEFT JOIN nota c ON c.id = n.caso_id "
        "LEFT JOIN nota k ON k.id = json_extract(c.campos_json, '$.cliente') "
        f"WHERE n.tipo = 'valor' AND {clausula} AND {onde} ORDER BY n.rowid",
        {**p, **(params or {})},
    ):
        dono = x["responsavel"] or x["dono_id"]
        campos = json.loads(x["campos_json"])
        r.append({**dict(x), "campos": campos, "quem_cuida": dono, "quem": quem.get(dono, "")})
    return r


def na_agenda(
    con: sqlite3.Connection, ator: Ator, dono: str | None, ini: str, fim: str
) -> list[dict[str, Any]]:
    """Vencimentos em aberto do período, na agenda de quem responde pelo caso."""
    r = []
    situacao = f"json_extract(n.campos_json, '$.situacao') IN {ABERTO}"
    for x in _valores(con, ator, situacao):
        c = x["campos"]
        if dono and x["quem_cuida"] != dono:
            continue
        r += [
            {
                "id": x["id"],
                "chave": f"{x['id']}-{p['n']}",
                **{k: x[k] for k in ("versao", "atualizada_em", "sigiloso")},
                "data": p["vence"],
                "marca": "pagar" if nosso_lado_paga(c) else "receber",
                "o_que": nome(c, p) + (f" · {x['caso']}" if x["caso"] else ""),
                "responsavel": x["quem"],
            }
            for p in recebimentos(c)
            if p["vence"] and not p.get("pago_em") and ini <= p["vence"] <= fim
        ]
    return sorted(r, key=lambda y: y["data"])


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Parcela que venceu, o que vai vencer do nosso lado e dinheiro do cliente que não saiu."""
    if ator.papel == "agente":
        return []
    achados: list[tuple[str, str]] = []
    for x in _valores(con, ator):
        c, meu = x["campos"], x["quem_cuida"] == ator.pessoa_id
        if not meu and ator.papel != "socio":
            continue
        for dia, frase in _pede(c, x["cliente"] or "o cliente"):
            atraso = (hoje() - date.fromisoformat(dia)).days
            if meu or atraso > DO_SOCIO:
                com = "" if meu else f", com {x['quem']}"
                achados.append((dia, f"{frase} {x['caso'] or 'Sem caso'}{com} ({x['id']})."))
    achados.sort()
    r = [frase for _, frase in achados[:ALERTAS]]
    if len(achados) > ALERTAS:
        r.append(f"E mais {len(achados) - ALERTAS} pagamentos ou repasses em aberto.")
    return r


def _pede(c: dict[str, Any], cliente: str) -> list[tuple[str, str]]:
    """(desde quando, o que dizer). De um acordo atrasado há meses, uma linha só."""
    r, dia = [], hoje().isoformat()
    logo = (hoje() + timedelta(days=AVISAR_ANTES)).isoformat()
    if c["situacao"] in ABERTO:
        abertas = [p for p in recebimentos(c) if p["vence"] and not p.get("pago_em")]
        atrasadas = [p for p in abertas if p["vence"] < dia]
        if atrasadas:
            p = atrasadas[0]
            mais = f" e mais {len(atrasadas) - 1}" if len(atrasadas) > 1 else ""
            r.append(
                (
                    p["vence"],
                    f"**Venceu {dizer_dia(p['vence'])} e não consta pago:** {nome(c, p)}{mais}. Já "
                    "foi pago (`pagou`)? Se não, o advogado decide o que fazer.",
                )
            )
        elif nosso_lado_paga(c) and abertas and abertas[0]["vence"] <= logo:
            p = abertas[0]
            r.append(
                (p["vence"], f"Vence {dizer_dia(p['vence'])}: {nome(c, p)}. Lembrar quem paga?")
            )
    if faltam := a_repassar(c):
        soma = reais(c["repassar"] * len(faltam))
        desde = faltam[0]["pago_em"]
        r.append(
            (
                desde,
                f"**Falta repassar R$ {soma} a {cliente}:** {c['descricao']}, recebido em "
                f"{_br(desde)}. Já repassou (`repassou`)?",
            )
        )
    elif sem_destino(c):
        desde = next(p["pago_em"] for p in recebimentos(c) if p.get("pago_em"))
        r.append(
            (
                desde,
                f"Entrou em {_br(desde)}: {c['descricao']}. Quanto é do cliente (`repassar`; 0 se "
                "foi direto a ele)?",
            )
        )
    return r


def do_caso(con: sqlite3.Connection, ator: Ator, caso_id: str) -> list[dict[str, Any]]:
    achados = _valores(con, ator, "n.caso_id = :caso", {"caso": caso_id})
    return [{"id": x["id"], "descricao": x["campos"]["descricao"], **x} for x in achados]


def ao_encerrar(con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row) -> list[str]:
    """Encerrar com dinheiro em aberto não trava, mas ninguém pode deixar de saber (R-324)."""
    e_processo = linha["tipo"] == "processo"
    faltam = [
        x["campos"]["descricao"]
        for x in _valores(con, ator, "n.caso_id = :caso", {"caso": linha["caso_id"]})
        if (not e_processo or x["campos"].get("processo") in (None, linha["id"]))
        and (
            x["campos"]["situacao"] in ABERTO or a_repassar(x["campos"]) or sem_destino(x["campos"])
        )
    ]
    if not faltam:
        return []
    nomes = "; ".join(faltam[:4]) + (f" e mais {len(faltam) - 4}" if len(faltam) > 4 else "")
    return [
        f"Encerrado com dinheiro em aberto: {nomes}. Continua na agenda e nos lembretes até ser "
        "pago e repassado, ou marcado como perdido."
    ]
