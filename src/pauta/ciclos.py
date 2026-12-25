"""Rotinas que se repetem: por data, por silêncio e ao abrir um caso (R-274 a R-277).

A pessoa diz em português ("todo dia 5", "cliente sem notícia há 30 dias", "caso novo de família")
e o servidor cria a tarefa, sempre do mesmo jeito e sem IA. Quem faz é quem recebe.
"""

import calendar
import json
import logging
import re
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from pauta import avisos, caderno, contagem, db, pessoas
from pauta.acesso import PODEM_VER_TUDO, Ator, clausula_visivel, exigir_decisao
from pauta.diario_leitor import sem_acento
from pauta.erros import ErroPauta, Invalido, NaoEncontrado, SemPermissao
from pauta.ids import novo_id
from pauta.relogio import agora, hoje, local

DA_EQUIPE = ("socio", "controladoria")  # os demais criam só para si, por data
MAX_CICLOS = 40
MAX_LINHAS = 12  # tarefas de uma lista ao abrir o caso
POR_PESSOA = 3  # silêncio: tarefas novas por dia, para não despejar a carteira inteira
NAO_RODOU = "rotina não rodou"
DIAS = {"data": 0, "silencio": 3, "caso": 5}  # quanto se tem para fazer, se ninguém disser
EXEMPLOS = (
    "“toda segunda”, “todo dia 5”, “a cada 15 dias”, “último dia útil do mês”, “cliente sem "
    "notícia há 30 dias”, “processo parado há 90 dias” ou “caso novo de família”"
)
log = logging.getLogger(__name__)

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
_UM_DIA = rf"(?:{'|'.join(SEMANA)})s?"
# parece rotina: se não der para entender, a pessoa precisa saber, em vez de virar busca no diário
_PARECE = re.compile(
    rf"^(?:todos? (?:os )?(?:dia|mes|ano)|todas? (?:as )?(?:semana|{_UM_DIA})|a cada \w+|"
    rf"de {_N} em|diari|semanal|quinzenal|mensal|anual|(?:primeiro|ultimo) dia|clientes? sem|"
    r"processos? (?:parad|sem)|casos? novos?|novos? casos?|abri\w* (?:um )?caso)"
)


def _numero(texto: str) -> int:
    return int(texto) if texto.isdigit() else _EXTENSO[texto]


def _em_dias(n: str, unidade: str) -> int:
    return _numero(n) * (7 if unidade[0] == "s" else 30 if unidade[0] == "m" else 1)


def entender(quando: str) -> dict[str, Any] | None:
    """O que foi pedido, ou None se não é rotina (então é regra de publicação)."""
    t = " ".join(re.sub(r"[-–,;.]+", " ", sem_acento(quando or "").lower()).split())
    t = re.sub(r"^(?:quando|ao|se) (?:houver |tiver |entrar |chegar )?", "", t)
    t = t.replace(" feiras", "").replace(" feira", "")
    if not _PARECE.match(t):
        return None
    if re.search(r"\b\d{1,2}(?::\d\d| ?h\b| horas?\b)", t):
        raise Invalido(
            "A rotina cria a tarefa do dia, sem hora.",
            "Tire a hora do `quando`. Compromisso com hora que se repete fica na agenda da pessoa.",
        )
    r = _por_data(t) or _por_silencio(t) or _por_caso(t)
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


def dizer(r: dict[str, Any]) -> str:
    """De volta em português: é o que a pessoa confere."""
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


def _util(d: date) -> bool:
    return not contagem.nao_util(d, [])


def cai(r: dict[str, Any], d: date, desde: date) -> bool:
    """`desde`: o dia em que a rotina começou. Nele não cai: a primeira vez é depois."""
    if d <= desde:
        return False
    match r["ritmo"]:
        case "util":
            return _util(d)
        case "semana":
            return d.weekday() in r["dias"]
        case "cada":
            return (d - desde).days % r["n"] == 0
        case "primeiro":
            return _util(d) and not any(_util(d.replace(day=x)) for x in range(1, d.day))
    fim = calendar.monthrange(d.year, d.month)[1]
    if r["ritmo"] == "ultimo":
        return _util(d) and not any(_util(d.replace(day=x)) for x in range(d.day + 1, fim + 1))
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


def _ultima(r: dict[str, Any], desde: date) -> date | None:
    """A mais recente que já chegou. Servidor desligado no dia não perde a vez."""
    d = hoje()
    while d > desde and (hoje() - d).days < 32:
        if cai(r, d, desde):
            return d
        d -= timedelta(days=1)
    return None


# ---------------------------------------------------------------- criar e cuidar


def _exigir(ator: Ator, r: dict[str, Any] | None = None) -> None:
    if ator.papel == "agente":
        raise SemPermissao("Rotina quem cria é uma pessoa.", regra="R-274")
    if r and r["tipo"] != "data" and ator.papel not in DA_EQUIPE:
        raise SemPermissao(
            "Rotina que vale para a carteira é com a controladoria ou um sócio.",
            "Para você, dá para criar por data: “toda segunda”, “todo dia 5”.",
            regra="R-274",
        )
    exigir_decisao(ator)


def salvar(
    banco: Path,
    ator: Ator,
    quando: str,
    instrucoes: str,
    quem: str | None = None,
    dias: int | None = None,
    confirmar: bool = False,
    nome: str = "",
) -> dict[str, Any]:
    """Sem `confirmar`, mostra quando cairia e o que pediria."""
    r = entender(quando)
    assert r
    _exigir(ator, r)
    instrucoes = (instrucoes or "").strip()
    linhas = _linhas(instrucoes)
    if not linhas:
        raise Invalido("Falta o que fazer.", "Escreva em `instrucoes`.")
    if len(instrucoes) > 4_000:
        raise Invalido("Ficou longo demais.", "Instruções até 4.000 letras.")
    if r["tipo"] == "caso" and len(linhas) > MAX_LINHAS:
        raise Invalido(f"São mais de {MAX_LINHAS} tarefas por caso.", "Junte as parecidas.")
    dias = DIAS[r["tipo"]] if dias is None else dias
    if not 0 <= dias <= 60:
        raise Invalido("O prazo da tarefa vai de 0 a 60 dias.")
    nome = " ".join((nome or (f"Lista: {quando}" if r["tipo"] == "caso" else linhas[0])).split())
    nome = nome[:80]
    with db.transacao(banco) as con:
        faz = _quem(con, ator, quem, r)
        antigo = con.execute("SELECT * FROM ciclo WHERE nome = ?", (nome,)).fetchone()
        if antigo and antigo["criado_por"] != ator.pessoa_id and ator.papel not in DA_EQUIPE:
            raise Invalido("Já há uma rotina com este nome.", "Escolha outro `nome`.")
        if con.execute("SELECT 1 FROM regra WHERE nome = ?", (nome,)).fetchone():
            raise Invalido("Já há uma regra com este nome.", "Escolha outro `nome`.")
        mudou = not antigo or antigo["quando"] != quando
        desde = hoje().isoformat() if mudou or not antigo["ativo"] else antigo["desde"]
        d = {
            "nome": nome,
            "quando": quando,
            "dito": dizer(r),
            "tipo": r["tipo"],
            "quem": faz.nome if faz else "o responsável pelo caso",
            "dias": dias,
            "tarefas": linhas if r["tipo"] == "caso" else [nome],
            "muda": bool(antigo),
            "confirmado": confirmar,
            "proximas": [],
            "hoje": [],
            "total": 0,
        }
        if r["tipo"] == "data":
            d["proximas"] = [str(x) for x in proximas(r, date.fromisoformat(desde))]
        elif r["tipo"] == "silencio":
            achados = _calados(con, r, "", ator)
            d["total"] = len(achados)
            d["hoje"] = [{"titulo": x["titulo"], "desde": x["ultima"]} for x in achados[:5]]
        if not confirmar:
            return d
        quantos = con.execute("SELECT count(*) AS n FROM ciclo WHERE ativo = 1").fetchone()["n"]
        if not antigo and quantos >= MAX_CICLOS:
            raise Invalido(f"Já há {MAX_CICLOS} rotinas.", "Pause uma que não usa mais.")
        con.execute(
            "INSERT INTO ciclo (id, nome, quando, instrucoes, quem_id, dias, desde, criado_por, "
            "criado_em) VALUES (:id, :nome, :quando, :instrucoes, :quem, :dias, :desde, :eu, "
            ":agora) ON CONFLICT (nome) DO UPDATE SET quando = :quando, instrucoes = :instrucoes, "
            "quem_id = :quem, dias = :dias, desde = :desde, ativo = 1",
            {
                "id": novo_id("cic"),
                "nome": nome,
                "quando": quando,
                "instrucoes": instrucoes,
                "quem": faz.pessoa_id if faz else None,
                "dias": dias,
                "desde": desde,
                "eu": ator.pessoa_id,
                "agora": agora(),
            },
        )
        caderno.evento(
            con,
            ator,
            "mudou rotina" if antigo else "criou rotina",
            None,
            None,
            {"nome": nome, "quando": quando, "instrucoes": instrucoes, "quem": d["quem"]},
        )
    return d


def _linhas(texto: str) -> list[str]:
    limpas = (re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", x).strip() for x in texto.splitlines())
    return [x[:200] for x in limpas if x]


def _quem(con: sqlite3.Connection, ator: Ator, quem: str | None, r: dict) -> Ator | None:
    faz = avisos.como_ator(con, pessoas.resolver(con, quem, ator.pessoa_id)) if quem else None
    if r["tipo"] == "data" and not faz:
        faz = ator
    if faz and faz.papel == "agente":
        raise Invalido(
            "IA recebe trabalho por publicação ou por tarefa de uma pessoa.",
            "Escolha uma pessoa; ela passa à IA o que quiser.",
            regra="R-274",
        )
    if faz and faz.pessoa_id != ator.pessoa_id and ator.papel not in DA_EQUIPE:
        raise SemPermissao(
            "Você cria rotina para si. Para um colega, é a controladoria ou um sócio.",
            "Deixe `quem` vazio, ou peça a um deles.",
            regra="R-274",
        )
    return faz


def listar(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    todas = ator.papel in DA_EQUIPE
    r = []
    for x in con.execute(
        "SELECT c.*, p.nome AS quem, (SELECT count(*) FROM ciclo_vez v WHERE v.ciclo_id = c.id) "
        "AS vezes FROM ciclo c LEFT JOIN pessoa p ON p.id = c.quem_id "
        "WHERE :todas OR c.criado_por = :eu OR c.quem_id = :eu ORDER BY c.ativo DESC, c.nome",
        {"todas": todas, "eu": ator.pessoa_id},
    ):
        lido = entender(x["quando"])
        quando = ""
        if lido["tipo"] == "data" and x["ativo"]:
            quando = str(next(iter(proximas(lido, date.fromisoformat(x["desde"]), 1)), ""))
        r.append({**dict(x), "dito": dizer(lido), "proxima": quando})
    return r


def ligar(con: sqlite3.Connection, ator: Ator, nome: str, ativo: bool) -> str | None:
    """Pausa ou religa. None: não há rotina com este nome."""
    x = con.execute("SELECT * FROM ciclo WHERE nome = ?", (nome,)).fetchone()
    if not x:
        return None
    _exigir(ator)
    if ator.papel not in DA_EQUIPE and ator.pessoa_id not in (x["criado_por"], x["quem_id"]):
        raise NaoEncontrado(f"Não há rotina sua chamada “{nome}”.")
    con.execute(
        "UPDATE ciclo SET ativo = ?, desde = CASE WHEN ? AND NOT ativo THEN ? ELSE desde END "
        "WHERE id = ?",
        (int(ativo), int(ativo), hoje().isoformat(), x["id"]),
    )
    acao = "religou rotina" if ativo else "pausou rotina"
    caderno.evento(con, ator, acao, None, None, {"nome": x["nome"]})
    fim = "voltou a valer" if ativo else "está parada. O que ela já pediu continua na lista"
    return f"A rotina “{x['nome']}” {fim}."


# ---------------------------------------------------------------- o dia


def rodar(banco: Path) -> int:
    """Uma vez por dia. Rodar de novo não repete: cada vez tem a sua chave."""
    criadas = 0
    with db.transacao(banco) as con:
        for x in con.execute("SELECT * FROM ciclo WHERE ativo = 1 ORDER BY criado_em").fetchall():
            con.execute("SAVEPOINT ciclo")
            try:
                r = entender(x["quando"])
                criadas += _na_data(con, x, r) if r["tipo"] == "data" else 0
                criadas += _no_silencio(con, x, r) if r["tipo"] == "silencio" else 0
            except Exception as erro:  # uma rotina com defeito não leva as outras
                con.execute("ROLLBACK TO ciclo")
                _nao_rodou(con, x, erro)
            con.execute("RELEASE ciclo")
    return criadas


def _nao_rodou(con: sqlite3.Connection, x: sqlite3.Row, erro: Exception) -> str:
    if not isinstance(erro, ErroPauta):
        log.exception("rotina %s", x["id"], exc_info=erro)
    motivo = erro.mensagem if isinstance(erro, ErroPauta) else "erro interno."
    robo = Ator(x["criado_por"], "", "socio", "total", "extensao")
    caderno.evento(con, robo, NAO_RODOU, None, None, {"ciclo": x["id"], "por": motivo})
    return motivo


def _na_data(con: sqlite3.Connection, x: sqlite3.Row, r: dict[str, Any]) -> int:
    dia = _ultima(r, date.fromisoformat(x["desde"]))
    if not dia or _ja(con, x, str(dia)):
        return 0
    if r["periodo"] < 28 and (aberta := _aberta(con, x)):
        _marcar(con, x, str(dia), aberta)  # a de antes continua na lista: outra igual só empilha
        return 0
    quem = _na_equipe(con, x["quem_id"])
    corpo = x["instrucoes"] if x["instrucoes"] != x["nome"] else ""
    _tarefa(con, x, str(dia), quem, {"o_que": x["nome"]}, corpo, dia)
    return 1


def _no_silencio(con: sqlite3.Connection, x: sqlite3.Row, r: dict[str, Any]) -> int:
    ja_hoje = Counter(
        v["quem"]
        for v in con.execute(
            "SELECT json_extract(n.campos_json, '$.quem') AS quem FROM ciclo_vez v "
            "JOIN nota n ON n.id = v.tarefa_id WHERE v.ciclo_id = ? AND v.chave LIKE ?",
            (x["id"], f"%:{hoje()}"),
        )
    )
    criadas = 0
    for alvo in _calados(con, r, x["id"]):
        chave = f"{alvo['id']}:{hoje()}"
        if _ja(con, x, chave):
            continue
        con.execute("SAVEPOINT alvo")
        try:
            quem, obs = _a_quem(con, x, alvo)
            if ja_hoje[quem.pessoa_id] < POR_PESSOA:
                campos = {"o_que": f"{x['nome']}: {alvo['titulo']}", "caso": alvo["caso"]}
                dito = f"{_br(alvo['ultima'])}/{alvo['ultima'][:4]}"
                corpo = f"{x['instrucoes']}\n\nSem novidade desde {dito}.{obs}"
                _tarefa(con, x, chave, quem, campos, corpo, hoje(), alvo["responsavel"])
                ja_hoje[quem.pessoa_id] += 1
                criadas += 1
        except ErroPauta as erro:  # o responsável de um caso saiu: os outros clientes seguem
            con.execute("ROLLBACK TO alvo")
            _nao_rodou(con, x, erro)
        con.execute("RELEASE alvo")
    return criadas


def _a_quem(con: sqlite3.Connection, x: sqlite3.Row, alvo: dict[str, Any]) -> tuple[Ator, str]:
    """Quem a rotina escolheu, se pode ver o caso; senão, quem responde por ele."""
    if not x["quem_id"]:
        return _na_equipe(con, alvo["responsavel"]), ""
    quem = _na_equipe(con, x["quem_id"])
    if _pode_receber(con, quem, alvo):
        return quem, ""
    obs = f"\n\nIria para {quem.nome}, que não tem acesso a este caso."
    return _na_equipe(con, alvo["responsavel"]), obs


def _pode_receber(con: sqlite3.Connection, quem: Ator, alvo: dict[str, Any]) -> bool:
    return avisos.enxerga(con, quem.pessoa_id, alvo["caso"]) or (
        not alvo["sigiloso"] and quem.papel in PODEM_VER_TUDO
    )


_FEITA = (  # a tarefa desta rotina, sobre este alvo: feita conta como notícia; aberta, espera
    "(SELECT max(CASE WHEN json_extract(t.campos_json, '$.situacao') = 'feito' "
    "THEN t.atualizada_em ELSE '9999' END) FROM ciclo_vez v JOIN nota t ON t.id = v.tarefa_id "
    "WHERE v.ciclo_id = :ciclo AND t.arquivada = 0 AND substr(v.chave, 1, length({0})) = {0})"
)


def _calados(
    con: sqlite3.Connection, r: dict[str, Any], ciclo_id: str, ator: Ator | None = None
) -> list[dict[str, Any]]:
    """Clientes sem notícia ou processos parados, do mais antigo ao mais novo.

    `ator`: na prévia, só o que a pessoa vê. No dia, o robô olha tudo e a tarefa nasce no caso."""
    clausula, p = clausula_visivel(ator) if ator else ("n.arquivada = 0", {})
    corte = (hoje() - timedelta(days=r["n"])).isoformat()
    if r["sobre"] == "cliente":
        sql = (
            "SELECT k.id, k.titulo, n.id AS caso, n.sigiloso, "
            "json_extract(n.campos_json, '$.responsavel') AS responsavel, "
            "max(n.criada_em, coalesce((SELECT max(json_extract(m.campos_json, "
            "'$.enviada_em')) FROM nota m WHERE m.tipo = 'noticia' AND m.arquivada = 0 AND "
            "json_extract(m.campos_json, '$.cliente') = k.id), ''), "
            f"coalesce({_FEITA.format('k.id')}, '')) AS ultima "
            "FROM nota n JOIN nota k ON k.id = json_extract(n.campos_json, '$.cliente') "
            "WHERE n.tipo = 'caso' AND k.arquivada = 0 "
            f"AND json_extract(n.campos_json, '$.situacao') = 'ativo' AND {clausula} "
            "ORDER BY n.sigiloso, n.rowid DESC"
        )
    else:
        sql = (
            "SELECT n.id, n.titulo || ' · ' || c.titulo AS titulo, c.id AS caso, c.sigiloso, "
            "json_extract(c.campos_json, '$.responsavel') AS responsavel, "
            "max(n.atualizada_em, coalesce((SELECT max(b.criada_em) FROM nota b WHERE "
            "b.caso_id = c.id AND b.tipo IN ('publicacao', 'prazo', 'documento', 'chegada') "
            "AND coalesce(json_extract(b.campos_json, '$.processo'), n.id) = n.id), ''), "
            f"coalesce({_FEITA.format('n.id')}, '')) AS ultima "
            "FROM nota n JOIN nota c ON c.id = n.caso_id WHERE n.tipo = 'processo' "
            "AND json_extract(n.campos_json, '$.situacao') = 'ativo' "
            "AND json_extract(c.campos_json, '$.situacao') = 'ativo' "
            "AND coalesce(json_extract(n.campos_json, '$.proxima_revisao'), '') < :hoje "
            "AND NOT EXISTS (SELECT 1 FROM nota z WHERE z.tipo = 'prazo' AND z.arquivada = 0 "
            "AND json_extract(z.campos_json, '$.processo') = n.id AND "
            "json_extract(z.campos_json, '$.situacao') NOT IN ('cumprido', 'dispensado', "
            f"'perdido')) AND {clausula}"
        )
    linhas = con.execute(sql, {**p, "ciclo": ciclo_id, "hoje": hoje().isoformat()})
    achados: dict[str, dict[str, Any]] = {}
    for (
        x
    ) in linhas:  # cliente com vários casos é um só: vale a notícia mais nova, no caso mais novo
        a = achados.setdefault(x["id"], {**dict(x), "ultima": ""})
        a["ultima"] = max(a["ultima"], x["ultima"][:10])
    return sorted((x for x in achados.values() if x["ultima"] <= corte), key=lambda x: x["ultima"])


# ---------------------------------------------------------------- caso novo


def ao_abrir(con: sqlite3.Connection, caso_id: str) -> list[str]:
    """As listas da casa para um caso que acabou de nascer. Devolve o que dizer à pessoa."""
    caso = con.execute("SELECT * FROM nota WHERE id = ?", (caso_id,)).fetchone()
    campos = json.loads(caso["campos_json"])
    area = _limpo(campos.get("area"))
    ditos, sem_area = [], []
    for x in con.execute("SELECT * FROM ciclo WHERE ativo = 1 ORDER BY criado_em").fetchall():
        r = entender(x["quando"])
        if r["tipo"] != "caso":
            continue
        if r["area"] and not area:
            sem_area.append(x["nome"])
        if r["area"] and not (area and (r["area"] in area or area in r["area"])):
            continue
        con.execute("SAVEPOINT ciclo")
        try:
            dono = campos["responsavel"]
            alvo = {"caso": caso_id, "sigiloso": bool(caso["sigiloso"]), "responsavel": dono}
            quem, obs = _a_quem(con, x, alvo)
            tarefas = _linhas(x["instrucoes"])
            for n, linha in enumerate(tarefas):
                dados = {"o_que": linha, "caso": caso_id}
                _tarefa(con, x, f"{caso_id}:{n}", quem, dados, obs.strip(), hoje(), dono)
            ditos.append(f"“{x['nome']}”: {len(tarefas)} tarefa(s) para {quem.nome}.")
        except Exception as erro:  # a lista falhou, o caso não
            con.execute("ROLLBACK TO ciclo")
            ditos.append(f"A rotina “{x['nome']}” não rodou: {_nao_rodou(con, x, erro)}")
        con.execute("RELEASE ciclo")
    if sem_area:
        ditos.append(
            f"O caso está sem `area`, e por isso não recebeu: {', '.join(sem_area)}. Se for o "
            "caso, crie as tarefas à mão."
        )
    return ditos


def _limpo(texto: str | None) -> str:
    return " ".join(sem_acento(texto or "").lower().split())


# ---------------------------------------------------------------- peças


def _na_equipe(con: sqlite3.Connection, pessoa_id: str) -> Ator:
    quem = avisos.como_ator(con, pessoa_id)
    if not quem:
        raise Invalido("quem faria não está mais na equipe. Escolha outra pessoa ou pause.")
    return quem


def _ja(con: sqlite3.Connection, x: sqlite3.Row, chave: str) -> bool:
    return bool(
        con.execute(
            "SELECT 1 FROM ciclo_vez WHERE ciclo_id = ? AND chave = ?", (x["id"], chave)
        ).fetchone()
    )


def _aberta(con: sqlite3.Connection, x: sqlite3.Row) -> str | None:
    ultima = con.execute(
        "SELECT n.id, n.arquivada, json_extract(n.campos_json, '$.situacao') AS situacao "
        "FROM ciclo_vez v JOIN nota n ON n.id = v.tarefa_id WHERE v.ciclo_id = ? "
        "ORDER BY v.chave DESC LIMIT 1",
        (x["id"],),
    ).fetchone()
    aberta = ultima and not ultima["arquivada"] and ultima["situacao"] != "feito"
    return ultima["id"] if aberta else None


def _marcar(con: sqlite3.Connection, x: sqlite3.Row, chave: str, tarefa_id: str) -> None:
    con.execute("INSERT INTO ciclo_vez VALUES (?, ?, ?, ?)", (x["id"], chave, tarefa_id, agora()))


def _tarefa(
    con: sqlite3.Connection,
    x: sqlite3.Row,
    chave: str,
    quem: Ator,
    campos: dict[str, Any],
    corpo: str,
    dia: date,
    dono_id: str = "",
) -> None:
    """Nasce no nome de quem sempre pode vê-la: o responsável pelo caso, ou quem faz."""
    dono = _na_equipe(con, dono_id) if dono_id else quem
    dono = Ator(dono.pessoa_id, dono.nome, dono.papel, "total", "extensao")
    ate = dia + timedelta(days=x["dias"])
    while not _util(ate):
        ate += timedelta(days=1)
    t = caderno.registrar_em(
        con,
        dono,
        "tarefa",
        {**campos, "quem": quem.pessoa_id, "ate_quando": ate.isoformat()},
        corpo_md=corpo,
        origem=f"rotina {x['nome']}",
    )
    _marcar(con, x, chave, t["id"])


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Rotina que deixou de pedir, nos últimos 7 dias: em silêncio, ninguém daria falta."""
    desde = datetime.fromisoformat(agora()) - timedelta(days=7)
    return [
        f"A rotina “{x['nome']}” não rodou em {_br(local(x['quando'])[:10])}: {x['por']}"
        for x in con.execute(
            "SELECT c.nome, max(e.quando) AS quando, json_extract(e.depois_json, '$.por') AS por "
            "FROM evento e JOIN ciclo c ON c.id = json_extract(e.depois_json, '$.ciclo') "
            "WHERE e.acao = :acao AND e.quando > :desde AND c.ativo = 1 "
            "AND (:todas OR c.criado_por = :eu) GROUP BY c.id ORDER BY c.nome",
            {
                "acao": NAO_RODOU,
                "desde": desde.isoformat(timespec="seconds"),
                "todas": ator.papel in DA_EQUIPE,
                "eu": ator.pessoa_id,
            },
        )
    ]


def _br(dia: str) -> str:
    return f"{dia[8:]}/{dia[5:7]}"
