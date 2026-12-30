"""Quando um fluxo começa: a frase da pessoa vira gatilho, sem IA (R-274 a R-276, R-302).

"todo dia 5", "cliente sem notícia há 30 dias", "caso novo de família", "prazo novo de recurso". O
que não é nada disso é publicação: o nome do que o Prumo reconhece nela, ou um trecho do texto.
"""

import calendar
import re
from datetime import date, timedelta
from typing import Any

from prumo import contagem
from prumo.diario_leitor import sem_acento
from prumo.erros import Invalido
from prumo.relogio import hoje

EXEMPLOS = (
    "“toda segunda”, “todo dia 5”, “a cada 15 dias”, “último dia útil do mês”, “cliente sem "
    "notícia há 30 dias”, “processo parado há 90 dias”, “caso novo de família”, “prazo novo de "
    "recurso” ou “prazo com preparo”"
)
# peças que costumam ter preparo. Embargos de declaração e contrarrazões não têm
_RECURSO = re.compile(
    r"\b(?:recurso|recorrer|apela\w*|agravo|embargos (?:de divergencia|infringentes)|preparo)\b"
)
_SEM_PREPARO = re.compile(
    r"\b(?:ver se cabe|contrarraz\w*|contra razoes|contraminuta|impugna\w*)\b"
)

# ---------------------------------------------------------------- entender o que a pessoa disse

SEMANA = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")
_DIZER = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_EXTENSO = {
    **{"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "seis": 6, "sete": 7, "dez": 10},
    **{"quinze": 15, "vinte": 20, "trinta": 30, "quarenta e cinco": 45, "sessenta": 60},
    "noventa": 90,
}
_N = rf"(\d{{1,3}}|{'|'.join(sorted(_EXTENSO, key=len, reverse=True))})"
_TEMPO = rf"{_N} (dias?|semanas?|mes(?:es)?)"
_HA = r"(?:ha|faz|por|a) (?:mais de )?"
_DIA = r"(?:dia )?(\d{1,2})o?"
_DO_MES = r"(?: (?:do|de cada|de todo) mes)?"
_CEDO = re.compile(r"\b(?:bem |logo |de |pela |no comeco d[ao] )?(?:cedo|cedinho|manha)\b")
_UM_DIA = rf"(?:{'|'.join(SEMANA)})s?"
# parece rotina: se não der para entender, a pessoa precisa saber, em vez de virar busca no diário
_PARECE = re.compile(
    rf"^(?:todos? (?:os )?(?:dia|mes|ano)|todas? (?:as )?(?:semana|{_UM_DIA})|a cada \w+|"
    rf"de {_N} em|diari|semanal|quinzenal|mensal|anual|(?:primeiro|ultimo) dia|clientes? sem|"
    r"processos? (?:parad|sem)|casos? novos?|novos? casos?|abri\w* (?:um )?caso|"
    r"(?:prazos?|recursos?) com preparo|prazos? novos?|novos? prazos?|"
    r"(?:cri|abri)\w* (?:um )?prazo)"
)


def _numero(texto: str) -> int:
    return int(texto) if texto.isdigit() else _EXTENSO[texto]


def _em_dias(n: str, unidade: str) -> int:
    return _numero(n) * (7 if unidade[0] == "s" else 30 if unidade[0] == "m" else 1)


def entender(quando: str) -> dict[str, Any] | None:
    """O gatilho que a pessoa descreveu, ou None: então é sobre publicação que chega."""
    t = " ".join(re.sub(r"[-–,;.]+", " ", sem_acento(quando or "").lower()).split())
    t = re.sub(r"^(?:quando|ao|se) (?:houver |tiver |entrar |chegar )?", "", t)
    t = t.replace(" feiras", "").replace(" feira", "")
    t = _CEDO.sub("", t).strip()  # a tarefa já está lá quando o dia começa
    if not _PARECE.match(t):
        return None
    if re.search(r"\b\d{1,2}(?::\d\d| ?h\b| horas?\b)", t):
        raise Invalido(
            "A rotina cria o prazo interno do dia, sem hora.",
            "Tire a hora do `quando`: o prazo interno já está na lista quando o dia começa. Para "
            "a IA "
            "chamar a pessoa na hora certa, agende a conversa no aplicativo dela.",
        )
    r = _por_data(t) or _por_silencio(t) or _por_caso(t) or _por_prazo(t)
    if not r:
        raise Invalido("Não entendi de quanto em quanto tempo.", f"Diga como {EXEMPLOS}.")
    return r


def _por_data(t: str) -> dict[str, Any] | None:
    if re.fullmatch(r"(?:todos os dias|todo dia|diari\w+)(?: ut(?:il|eis))?", t):
        return {"tipo": "data", "ritmo": "util", "periodo": 1}
    if re.fullmatch(r"toda semana|semanal(?:mente)?", t):
        return {"tipo": "data", "ritmo": "semana", "dias": [0], "periodo": 7}
    if m := re.fullmatch(rf"todas? (?:as )?({_UM_DIA}(?:(?: e| as| toda| todas)* {_UM_DIA})*)", t):
        dias = sorted({i for i, d in enumerate(SEMANA) if re.search(rf"\b{d}", m[1])})
        return {"tipo": "data", "ritmo": "semana", "dias": dias, "periodo": 7}
    if re.fullmatch(r"quinzenal(?:mente)?", t):
        return {"tipo": "data", "ritmo": "cada", "n": 15, "periodo": 15}
    if m := re.fullmatch(rf"a cada {_TEMPO}|de {_N}(?: \w+)? em {_TEMPO}", t):
        n, unidade = (m[1], m[2]) if m[1] else (m[4], m[5])
        if unidade[0] == "m":
            return {"tipo": "data", "ritmo": "mes", "dias": [], "de": _numero(n), "periodo": 30}
        n = _em_dias(n, unidade)
        return {"tipo": "data", "ritmo": "cada", "n": n, "periodo": n} if n else None
    if re.fullmatch(r"todo mes|mensal(?:mente)?", t):
        return {"tipo": "data", "ritmo": "mes", "dias": [1], "de": 1, "periodo": 30}
    if m := re.fullmatch(rf"(?:todo |cada )?(primeiro|ultimo) dia(?: util)?{_DO_MES}", t):
        return {"tipo": "data", "ritmo": m[1], "periodo": 30}
    t = re.sub(r"\bprimeiro\b", "1", t)
    if re.fullmatch(
        rf"tod(?:o|os os) (?:mes )?(?:no )?dias? {_DIA}(?:(?: e)? {_DIA})*{_DO_MES}", t
    ):
        dias = sorted({int(x) for x in re.findall(r"\d+", t)})
        if all(1 <= d <= 31 for d in dias):
            return {"tipo": "data", "ritmo": "mes", "dias": dias, "de": 1, "periodo": 30}
    return None


def _por_silencio(t: str) -> dict[str, Any] | None:
    for padrao, sobre, minimo in (
        (r"clientes? sem (?:noticias?|contato|retorno|resposta)", "cliente", 7),
        (r"processos? (?:parados?|sem (?:andamento|moviment\w+|novidades?))", "processo", 15),
    ):
        if m := re.fullmatch(rf"{padrao} {_HA}{_TEMPO}", t):
            n = _em_dias(m[1], m[2])
            if n < minimo:
                raise Invalido(f"Menos de {minimo} dias enche a lista de todo mundo.")
            return {"tipo": "silencio", "sobre": sobre, "n": n}
    return None


def _por_caso(t: str) -> dict[str, Any] | None:
    m = re.fullmatch(
        r"(?:casos? novos?|novos? casos?|abri\w* (?:um )?caso(?: novo)?)"
        r"(?: (?:de|da|do|em|na|no)(?: area)?(?: de| do| da)? (.+))?",
        t,
    )
    return {"tipo": "caso", "area": m[1] or ""} if m else None


def _por_prazo(t: str) -> dict[str, Any] | None:
    if m := re.fullmatch(r"(?:prazos?|recursos?) com preparo(?: (?:de|da|do) (.+))?", t):
        return {"tipo": "prazo", "preparo": True, "de": m[1] or ""}
    m = re.fullmatch(
        r"(?:prazos? novos?|novos? prazos?|(?:cri|abri)\w* (?:um )?prazo(?: novo)?)"
        r"(?: (?:de|da|do|para)(?: a| o)? (.+))?",
        t,
    )
    return {"tipo": "prazo", "preparo": False, "de": m[1] or ""} if m else None


def recurso(descricao: str) -> bool:
    """O prazo é de recurso que costuma ter preparo?"""
    t = " ".join(re.sub(r"[-–]", " ", sem_acento(descricao).lower()).split())
    return bool(_RECURSO.search(t)) and not _SEM_PREPARO.search(t)


def serve_ao_prazo(r: dict[str, Any], campos: dict[str, Any]) -> bool:
    if r["preparo"] and campos.get("preparo") != "exigido":
        return False
    if not r["de"] or (r["de"] in ("recurso", "recursos") and recurso(campos["descricao"])):
        return True
    return r["de"] in " ".join(sem_acento(campos["descricao"]).lower().split())


def dizer(r: dict[str, Any]) -> str:
    """De volta em português: é o que a pessoa confere."""
    if r["tipo"] == "prazo":
        de = f" de “{r['de']}”" if r["de"] else ""
        return f"ao dizer que o prazo{de} tem preparo" if r["preparo"] else f"ao criar um prazo{de}"
    if r["tipo"] == "silencio":
        if r["sobre"] == "cliente":
            return f"cliente com caso em andamento e sem notícia há {r['n']} dias"
        return f"processo ativo, sem prazo aberto e sem nada novo há {r['n']} dias"
    if r["tipo"] == "caso":
        return f"ao abrir um caso{f' da área “{r["area"]}”' if r['area'] else ''}"
    match r["ritmo"]:
        case "util":
            return "todo dia útil"
        case "semana":
            return "toda semana: " + ", ".join(_DIZER[d] for d in r["dias"])
        case "cada":
            return f"a cada {r['n']} dias"
        case "primeiro" | "ultimo":
            return f"no {'primeiro' if r['ritmo'] == 'primeiro' else 'último'} dia útil do mês"
    dias = f"no dia {' e '.join(map(str, r['dias']))}" if r["dias"] else "no mesmo dia de hoje"
    return f"{dias}, {'todo mês' if r['de'] == 1 else f'a cada {r["de"]} meses'}"


# ---------------------------------------------------------------- em que dia cai


def util(d: date) -> bool:
    return not contagem.nao_util(d, [])


def cai(r: dict[str, Any], d: date, desde: date) -> bool:
    """`desde`: o dia em que a rotina começou. Nele não cai: a primeira vez é depois."""
    if d <= desde:
        return False
    match r["ritmo"]:
        case "util":
            return util(d)
        case "semana":
            return d.weekday() in r["dias"]
        case "cada":
            return (d - desde).days % r["n"] == 0
        case "primeiro":
            return util(d) and not any(util(d.replace(day=x)) for x in range(1, d.day))
    fim = calendar.monthrange(d.year, d.month)[1]
    if r["ritmo"] == "ultimo":
        return util(d) and not any(util(d.replace(day=x)) for x in range(d.day + 1, fim + 1))
    meses = (d.year - desde.year) * 12 + d.month - desde.month
    dias = r["dias"] or [desde.day]
    return meses % r["de"] == 0 and d.day in {min(x, fim) for x in dias}


def proximas(r: dict[str, Any], desde: date, quantas: int = 3) -> list[date]:
    achadas, d = [], max(desde, hoje())
    for _ in range(400 * r.get("de", 1)):
        d += timedelta(days=1)
        if cai(r, d, desde):
            achadas.append(d)
            if len(achadas) == quantas:
                break
    return achadas


def ultima(r: dict[str, Any], desde: date) -> date | None:
    """A mais recente que já chegou. Servidor desligado no dia não perde a vez."""
    d = hoje()
    while d > desde and (hoje() - d).days < 32:
        if cai(r, d, desde):
            return d
        d -= timedelta(days=1)
    return None
