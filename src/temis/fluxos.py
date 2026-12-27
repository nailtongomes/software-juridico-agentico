"""Fluxos: "quando acontecer X, abra estes passos" (R-302 a R-308).

X é uma data, um silêncio, um caso ou prazo novo, ou uma publicação que chega (`gatilhos`). Cada
passo é uma tarefa ou um prazo, com quem faz, até quando e, se for o caso, o que vem antes. O
servidor abre tudo sempre do mesmo jeito e sem IA; quem faz pode ser uma pessoa ou uma IA, e quem
decide é uma pessoa: o prazo que nasce daqui espera alguém escolher a data.
"""

import json
import logging
import re
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import re2

from temis import avisos, caderno, contagem, db, gatilhos, ias, pessoas, silencio, triagem
from temis.acesso import PODEM_VER_TUDO, Ator, clausula_visivel, exigir_decisao
from temis.diario_leitor import compilar, sem_acento
from temis.erros import ErroTemis, Invalido, NaoEncontrado, SemPermissao
from temis.ids import novo_id
from temis.relogio import agora, dizer_dia, hoje, local

DA_EQUIPE = ("socio", "controladoria")  # os demais criam só para si, por data
MAX_FLUXOS = 60
MAX_PASSOS = 12
MAX_POR_DIA = 30  # publicações por fluxo: acima disso o filtro está amplo demais
POR_PESSOA = 3  # silêncio: tarefas novas por dia, para não despejar a carteira inteira
DIAS_RECENTES = 10  # publicação mais velha, trazida na carga inicial, não dispara
DIAS_DO_ENSAIO = 90
NAO_RODOU = "fluxo não rodou"
# quanto se tem para fazer, se ninguém disser
DIAS = {"data": 0, "silencio": 3, "caso": 5, "prazo": 2, "publicacao": 2}
DO_PASSO = {
    *("o_que", "instrucoes", "quem", "dias", "antes_do_fatal", "prazo", "corridos"),
    *("em_dobro", "depois"),
}
CONTROLADOR = "controlador"
_RESPONSAVEL = {"responsavel", "o responsavel", "responsavel pelo caso", "o responsavel pelo caso"}
_CONTROLADOR = {CONTROLADOR, "quem controla", "controlador do caso", "quem controla o caso"}
# bom ou ruim depende de quem é o cliente, e isso o texto da publicação não diz (R-269)
_LADO = re2.compile(r"(?i)\b(?:(?:des)?favor[aá]ve(?:l|is))\b")
log = logging.getLogger(__name__)


# ---------------------------------------------------------------- criar e cuidar


def salvar(
    banco: Path,
    ator: Ator,
    quando: str,
    instrucoes: str = "",
    quem: str | None = None,
    quem_confere: str | None = None,
    dias: int | None = None,
    confirmar: bool = False,
    nome: str = "",
    passos: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Sem `confirmar`, só ensaia: mostra quando agiria e o que abriria.

    `passos` diz cada um; com um só, bastam `instrucoes`, `quem` e `dias`."""
    quando, instrucoes = " ".join((quando or "").split()), (instrucoes or "").strip()
    r = gatilhos.entender(quando) or {"tipo": "publicacao"}
    _exigir(ator, r)
    lado = _LADO.search(quando) if r["tipo"] == "publicacao" else None
    nome = _ate(80, nome or _nome_de(r, quando, instrucoes, passos))
    if lado:
        quando = " ".join(_LADO.sub("", quando).split())
    if not quando:
        raise Invalido("Falta o `quando`.", f"Diga como {gatilhos.EXEMPLOS}, ou o que chegou.")
    if len(quando) > 300 or len(instrucoes) > 4_000:
        raise Invalido("Ficou longo demais.", "`quando` até 300 letras; instruções até 4.000.")
    if r["tipo"] == "publicacao":
        _exigir_filtro(quando)
    with db.transacao(banco) as con:
        certos = _passos(con, ator, r, passos, instrucoes, quem, dias, nome)
        if lado:
            certos[0]["instrucoes"] = (
                f"Primeiro diga se é {lado[0].lower()} ao nosso cliente. Se não for, encerre a "
                f"tarefa dizendo isso. Se for:\n{certos[0].get('instrucoes') or ''}"
            ).strip()
        confere = _quem_confere(con, ator, quem_confere, certos)
        antigo = con.execute("SELECT * FROM fluxo WHERE nome = ?", (nome,)).fetchone()
        if antigo and antigo["criado_por"] != ator.pessoa_id and ator.papel not in DA_EQUIPE:
            raise Invalido("Já há um fluxo com este nome.", "Escolha outro `nome`.")
        mudou = not antigo or antigo["quando"] != quando
        desde = hoje().isoformat() if mudou or not antigo["ativo"] else antigo["desde"]
        d = {
            "nome": nome,
            "quando": quando,
            "tipo": r["tipo"],
            "dito": _dito(r, quando),
            "passos": _legiveis(con, certos),
            "quem_confere": confere.nome
            if confere
            else ("" if r["tipo"] == "data" else "o responsável pelo caso"),
            "ja_tem": _ja_vem_sozinho(ator, r, instrucoes or nome),
            "muda": bool(antigo),
            "confirmado": confirmar,
            "lado": lado[0].lower() if lado else "",
            **_ensaio(con, ator, r, quando, desde),
        }
        if not confirmar:
            return d
        quantos = con.execute("SELECT count(*) AS n FROM fluxo WHERE ativo").fetchone()["n"]
        if not antigo and quantos >= MAX_FLUXOS:
            raise Invalido(f"Já há {MAX_FLUXOS} fluxos.", "Pare um que não usa mais.")
        con.execute(
            "INSERT INTO fluxo VALUES (:id, :nome, :quando, :passos, :revisor, 1, :desde, :eu, "
            ":agora) ON CONFLICT (nome) DO UPDATE SET quando = :quando, passos_json = :passos, "
            "revisor_id = :revisor, desde = :desde, ativo = 1",
            {
                "id": novo_id("flu"),
                "nome": nome,
                "quando": quando,
                "passos": json.dumps(certos, ensure_ascii=False),
                "revisor": confere.pessoa_id if confere else None,
                "desde": desde,
                "eu": ator.pessoa_id,
                "agora": agora(),
            },
        )
        acao = "mudou fluxo" if antigo else "criou fluxo"
        depois = {"nome": nome, "quando": quando, "passos": d["passos"]}
        caderno.evento(con, ator, acao, None, None, depois)
    return d


def _exigir(ator: Ator, r: dict[str, Any] | None = None) -> None:
    if ator.papel == "agente":
        raise SemPermissao("Fluxo quem cria é uma pessoa.", regra="R-274")
    if r and r["tipo"] != "data" and ator.papel not in DA_EQUIPE:
        raise SemPermissao(
            "Fluxo que vale para a carteira é com a controladoria ou um sócio.",
            "Para você, dá para criar por data: “toda segunda”, “todo dia 5”.",
            regra="R-274",
        )
    exigir_decisao(ator)


def _exigir_filtro(quando: str) -> None:
    try:
        expressao = compilar(sem_acento(quando))
    except re2.error as erro:
        raise Invalido(f"`quando` inválido: {erro}.", "Use a sintaxe do RE2.") from None
    if expressao.search(""):
        raise Invalido("Isto pega qualquer publicação.", "Diga o que o texto deve conter.")


def _nome_de(r: dict[str, Any], quando: str, instrucoes: str, passos: Any) -> str:
    if r["tipo"] == "caso":
        return f"Lista: {quando}"
    if r["tipo"] in ("publicacao", "prazo") or passos or not instrucoes:
        return quando
    return _linhas(instrucoes)[0]


def _ate(letras: int, texto: str) -> str:
    """O título inteiro, ou cortado entre palavras: no meio delas, parece defeito."""
    texto = " ".join(texto.split())
    if len(texto) <= letras:
        return texto
    return texto[: letras - 1].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


_DA_CARGA = re.compile(
    r"\bcarga\b|quem esta (?:com o que|cheio|atolado|afogado|sobrecarregado)|"
    r"\b(?:equipe|pessoal|time)\b.*\b(?:cheio|atolad|afogad|sobrecarreg|trabalho)"
)


def _ja_vem_sozinho(ator: Ator, r: dict[str, Any], pedido: str) -> str:
    """Não abrir tarefa para o que o Têmis já entrega (R-406)."""
    if r["tipo"] != "data" or ator.papel not in DA_EQUIPE:
        return ""
    if not _DA_CARGA.search(pessoas.normalizar(pedido)):
        return ""
    return (
        "Isto já vem pronto, sem fluxo: na segunda, `onde_estamos` e o painel mostram quem está "
        'com o quê. Por e-mail, só na segunda: `avisos` com resumo "segunda 08:00". O fluxo só '
        "abriria uma tarefa lembrando de olhar."
    )


def _dito(r: dict[str, Any], quando: str) -> str:
    if r["tipo"] == "publicacao":
        return f"ao chegar, num caso, publicação “{quando}”"
    return gatilhos.dizer(r)


def _linhas(texto: str) -> list[str]:
    limpas = (re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", x).strip() for x in texto.splitlines())
    return [x[:200] for x in limpas if x]


# ---------------------------------------------------------------- os passos


def _passos(
    con: sqlite3.Connection,
    ator: Ator,
    r: dict[str, Any],
    passos: list[dict[str, Any]] | None,
    instrucoes: str,
    quem: str | None,
    dias: int | None,
    nome: str,
) -> list[dict[str, Any]]:
    """Os passos como ficam guardados: quem já é o id, e o que não se disse fica de fora."""
    if not passos:
        linhas = _linhas(instrucoes)
        if not linhas:
            raise Invalido("Falta o que fazer.", "Escreva em `instrucoes`, ou mande os `passos`.")
        if r["tipo"] == "caso":  # uma lista: cada linha é uma tarefa
            passos = [{"o_que": x} for x in linhas]
        else:
            passos = [{"o_que": nome, "instrucoes": "" if instrucoes == nome else instrucoes}]
    if len(passos) > MAX_PASSOS:
        raise Invalido(f"São mais de {MAX_PASSOS} passos.", "Junte os parecidos.")
    certos: list[dict[str, Any]] = []
    for n, bruto in enumerate(passos, 1):
        p = {"o_que": bruto} if isinstance(bruto, str) else dict(bruto)
        if estranhos := set(p) - DO_PASSO:
            raise Invalido(
                f"Passo {n}: não conheço {', '.join(sorted(estranhos))}.",
                f"Cada passo aceita: {', '.join(sorted(DO_PASSO))}.",
            )
        p = {k: v for k, v in p.items() if v not in (None, "", False)}
        if not str(p.get("o_que") or "").strip():
            raise Invalido(f"Passo {n}: falta `o_que`.")
        p["o_que"] = _ate(200, str(p["o_que"]))
        if not p.get("prazo") and "antes_do_fatal" not in p:
            p.setdefault("dias", DIAS[r["tipo"]] if dias is None else dias)
        _conferir_passo(n, p, r, certos)
        if escolhido := _de_quem(con, ator, r, p.get("quem") or quem):
            p["quem"] = escolhido
        else:
            p.pop("quem", None)
        if p.get("prazo") and p.get("quem") and _papel(con, p["quem"]) == "agente":
            raise Invalido(
                f"Passo {n}: prazo fica com uma pessoa.",
                "Dê à IA uma tarefa, como a minuta.",
                regra="R-06",
            )
        certos.append(p)
    return certos


def _conferir_passo(n: int, p: dict[str, Any], r: dict[str, Any], antes: list[Any]) -> None:
    for campo, teto in (("dias", 60), ("antes_do_fatal", 30)):
        v = p.get(campo, 0)
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= teto:
            raise Invalido(f"Passo {n}: `{campo}` vai de 0 a {teto} dias.")
    if len(p.get("instrucoes") or "") > 4_000:
        raise Invalido(f"Passo {n}: ficou longo demais.", "Instruções até 4.000 letras.")
    if p.get("prazo"):
        if r["tipo"] != "publicacao":
            raise Invalido(
                f"Passo {n}: prazo só nasce de publicação, que diz quando ele começa.",
                "Nos outros gatilhos, use uma tarefa com `dias`.",
                regra="R-304",
            )
        if "antes_do_fatal" in p or p.get("depois"):
            raise Invalido(f"Passo {n}: o prazo não espera outro passo nem conta para trás.")
        return
    if p.get("corridos") or p.get("em_dobro"):
        raise Invalido(f"Passo {n}: `corridos` e `em_dobro` são de passo com `prazo`.")
    if "antes_do_fatal" in p and r["tipo"] != "prazo" and not any(x.get("prazo") for x in antes):
        raise Invalido(
            f"Passo {n}: antes de qual prazo?",
            "`antes_do_fatal` pede um passo anterior com `prazo`, ou `quando` de prazo novo.",
        )
    if p.get("depois") and not any(not x.get("prazo") for x in antes):
        raise Invalido(f"Passo {n}: `depois` espera uma tarefa que venha antes dele.")


def _de_quem(con: sqlite3.Connection, ator: Ator, r: dict[str, Any], quem: Any) -> str | None:
    """O id de quem faz, `controlador`, ou None: o responsável pelo caso."""
    dito = pessoas.normalizar(str(quem or ""))
    papel = dito in _CONTROLADOR or dito in _RESPONSAVEL
    if r["tipo"] == "data":
        if papel:
            raise Invalido("Por data, não há caso.", "Diga o nome de quem faz.")
        if not quem:
            return ator.pessoa_id
    if papel or not quem:
        return CONTROLADOR if dito in _CONTROLADOR else None
    faz = avisos.como_ator(con, pessoas.resolver(con, str(quem), ator.pessoa_id))
    if faz.pessoa_id != ator.pessoa_id and ator.papel not in DA_EQUIPE:
        raise SemPermissao(
            "Você cria fluxo para si. Para um colega, é a controladoria ou um sócio.",
            "Deixe `quem` vazio, ou peça a um deles.",
            regra="R-274",
        )
    if faz.papel == "agente" and not ias.ficha(con, faz.pessoa_id):
        raise Invalido(f"Ninguém responde pela IA {faz.nome}.", regra="R-134")
    return faz.pessoa_id


def _papel(con: sqlite3.Connection, pessoa_id: str) -> str:
    x = con.execute("SELECT papel FROM pessoa WHERE id = ?", (pessoa_id,)).fetchone()
    return x["papel"] if x else ""


def _quem_confere(
    con: sqlite3.Connection, ator: Ator, quem: str | None, passos: list[dict[str, Any]]
) -> Ator | None:
    if not quem:
        return None
    confere = avisos.como_ator(con, pessoas.resolver(con, quem, ator.pessoa_id))
    if confere.papel == "agente":
        raise Invalido("Quem confere é uma pessoa.", regra="R-106")
    if any(p.get("quem") == confere.pessoa_id for p in passos):
        raise Invalido(
            "Quem faz não confere o próprio trabalho.",
            "Deixe `quem_confere` vazio: confere o responsável pelo caso.",
            regra="R-04",
        )
    return confere


def _legiveis(con: sqlite3.Connection, passos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Para a pessoa ler: nome no lugar do id e o prazo por extenso."""
    nomes, r = pessoas.nomes(con), []
    for p in passos:
        quem = p.get("quem")
        de = {None: "o responsável pelo caso", CONTROLADOR: "quem controla o caso"}
        r.append(
            {
                "o_que": p["o_que"],
                "instrucoes": p.get("instrucoes") or "",
                "quem": de.get(quem) or nomes.get(quem, "alguém que saiu"),
                "ate": _dizer_ate(p),
                "prazo": bool(p.get("prazo")),
                "depois": bool(p.get("depois")),
            }
        )
    return r


def _dizer_ate(p: dict[str, Any]) -> str:
    if p.get("prazo"):
        if not p.get("dias"):
            return "prazo com os dias que o texto trouxer"
        return f"prazo de {contagem.dizer_leitura(p['dias'], p.get('corridos'), p.get('em_dobro'))}"
    if n := p.get("antes_do_fatal"):
        return f"{n} dia{'s' * (n > 1)} úte{'is' if n > 1 else 'l'} antes do fatal".replace(
            "útel", "útil"
        )
    if "antes_do_fatal" in p:
        return "no dia do fatal"
    n = p["dias"]
    return f"em {n} dia{'s' * (n > 1)}" if n else "no mesmo dia"


# ---------------------------------------------------------------- ensaio


def _ensaio(
    con: sqlite3.Connection, ator: Ator, r: dict[str, Any], quando: str, desde: str
) -> dict[str, Any]:
    """O que ele teria feito, ou vai fazer: é o que a pessoa confere antes de valer."""
    d: dict[str, Any] = {"proximas": [], "exemplos": [], "total": 0, "olhadas": 0, "reconhece": []}
    if r["tipo"] == "data":
        d["proximas"] = [str(x) for x in gatilhos.proximas(r, date.fromisoformat(desde))]
    elif r["tipo"] == "silencio":
        achados = silencio.calados(con, r, "", ator)
        d["total"] = len(achados)
        d["exemplos"] = [{"titulo": x["titulo"], "desde": x["ultima"]} for x in achados[:5]]
    elif r["tipo"] == "prazo":
        d |= _prazos_do_ensaio(con, ator, r)
    elif r["tipo"] == "publicacao":
        d |= _publicacoes_do_ensaio(con, ator, quando)
    return d


def _desde() -> str:
    return (hoje() - timedelta(days=DIAS_DO_ENSAIO)).isoformat()


def _prazos_do_ensaio(con: sqlite3.Connection, ator: Ator, r: dict[str, Any]) -> dict[str, Any]:
    clausula, p = clausula_visivel(ator)
    achados = [
        x
        for x in con.execute(
            "SELECT n.titulo, n.campos_json, n.criada_em FROM nota n WHERE n.tipo = 'prazo' "
            f"AND n.criada_em >= :desde AND {clausula} ORDER BY n.criada_em DESC",
            {**p, "desde": _desde()},
        )
        # quem ainda não anotava o preparo não teria nenhum: mostra os que poderiam ter
        if gatilhos.serve_ao_prazo({**r, "preparo": False}, json.loads(x["campos_json"]))
        and (not r["preparo"] or gatilhos.recurso(json.loads(x["campos_json"])["descricao"]))
    ]
    return {
        "total": len(achados),
        "exemplos": [
            {"titulo": x["titulo"], "desde": local(x["criada_em"])[:10]} for x in achados[:5]
        ],
    }


def _publicacoes_do_ensaio(con: sqlite3.Connection, ator: Ator, quando: str) -> dict[str, Any]:
    """Quantas publicações dos últimos 90 dias ele teria pego, com exemplos."""
    clausula, p = clausula_visivel(ator)
    linhas = con.execute(
        "SELECT json_extract(n.campos_json, '$.teor') AS teor, "
        "json_extract(n.campos_json, '$.data') AS data, c.titulo AS caso "
        f"FROM nota n LEFT JOIN nota c ON c.id = n.caso_id WHERE n.tipo = 'publicacao' "
        f"AND json_extract(n.campos_json, '$.data') >= :desde AND {clausula} "
        "ORDER BY data DESC",
        {**p, "desde": _desde()},
    ).fetchall()
    leitura = triagem.ativas(con)
    conhecido = _nome(quando) in map(_nome, triagem.reconhece(leitura))
    pegas = [x for x in linhas if _serve(quando, x["teor"], leitura)]
    return {
        "olhadas": len(linhas),
        "total": len(pegas),
        "conhecido": conhecido,
        # nada pego costuma ser nome trocado: "liminar cassada" por "liminar revogada"
        "reconhece": [] if pegas or conhecido else triagem.reconhece(leitura),
        "exemplos": [
            {"data": x["data"], "caso": x["caso"], "trecho": " ".join(x["teor"].split())[:160]}
            for x in pegas[:3]
        ],
    }


def _serve(quando: str, teor: str, leitura: triagem.Regras) -> bool:
    """O nome de algo que o Têmis reconhece, ou um padrão (RE2) procurado onde a decisão está."""
    alvo = _nome(quando)
    if alvo in map(_nome, triagem.reconhece(leitura)):
        lida = triagem.ler(teor, leitura)
        ditos = [*lida.sinais, *lida.grupos, *([triagem.COM_PRAZO] if lida.prazos else [])]
        return alvo in map(_nome, ditos)
    # o texto vem sem acento: o filtro também, ou "réplica" não acharia nada
    return bool(compilar(sem_acento(quando)).search(triagem.para_regra(teor, leitura)))


def _nome(texto: str) -> str:
    return " ".join(sem_acento(texto).lower().split())


# ---------------------------------------------------------------- ver, parar e religar


def listar(banco: Path, ator: Ator) -> dict[str, Any]:
    if ator.papel == "agente":
        raise SemPermissao("Fluxo é com uma pessoa.", regra="R-274")
    todos = ator.papel in DA_EQUIPE
    with db.leitura(banco) as con:
        itens = []
        for x in con.execute(
            "SELECT f.*, v.nome AS quem_confere, (SELECT count(DISTINCT chave) FROM fluxo_item i "
            "WHERE i.fluxo_id = f.id) AS vezes FROM fluxo f LEFT JOIN pessoa v "
            "ON v.id = f.revisor_id WHERE :todos OR f.criado_por = :eu OR EXISTS (SELECT 1 FROM "
            "json_each(f.passos_json) p WHERE json_extract(p.value, '$.quem') = :eu) "
            "ORDER BY f.ativo DESC, f.criado_por IS NULL, f.nome",
            {"todos": todos, "eu": ator.pessoa_id},
        ):
            r = gatilhos.entender(x["quando"]) or {"tipo": "publicacao"}
            proxima = ""
            if r["tipo"] == "data" and x["ativo"]:
                seguintes = gatilhos.proximas(r, date.fromisoformat(x["desde"]), 1)
                proxima = str(next(iter(seguintes), ""))
            itens.append(
                {
                    "nome": x["nome"],
                    "quando": x["quando"],
                    "tipo": r["tipo"],
                    "dito": _dito(r, x["quando"]),
                    "passos": _legiveis(con, json.loads(x["passos_json"])),
                    "quem_confere": x["quem_confere"],
                    "ativo": bool(x["ativo"]),
                    "do_temis": not x["criado_por"],
                    "vezes": x["vezes"],
                    "proxima": proxima,
                }
            )
        return {
            "fluxos": itens,
            "reconhece": triagem.reconhece(triagem.ativas(con)) if todos else [],
            "ias": ias.em_servico(con) if todos else [],
        }


def ligar(banco: Path, ator: Ator, nome: str, ativo: bool) -> dict[str, Any]:
    _exigir(ator)
    with db.transacao(banco) as con:
        x = con.execute("SELECT * FROM fluxo WHERE nome = ?", (nome,)).fetchone()
        seu = x and (
            x["criado_por"] == ator.pessoa_id
            or ator.pessoa_id in (p.get("quem") for p in json.loads(x["passos_json"]))
        )
        if not x or not (seu or ator.papel in DA_EQUIPE):
            raise NaoEncontrado(f"Não há fluxo seu chamado “{nome}”.", "Veja a lista em `fluxos`.")
        con.execute(
            "UPDATE fluxo SET ativo = ?, desde = CASE WHEN ? AND NOT ativo THEN ? ELSE desde END "
            "WHERE id = ?",
            (int(ativo), int(ativo), hoje().isoformat(), x["id"]),
        )
        acao = "religou fluxo" if ativo else "parou fluxo"
        caderno.evento(con, ator, acao, None, None, {"nome": x["nome"]})
    fim = "está valendo" if ativo else "está parado. O que ele já abriu continua na lista"
    return {"mensagem": f"O fluxo “{x['nome']}” {fim}."}


# ---------------------------------------------------------------- o dia: por data e por silêncio


def rodar(banco: Path) -> int:
    """Uma vez por dia. Rodar de novo não repete: cada vez tem a sua chave."""
    criadas = 0
    with db.transacao(banco) as con:
        for x, r in _ativos(con, "data", "silencio"):
            con.execute("SAVEPOINT fluxo")
            try:
                criadas += _na_data(con, x, r) if r["tipo"] == "data" else _no_silencio(con, x, r)
            except Exception as erro:  # um fluxo com defeito não leva os outros
                con.execute("ROLLBACK TO fluxo")
                _nao_rodou(con, x, erro)
            con.execute("RELEASE fluxo")
    return criadas


def _ativos(con: sqlite3.Connection, *tipos: str) -> list[tuple[sqlite3.Row, dict[str, Any]]]:
    r = []
    for x in con.execute("SELECT * FROM fluxo WHERE ativo ORDER BY criado_em, nome").fetchall():
        g = gatilhos.entender(x["quando"]) or {"tipo": "publicacao"}
        if g["tipo"] in tipos:
            r.append((x, g))
    return r


def _nao_rodou(
    con: sqlite3.Connection, x: sqlite3.Row, erro: Exception, nota_id: str | None = None
) -> str:
    """Falha vira alerta, e nunca impede o que a disparou: perder a publicação custa mais."""
    if not isinstance(erro, ErroTemis):
        log.error("fluxo %s", x["id"], exc_info=erro)
    motivo = erro.mensagem if isinstance(erro, ErroTemis) else "erro interno."
    con.execute(
        "INSERT INTO evento (quando, pessoa_id, via, acao, nota_id, depois_json) "
        "VALUES (?, ?, 'extensao', ?, ?, ?)",
        (
            agora(),
            x["criado_por"],
            NAO_RODOU,
            nota_id,
            json.dumps({"fluxo": x["id"], "por": motivo}, ensure_ascii=False),
        ),
    )
    return motivo


def _na_data(con: sqlite3.Connection, x: sqlite3.Row, r: dict[str, Any]) -> int:
    dia = gatilhos.ultima(r, date.fromisoformat(x["desde"]))
    if not dia or _ja(con, x["id"], str(dia)):
        return 0
    if r["periodo"] < 28 and (aberta := _aberta(con, x["id"])):
        _marcar(con, x["id"], str(dia), 0, aberta)  # a de antes está na lista: outra só empilha
        return 0
    return len(_abrir(con, x, str(dia), {}, dia))


def _no_silencio(con: sqlite3.Connection, x: sqlite3.Row, r: dict[str, Any]) -> int:
    ja_hoje = Counter(
        v["quem"]
        for v in con.execute(
            "SELECT json_extract(n.campos_json, '$.quem') AS quem FROM fluxo_item v "
            "JOIN nota n ON n.id = v.nota_id WHERE v.fluxo_id = ? AND v.passo = 0 "
            "AND v.chave LIKE ?",
            (x["id"], f"%:{hoje()}"),
        )
    )
    primeiro, criadas = json.loads(x["passos_json"])[0], 0
    for alvo in silencio.calados(con, r, x["id"]):
        chave = f"{alvo['id']}:{hoje()}"
        if _ja(con, x["id"], chave):
            continue
        con.execute("SAVEPOINT alvo")
        try:
            onde = {
                "caso": alvo["caso"],
                "sobre": alvo["titulo"],
                "obs": f"Sem novidade desde {_br(alvo['ultima'])}/{alvo['ultima'][:4]}.",
            }
            quem, _ = _a_quem(con, primeiro, _do_caso(con, onde))
            if ja_hoje[quem.pessoa_id] < POR_PESSOA:
                criadas += len(_abrir(con, x, chave, onde, hoje()))
                ja_hoje[quem.pessoa_id] += 1
        except ErroTemis as erro:  # o responsável de um caso saiu: os outros clientes seguem
            con.execute("ROLLBACK TO alvo")
            _nao_rodou(con, x, erro)
        con.execute("RELEASE alvo")
    return criadas


# ---------------------------------------------------------------- ao chegar, ao abrir, ao registrar


def disparar(con: sqlite3.Connection, ator: Ator, pub_id: str) -> list[str]:
    """Abre os passos de cada fluxo que reconhece a publicação. Devolve o que dizer à pessoa."""
    pub = con.execute("SELECT caso_id, campos_json FROM nota WHERE id = ?", (pub_id,)).fetchone()
    campos = json.loads(pub["campos_json"])
    if not pub["caso_id"]:
        return []  # sem caso não há a quem pedir: roda quando ela ganhar um, ao receber destino
    dia = campos.get("disponibilizada_em") or campos["data"]
    if date.fromisoformat(dia) < hoje() - timedelta(days=DIAS_RECENTES):
        return []
    ditos, leitura = [], triagem.ativas(con)
    for x, _ in _ativos(con, "publicacao"):
        if _ja(con, x["id"], pub_id):
            continue
        onde = {"caso": pub["caso_id"], "origem": pub_id, "publicacao": campos}

        def pedir(x=x, onde=onde) -> list[str]:
            if not _serve(x["quando"], campos["teor"], leitura):
                return []
            if _no_ultimo_dia(con, x["id"]) >= MAX_POR_DIA:
                raise Invalido(
                    f"passou de {MAX_POR_DIA} publicações em um dia. Deixe o `quando` mais "
                    "específico."
                )
            return _abrir(con, x, pub_id, onde, hoje())

        ditos += _tentar(con, x, pedir, pub_id)
    return ditos


def ao_abrir(con: sqlite3.Connection, caso_id: str) -> list[str]:
    """As listas da casa para um caso que acabou de nascer. Devolve o que dizer à pessoa."""
    campos = _campos(con, caso_id)
    area = _nome(campos.get("area") or "")
    ditos, sem_area = [], []
    for x, r in _ativos(con, "caso"):
        if r["area"] and not area:
            sem_area.append(x["nome"])
        if r["area"] and not (area and (r["area"] in area or area in r["area"])):
            continue
        ditos += _tentar(
            con, x, lambda x=x: _abrir(con, x, caso_id, {"caso": caso_id}, hoje()), caso_id
        )
    if sem_area:
        ditos.append(
            f"O caso está sem `area`, e por isso não recebeu: {', '.join(sem_area)}. Se for o "
            "caso, crie as tarefas à mão."
        )
    return ditos


def ao_registrar_prazo(con: sqlite3.Connection, prazo_id: str) -> list[str]:
    """Prazo novo, ou que agora se sabe ter preparo. O fluxo mais específico substitui o geral."""
    prazo = con.execute("SELECT caso_id FROM nota WHERE id = ?", (prazo_id,)).fetchone()
    campos, ditos = _campos(con, prazo_id), []
    servem = [(x, r) for x, r in _ativos(con, "prazo") if gatilhos.serve_ao_prazo(r, campos)]
    proprio = any(r["preparo"] and r["de"] for _, r in servem)
    for x, r in servem:
        if (r["preparo"] and not r["de"] and proprio) or _ja(con, x["id"], prazo_id):
            continue
        onde = {"caso": prazo["caso_id"], "fatal_de": prazo_id}
        ditos += _tentar(
            con, x, lambda x=x, onde=onde: _abrir(con, x, prazo_id, onde, hoje()), prazo_id
        )
    if not campos.get("preparo") and gatilhos.recurso(campos["descricao"]):
        ditos.append(
            "Este recurso tem preparo? Pergunte e guarde em `preparo`: exigido (abre as tarefas da "
            "guia) ou dispensado (gratuidade, Fazenda Pública)."
        )
    elif campos.get("preparo") == "exigido" and not any(r["preparo"] for _, r in servem):
        ditos.append("O fluxo do preparo está parado: ninguém recebeu a tarefa da guia.")
    return ditos


def _tentar(con: sqlite3.Connection, x: sqlite3.Row, abrir: Any, nota_id: str) -> list[str]:
    con.execute("SAVEPOINT fluxo")
    try:
        feitos = abrir()
        mais = [f"e mais {len(feitos) - 3}"] if len(feitos) > 3 else []
        dito = [f"Fluxo “{x['nome']}”: {'; '.join([*feitos[:3], *mais])}."] if feitos else []
    except Exception as erro:
        con.execute("ROLLBACK TO fluxo")
        dito = [f"O fluxo “{x['nome']}” não rodou: {_nao_rodou(con, x, erro, nota_id)}"]
    con.execute("RELEASE fluxo")
    return dito


def _no_ultimo_dia(con: sqlite3.Connection, fluxo_id: str) -> int:
    desde = datetime.fromisoformat(agora()) - timedelta(days=1)
    return con.execute(
        "SELECT count(DISTINCT chave) AS n FROM fluxo_item WHERE fluxo_id = ? AND quando > ?",
        (fluxo_id, desde.isoformat(timespec="seconds")),
    ).fetchone()["n"]


# ---------------------------------------------------------------- abrir os passos


def _abrir(
    con: sqlite3.Connection, x: sqlite3.Row, chave: str, onde: dict[str, Any], dia: date
) -> list[str]:
    """Abre todos os passos, ou nenhum. Devolve o que abriu, em português.

    `onde`: caso, origem, publicacao, fatal_de (o prazo de que se conta), sobre e obs."""
    onde = _do_caso(con, onde)
    ditos, ultima = [], None
    for n, p in enumerate(json.loads(x["passos_json"])):
        quem, obs = _a_quem(con, p, onde)
        if p.get("prazo"):
            nota_id, dito, abriu = _abrir_prazo(con, x, p, onde, quem)
            onde["fatal_de"] = nota_id if abriu else onde.get("fatal_de")
        else:
            nota_id, dito = _abrir_tarefa(con, x, p, onde, quem, obs, dia, ultima)
            ultima = nota_id
        _marcar(con, x["id"], chave, n, nota_id)
        ditos.append(dito)
    return ditos


def _do_caso(con: sqlite3.Connection, onde: dict[str, Any]) -> dict[str, Any]:
    if not onde.get("caso"):
        return dict(onde)
    caso = con.execute(
        "SELECT sigiloso, campos_json FROM nota WHERE id = ?", (onde["caso"],)
    ).fetchone()
    c = json.loads(caso["campos_json"])
    dele = {"responsavel": c["responsavel"], CONTROLADOR: c.get("controlador")}
    return {**onde, **dele, "sigiloso": bool(caso["sigiloso"])}


def _a_quem(con: sqlite3.Connection, p: dict[str, Any], onde: dict[str, Any]) -> tuple[Ator, str]:
    """Quem o passo escolheu, se pode ver o caso; senão, quem responde por ele."""
    quem = p.get("quem")
    if quem == CONTROLADOR:
        quem = onde.get(CONTROLADOR)
    if not quem:
        return _na_equipe(con, onde["responsavel"]), ""
    faz = _na_equipe(con, quem)
    if not onde.get("caso") or _pode_receber(con, faz, onde["caso"], onde["sigiloso"]):
        return faz, ""
    obs = f"Iria para {faz.nome}, que não tem acesso a este caso."
    return _na_equipe(con, onde["responsavel"]), obs


def _pode_receber(con: sqlite3.Connection, quem: Ator, caso_id: str, sigiloso: bool) -> bool:
    if quem.papel == "agente":  # a IA ganha o acesso com a tarefa; a caso sigiloso, nunca
        return not sigiloso and ias.ficha(con, quem.pessoa_id) is not None
    # quem o fluxo escolheu entra na equipe do caso ao receber a tarefa (R-191)
    return avisos.enxerga(con, quem.pessoa_id, caso_id) or (
        not sigiloso and quem.papel in PODEM_VER_TUDO
    )


def _na_equipe(con: sqlite3.Connection, pessoa_id: str) -> Ator:
    quem = avisos.como_ator(con, pessoa_id)
    if not quem:
        raise Invalido("quem faria não está mais na equipe. Escolha outra pessoa ou pare o fluxo.")
    return quem


def _dono(con: sqlite3.Connection, onde: dict[str, Any], quem: Ator) -> Ator:
    """O item nasce no nome de quem sempre pode vê-lo: o responsável pelo caso, ou quem faz. Sem
    caso e feito por uma IA, no de quem responde por ela."""
    if onde.get("caso"):
        dono = _na_equipe(con, onde["responsavel"])
    elif quem.papel == "agente":
        ficha = ias.ficha(con, quem.pessoa_id)
        if not ficha:
            raise Invalido(f"ninguém responde pela IA {quem.nome}.")
        dono = _na_equipe(con, ficha["responsavel_id"])
    else:
        dono = quem
    return Ator(dono.pessoa_id, dono.nome, dono.papel, "total", "extensao")


def _abrir_tarefa(
    con: sqlite3.Connection,
    x: sqlite3.Row,
    p: dict[str, Any],
    onde: dict[str, Any],
    quem: Ator,
    obs: str,
    dia: date,
    ultima: str | None,
) -> tuple[str, str]:
    campos = {
        "o_que": f"{p['o_que']}: {onde['sobre']}" if onde.get("sobre") else p["o_que"],
        "quem": quem.pessoa_id,
        "caso": onde.get("caso"),
        "origem": onde.get("origem"),
        "depois_de": ultima if p.get("depois") else None,
    }
    if "antes_do_fatal" in p and onde.get("fatal_de"):
        campos |= {"antes_do_fatal": p["antes_do_fatal"], "origem": onde["fatal_de"]}
    else:  # sem prazo de que contar, o passo não some: fica para já
        ate = dia + timedelta(days=p.get("dias", 0))
        while not gatilhos.util(ate):
            ate += timedelta(days=1)
        campos["ate_quando"] = ate.isoformat()
    corpo = "\n\n".join(t for t in (p.get("instrucoes"), onde.get("obs"), obs) if t)
    t = caderno.registrar_em(
        con,
        _dono(con, onde, quem),
        "tarefa",
        campos,
        corpo_md=corpo,
        origem=f"fluxo {x['nome']}",
        servico=False,
    )
    ate = _campos(con, t["id"])["ate_quando"]
    return t["id"], f"“{campos['o_que']}” para {quem.nome}, {dizer_dia(ate)}"


def _abrir_prazo(
    con: sqlite3.Connection,
    x: sqlite3.Row,
    p: dict[str, Any],
    onde: dict[str, Any],
    quem: Ator,
) -> tuple[str, str, bool]:
    """O prazo entra na agenda pela data mais próxima e espera a pessoa escolher (R-304). Sem saber
    quantos dias são, não inventa: vira tarefa para hoje."""
    pub = onde["publicacao"]
    opcoes = contagem.para_escolher(con, pub, p.get("dias"), p.get("corridos"), p.get("em_dobro"))
    if ja := _de_outro_fluxo(con, onde["origem"], x["id"]):  # um prazo só, com as datas dos dois
        juntas = contagem.juntar(json.loads(ja["campos_json"])["opcoes"], opcoes)
        novos = {**contagem.da_opcao(juntas[0]), "opcoes": juntas}
        ator = _dono(con, onde, quem)
        caderno.regravar(con, ator, ja["id"], novos, f"juntou as datas do fluxo {x['nome']}")
        acompanhar(con, ator, ja["id"])
        return ja["id"], f"“{p['o_que']}” conta do prazo “{ja['titulo']}”, que já abriu", True
    if not opcoes or not pub.get("processo"):
        motivo = "o texto não diz quantos dias são" if pub.get("processo") else "falta o processo"
        falta = {
            "o_que": f"Definir o prazo: {p['o_que']}",
            "instrucoes": f"O fluxo abriria o prazo, mas {motivo}. Leia e dê destino à publicação.",
        }
        nota_id, dito = _abrir_tarefa(con, x, falta, onde, quem, "", hoje(), None)
        return nota_id, dito, False
    r = caderno.registrar_em(
        con,
        _dono(con, onde, quem),
        "prazo",
        {
            "descricao": p["o_que"],
            "processo": pub["processo"],
            "publicacao": onde["origem"],
            "responsavel": quem.pessoa_id,
            **contagem.da_opcao(opcoes[0]),
            "opcoes": opcoes,
        },
        corpo_md=p.get("instrucoes") or "",
        origem=f"fluxo {x['nome']}",
    )
    quantas = f"{len(opcoes)} datas" if len(opcoes) > 1 else "a data"
    fatal = _br(opcoes[0]["data_fatal"])
    dito = f"prazo “{p['o_que']}” para {quem.nome}, por ora {fatal}: falta escolher {quantas}"
    return r["id"], dito, True


def recontar(con: sqlite3.Connection, ator: Ator, pub_id: str) -> None:
    """O diário trouxe a data oficial: as opções ainda não escolhidas são contadas de novo."""
    pub = _campos(con, pub_id)
    for z in _propostos(con, pub_id):
        listas = [contagem.para_escolher(con, pub)]
        for x in con.execute(
            "SELECT f.passos_json, i.passo FROM fluxo_item i JOIN fluxo f ON f.id = i.fluxo_id "
            "WHERE i.nota_id = ?",
            (z["id"],),
        ).fetchall():
            passos = json.loads(x["passos_json"])
            p = passos[x["passo"]] if x["passo"] < len(passos) else {}
            if p.get("prazo") and p.get("dias"):
                quais = (p["dias"], p.get("corridos"), p.get("em_dobro"))
                listas.append(contagem.para_escolher(con, pub, *quais))
        opcoes = contagem.juntar(*listas)
        if opcoes:
            novos = {**contagem.da_opcao(opcoes[0]), "opcoes": opcoes}
            caderno.regravar(con, ator, z["id"], novos, "contou de novo pela data do diário")
            acompanhar(con, ator, z["id"])


def escolhida(con: sqlite3.Connection, ator: Ator, prazo_id: str) -> None:
    """Escolher a data é dar destino à publicação: a pessoa não faz a mesma coisa duas vezes."""
    pub_id = _campos(con, prazo_id).get("publicacao")
    if pub_id and _campos(con, pub_id).get("destino") == "nova":
        novos = {"destino": "virou_prazo", "sugestao": None}
        caderno.regravar(con, ator, pub_id, novos, "deu destino")
        avisos.visto(con, ator, pub_id)


def _propostos(con: sqlite3.Connection, pub_id: str) -> list[sqlite3.Row]:
    """Prazos desta publicação que ainda esperam a escolha da data."""
    return con.execute(
        "SELECT * FROM nota WHERE tipo = 'prazo' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.publicacao') = ? "
        "AND json_extract(campos_json, '$.opcoes') IS NOT NULL ORDER BY criada_em",
        (pub_id,),
    ).fetchall()


def _de_outro_fluxo(con: sqlite3.Connection, pub_id: str, fluxo_id: str) -> sqlite3.Row | None:
    """O geral e o específico podem pegar a mesma publicação: ela não ganha dois prazos por isso."""
    for z in _propostos(con, pub_id):
        if not con.execute(
            "SELECT 1 FROM fluxo_item WHERE nota_id = ? AND fluxo_id = ?", (z["id"], fluxo_id)
        ).fetchone():
            return z
    return None


def proposto(con: sqlite3.Connection, pub_id: str) -> sqlite3.Row | None:
    return next(iter(_propostos(con, pub_id)), None)


def desistir(con: sqlite3.Connection, ator: Ator, pub_id: str) -> int:
    """A pessoa disse que não corre prazo, ou que é a mesma de outra: o proposto sai da agenda, e
    com ele o que contava dele."""
    achados = _propostos(con, pub_id)
    for z in achados:
        for t in _abertas_de(con, z["id"]):
            caderno.arquivar_em(con, ator, t["id"], "saiu com o prazo proposto")
        caderno.arquivar_em(con, ator, z["id"], "dispensou o prazo proposto")
    return len(achados)


# ---------------------------------------------------------------- o prazo mudou, e as tarefas dele


def _abertas_de(con: sqlite3.Connection, prazo_id: str) -> list[sqlite3.Row]:
    """As tarefas abertas que contam deste prazo."""
    return con.execute(
        "SELECT * FROM nota WHERE tipo = 'tarefa' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.origem') = ? "
        "AND json_extract(campos_json, '$.antes_do_fatal') IS NOT NULL "
        "AND json_extract(campos_json, '$.situacao') != 'feito' ORDER BY criada_em, rowid",
        (prazo_id,),
    ).fetchall()


def acompanhar(con: sqlite3.Connection, ator: Ator, prazo_id: str) -> list[str]:
    """A data fatal mudou: a tarefa que conta dela muda junto (R-306)."""
    mudaram = []
    for t in _abertas_de(con, prazo_id):
        c = json.loads(t["campos_json"])
        ate = contagem.antes_do_fatal(con, prazo_id, c["antes_do_fatal"])
        if ate != c.get("ate_quando"):
            caderno.regravar(con, ator, t["id"], {"ate_quando": ate}, "acompanhou a data do prazo")
            mudaram.append(f"{t['titulo']}, {_br(ate)}")
    return [f"Mudou junto: {'; '.join(mudaram)}."] if mudaram else []


def prazo_mudou(
    con: sqlite3.Connection,
    ator: Ator,
    prazo_id: str,
    antes: dict[str, Any],
    depois: dict[str, Any],
) -> list[str]:
    ditos = []
    if antes.get("data_fatal") != depois["data_fatal"]:
        ditos = acompanhar(con, ator, prazo_id)
    if antes.get("preparo") != depois.get("preparo"):
        if antes.get("preparo") == "exigido":
            ditos += _sem_preparo(con, ator, prazo_id)
        if depois.get("preparo"):
            ditos += ao_registrar_prazo(con, prazo_id)
    return ditos


def _do_preparo(con: sqlite3.Connection, prazo_id: str) -> list[sqlite3.Row]:
    """O que os fluxos de preparo abriram para este prazo e continua aberto."""
    return [
        t
        for t in con.execute(
            "SELECT n.*, f.quando AS gatilho, f.id AS fluxo FROM fluxo_item i "
            "JOIN fluxo f ON f.id = i.fluxo_id JOIN nota n ON n.id = i.nota_id "
            "WHERE i.chave = ? AND n.arquivada = 0 "
            "AND json_extract(n.campos_json, '$.situacao') != 'feito' ORDER BY i.passo",
            (prazo_id,),
        ).fetchall()
        if (gatilhos.entender(t["gatilho"]) or {}).get("preparo")
    ]


def _sem_preparo(con: sqlite3.Connection, ator: Ator, prazo_id: str) -> list[str]:
    abertas = _do_preparo(con, prazo_id)
    for t in abertas:
        caderno.arquivar_em(con, ator, t["id"], "saiu: o recurso não tem preparo")
    for fluxo in {t["fluxo"] for t in abertas}:  # se voltar a ser exigido, abre de novo
        con.execute("DELETE FROM fluxo_item WHERE fluxo_id = ? AND chave = ?", (fluxo, prazo_id))
    return [f"Saiu da lista: {', '.join(t['titulo'] for t in abertas)}."] if abertas else []


def ao_cumprir(con: sqlite3.Connection, prazo_id: str, campos: dict[str, Any]) -> list[str]:
    """Recurso protocolado com o preparo em aberto: alerta, sem travar (R-305)."""
    if abertas := _do_preparo(con, prazo_id):
        quais = "; ".join(f"{t['titulo']} ({t['id']})" for t in abertas)
        return [
            f"O preparo continua aberto: {quais}. Confira agora se a guia foi paga: sem preparo, o "
            "recurso pode ser considerado deserto."
        ]
    if not campos.get("preparo") and gatilhos.recurso(campos["descricao"]):
        return ["Ninguém disse se este recurso tem preparo. Confira se era preciso pagar a guia."]
    return []


def dia_sem_expediente(con: sqlite3.Connection, ator: Ator, feriado_id: str) -> list[str]:
    """Feriado novo: conta de novo as datas ainda não escolhidas e diz quais prazos abertos podem
    mudar. A data que alguém escolheu, o servidor não mexe (R-310)."""
    ditos, publicacoes = [], set()
    for p in contagem.afetados(con, feriado_id):
        c = json.loads(p["campos_json"])
        if c.get("opcoes"):
            publicacoes.add(c["publicacao"])
        elif avisos.enxerga(con, ator.pessoa_id, p["id"]):
            ditos.append(
                f"Pode mudar a conta de {p['titulo']} ({p['id']}), fatal {_br(c['data_fatal'])}: "
                "confira com `contar_prazo`"
            )
    for pub_id in publicacoes:
        recontar(con, ator, pub_id)
    mais = [f"E mais {len(ditos) - 10} prazos podem mudar"] if len(ditos) > 10 else []
    return [*ditos[:10], *mais]


# ---------------------------------------------------------------- peças


def _campos(con: sqlite3.Connection, nota_id: str) -> dict[str, Any]:
    x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (nota_id,)).fetchone()
    return json.loads(x["campos_json"])


def _ja(con: sqlite3.Connection, fluxo_id: str, chave: str) -> bool:
    return bool(
        con.execute(
            "SELECT 1 FROM fluxo_item WHERE fluxo_id = ? AND chave = ?", (fluxo_id, chave)
        ).fetchone()
    )


def _aberta(con: sqlite3.Connection, fluxo_id: str) -> str | None:
    """Algo da última vez que ainda não foi feito."""
    x = con.execute(
        "SELECT n.id FROM fluxo_item v JOIN nota n ON n.id = v.nota_id WHERE v.fluxo_id = :f "
        "AND v.chave = (SELECT max(chave) FROM fluxo_item WHERE fluxo_id = :f) "
        "AND n.arquivada = 0 AND json_extract(n.campos_json, '$.situacao') != 'feito' "
        "ORDER BY v.passo LIMIT 1",
        {"f": fluxo_id},
    ).fetchone()
    return x["id"] if x else None


def _marcar(con: sqlite3.Connection, fluxo_id: str, chave: str, passo: int, nota: str) -> None:
    con.execute(
        "INSERT INTO fluxo_item VALUES (?, ?, ?, ?, ?)", (fluxo_id, chave, passo, nota, agora())
    )


def revisor(con: sqlite3.Connection, tarefa_id: str) -> str | None:
    """Quem o fluxo mandou conferir esta tarefa."""
    x = con.execute(
        "SELECT f.revisor_id FROM fluxo_item i JOIN fluxo f ON f.id = i.fluxo_id "
        "WHERE i.nota_id = ?",
        (tarefa_id,),
    ).fetchone()
    return x["revisor_id"] if x else None


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Fluxo que deixou de abrir, nos últimos 7 dias: em silêncio, ninguém daria falta."""
    desde = datetime.fromisoformat(agora()) - timedelta(days=7)
    return [
        f"O fluxo “{x['nome']}” não rodou em {_br(local(x['quando'])[:10])}"
        + (f" ({x['n']} vezes em 7 dias)" if x["n"] > 1 else "")
        + f": {x['por']}"
        for x in con.execute(
            "SELECT f.nome, count(*) AS n, max(e.quando) AS quando, "
            "json_extract(e.depois_json, '$.por') AS por "
            "FROM evento e JOIN fluxo f ON f.id = json_extract(e.depois_json, '$.fluxo') "
            "WHERE e.acao = :acao AND e.quando > :desde AND f.ativo "
            "AND (:todos OR f.criado_por = :eu) GROUP BY f.id ORDER BY f.nome",
            {
                "acao": NAO_RODOU,
                "desde": desde.isoformat(timespec="seconds"),
                "todos": ator.papel in DA_EQUIPE,
                "eu": ator.pessoa_id,
            },
        )
    ]


def _br(dia: str) -> str:
    return f"{dia[8:10]}/{dia[5:7]}"
