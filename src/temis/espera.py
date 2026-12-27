"""Mudança grande espera 48 horas (R-387 a R-389).

O sistema não adivinha a intenção de ninguém. Quatro atos, que machucam alguém e custam a voltar,
começam a valer depois de uma contagem: quem é atingido e os outros sócios são avisados na hora, e
qualquer um deles segura com um toque. Quem pediu pode desistir. Outra pessoa pode liberar já, para
o caso legítimo que tem pressa.

Cortar o acesso de quem não é sócio não passa por aqui: uma demissão não espera.
"""

import json
import re
import sqlite3
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from temis import contagem, db, pessoas, recados
from temis.acesso import Ator, exigir_decisao, por_onde
from temis.erros import Conflito, ErroTemis, Invalido, NaoEncontrado, SemPermissao
from temis.ids import novo_id
from temis.relogio import FUSO, agora, dizer_dia, local

HORAS = timedelta(hours=48)
ABRE, FECHA = time(9), time(18)
REFEITO = timedelta(days=7)  # quem pediu mexeu no acesso da pessoa neste prazo: ela só segura
DADOS_VALEM = timedelta(days=7)  # liberado levar os dados, a pessoa tem uma semana para pedir
PEDIU = "pediu mudança grande"

# ato → o que fazer quando a contagem acaba. Cada serviço registra o seu
FAZER: dict[str, Callable[[sqlite3.Connection, Ator, str, dict[str, Any]], str | None]] = {}


def faz(ato: str) -> Callable[..., Any]:
    def guardar(funcao: Any) -> Any:
        FAZER[ato] = funcao
        return funcao

    return guardar


class Espera(Conflito):
    """O ato não foi feito: começou a contar, e o registro disso fica mesmo com a recusa."""

    codigo = "espera"


# ---------------------------------------------------------------- até quando


def ate(con: sqlite3.Connection, momento: str | None = None) -> str:
    """48 horas, sempre com um dia inteiro de expediente no meio e nunca acabando em dia parado: o
    que se pede na sexta à noite não acontece antes de alguém abrir o escritório."""
    comeco = datetime.fromisoformat(momento or agora()).astimezone(FUSO)
    fim = comeco + HORAS
    feriados = contagem.feriados_de(con, None)

    def util(d: date) -> bool:
        return not contagem.nao_util(d, feriados)

    d, inteiro = comeco.date(), False
    while d <= fim.date():
        abre, fecha = (datetime.combine(d, h, FUSO) for h in (ABRE, FECHA))
        inteiro = inteiro or (util(d) and comeco <= abre and fecha <= fim)
        d += timedelta(days=1)
    if not inteiro or not util(fim.date()):
        d = fim.date()
        while not util(d):
            d += timedelta(days=1)
        fim = datetime.combine(d, FECHA, FUSO)
    return fim.astimezone(datetime.fromisoformat(agora()).tzinfo).isoformat(timespec="seconds")


def dizer_quando(vale_em: str) -> str:
    aqui = local(vale_em)
    return f"{dizer_dia(aqui)}, às {int(aqui[11:13])}h" + ("" if aqui[14:] == "00" else aqui[14:])


@faz("dados")
def _dos_dados(con: sqlite3.Connection, ator: Ator, alvo: str, dados: dict[str, Any]) -> str:
    return f"{ator.nome} já pode pedir de novo, por {DADOS_VALEM.days} dias."


# ---------------------------------------------------------------- começar


def quem_segura(
    con: sqlite3.Connection, ator: Ator, atingido: str | None, controladoria: bool = False
) -> list[str]:
    """Os outros sócios e a pessoa atingida que já trabalham no Têmis. Quem nunca entrou não tem
    como segurar: num escritório que ainda se monta, a contagem só atrapalharia."""
    papeis = ("socio", "controladoria") if controladoria else ("socio",)
    return [
        x["id"]
        for x in con.execute(
            f"""SELECT id FROM pessoa p WHERE ativo = 1 AND papel != 'agente' AND id != ?
            AND (papel IN ({", ".join("?" * len(papeis))}) OR id = ?)
            AND (EXISTS (SELECT 1 FROM evento e WHERE e.pessoa_id = p.id)
              OR EXISTS (SELECT 1 FROM token t WHERE t.pessoa_id = p.id
                         AND t.ultimo_uso IS NOT NULL))
            ORDER BY nome""",
            (ator.pessoa_id, *papeis, atingido),
        )
    ]


def comecar(
    con: sqlite3.Connection,
    ator: Ator,
    ato: str,
    alvo: str,
    frase: str,
    quem: list[str],
    dados: dict[str, Any] | None = None,
    fora: str = "",
    texto: str = "",
) -> str:
    """Abre a contagem, avisa quem pode segurar e devolve o que dizer a quem pediu."""
    ja = con.execute(
        "SELECT * FROM espera WHERE ato = ? AND alvo = ? AND pedido_por = ? "
        "AND situacao = 'contando'",
        (ato, alvo, ator.pessoa_id),
    ).fetchone()
    nomes = pessoas.nomes(con)
    if ja and ja["frase"] == frase:
        return f"Já estava contando: {frase} vale a partir de {dizer_quando(ja['vale_em'])}."
    if ja:  # o pedido mudou: a contagem recomeça, para ninguém ser pego pelo texto velho
        _fechar(con, ja["id"], "desistiu", ator.pessoa_id, "trocou por outro pedido")
    i, fim = novo_id("esp"), ate(con)
    con.execute(
        "INSERT INTO espera (id, ato, alvo, frase, fora, dados, quem, pedido_por, papel, via, "
        "agente, criada_em, vale_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            *(i, ato, alvo, frase, fora or frase, json.dumps(dados or {}, ensure_ascii=False)),
            *(json.dumps(quem), ator.pessoa_id, ator.papel, ator.via, ator.agente or None),
            *(agora(), fim),
        ),
    )
    recados.anotar(con, ator, PEDIU, {"espera": i, "frase": frase, "vale_em": fim})
    aviso = texto or (
        f"{ator.nome} pediu para {fora or frase}. Vale a partir de {dizer_quando(fim)}. Você pode "
        "segurar: diga à sua IA “segura”, ou abra a sua lista no Têmis."
    )
    for p in quem:
        recados.avisar(
            con,
            ator,
            p,
            aviso,
            para_email=recados.email_de(con, p),
            so_email=True,  # na lista aparece a própria contagem, com o botão
        )
    avisados = _e([nomes[p] for p in quem])
    sem = [nomes[p] for p in quem if not recados.email_de(con, p)]
    mudos = f" Sem e-mail no cadastro, só vê ao abrir: {_e(sem)}." if sem else ""
    return (
        f"Mudança grande: {frase} vale a partir de {dizer_quando(fim)}. Avisei {avisados}: quem "
        f"recebeu pode segurar ou liberar antes.{mudos} Mudou de ideia? `pendencias` com {i} e "
        "“desistir”."
    )


def exigir_dados(con: sqlite3.Connection, ator: Ator) -> None:
    """Levar tudo embora: conta uma vez, e depois vale por uma semana."""
    outros = quem_segura(con, ator, None)
    if not outros:
        return
    desde = (datetime.fromisoformat(agora()) - DADOS_VALEM).isoformat(timespec="seconds")
    if con.execute(
        "SELECT 1 FROM espera WHERE ato = 'dados' AND pedido_por = ? AND situacao = 'feita' "
        "AND decidida_em > ?",
        (ator.pessoa_id, desde),
    ).fetchone():
        return
    _recusar(
        lambda c: comecar(
            c, ator, "dados", ator.pessoa_id, "levar todos os dados do escritório", outros
        ),
        "Quando valer, peça de novo: sai na hora, por uma semana. Os dados de um cliente só não "
        "esperam.",
        "R-387",
    )


def _recusar(abrir: Callable[[sqlite3.Connection], str], passo: str, regra: str) -> None:
    """Quem chama está no meio de uma gravação que vai ser desfeita: a contagem se grava depois."""
    erro = Espera("Isto espera o ok de outra pessoa.", passo, regra=regra)

    def gravar(con: sqlite3.Connection) -> None:
        erro.mensagem = abrir(con)
        erro.args = (erro.mensagem,)

    erro.ao_recusar = gravar
    raise erro


# ---------------------------------------------------------------- ver


def _dizer(x: sqlite3.Row, de: str) -> str:
    if x["ato"] == "serie":
        return (
            f"{de} já encerrou ou tirou {EM_SERIE} itens de outras pessoas em uma hora. Os "
            "próximos esperam o ok de alguém"
        )
    return f"{de} pediu para {x['frase']}. Vale a partir de {dizer_quando(x['vale_em'])}"


def abertas(con: sqlite3.Connection, ator: Ator, desde: int = 0) -> list[dict[str, Any]]:
    """As contagens que a pessoa pode segurar e as que ela pediu; com `desde`, só as pedidas depois
    daquela linha do histórico."""
    nomes = pessoas.nomes(con)
    return [
        {
            "id": x["id"],
            "ato": x["ato"],
            "frase": x["frase"],
            "fora": x["fora"],
            "de": nomes.get(x["pedido_por"], ""),
            "por_onde": por_onde(x["via"], x["agente"]),
            "pedido_em": x["criada_em"],
            "vale_em": x["vale_em"],
            "quando": dizer_quando(x["vale_em"]),
            "texto": _dizer(x, nomes.get(x["pedido_por"], "Alguém")),
            "minha": x["pedido_por"] == ator.pessoa_id,
            "avisados": [nomes.get(p, "") for p in json.loads(x["quem"])],
        }
        for x in con.execute(
            "SELECT * FROM espera WHERE situacao = 'contando' AND (pedido_por = :eu "
            "OR EXISTS (SELECT 1 FROM json_each(quem) WHERE value = :eu)) "
            "AND (:desde = 0 OR id IN (SELECT json_extract(depois_json, '$.espera') FROM evento "
            "WHERE id > :desde AND acao = :pediu)) ORDER BY vale_em",
            {"eu": ator.pessoa_id, "desde": desde, "pediu": PEDIU},
        )
    ]


# ---------------------------------------------------------------- responder

# na dúvida entre segurar e liberar, segura: "pode segurar" não é um "pode"
SEGURAR = re.compile(r"\b(segur|nao\b|pare\b|para\b|espere|impe[dc]|bloque|recus|discord)")
DESISTIR = re.compile(r"\b(desist|cancel|esquec)")
LIBERAR = re.compile(r"\b(pode|liber|sim\b|ok\b|concord|autoriz|sig[ao]|segu[ie])")


def responder(banco: Path, ator: Ator, ident: str, resposta: str) -> dict[str, Any]:
    """Segurar é de qualquer um que foi avisado; liberar antes, também, menos de quem pediu."""
    dito = pessoas.normalizar(resposta or "")
    ditos = (("nao", SEGURAR), ("desistir", DESISTIR), ("sim", LIBERAR))
    quer = next((nome for nome, x in ditos if x.search(dito)), "")
    if not quer:
        raise Invalido(
            "Responda “segurar” ou “pode seguir”; quem pediu, “desistir”.",
            "Pergunte à pessoa, em uma frase.",
            regra="R-388",
        )
    if ator.escopo == "leitura" or ator.papel == "agente":
        raise SemPermissao("Quem decide isto é uma pessoa.", regra="R-388")
    with db.transacao(banco) as con:
        x = con.execute("SELECT * FROM espera WHERE id = ?", (ident,)).fetchone()
        meu = x and x["pedido_por"] == ator.pessoa_id
        if not x or not (meu or ator.pessoa_id in json.loads(x["quem"])):
            raise NaoEncontrado("Não encontrei este pedido.", "Veja `pendencias`, sem id.")
        if x["situacao"] != "contando":
            raise Conflito(f"Já se resolveu: {_no_que_deu(con, x)}.")
        if meu:
            if quer == "sim":
                raise SemPermissao(
                    "Quem pediu não libera o próprio pedido.",
                    "Fale com quem foi avisado, ou espere a contagem.",
                    regra="R-388",
                )
            _fechar(con, ident, "desistiu", ator.pessoa_id)
            _contar(con, ator, x, f"{ator.nome} desistiu de {x['frase']}.")
            return {"id": ident, "mensagem": f"Pronto: não vamos {x['frase']}. Avisei a todos."}
        if quer == "sim":
            exigir_decisao(ator)
            _convite_recente(con, ator, x)
            feito = _executar(con, x, ator)
            return {"id": ident, "mensagem": feito}
        _fechar(con, ident, "segurada", ator.pessoa_id, resposta)
        _contar(
            con, ator, x, f"{ator.nome} segurou: {x['frase']} não vai acontecer. Conversem antes."
        )
    return {
        "id": ident,
        "mensagem": f"Segurei: {x['frase']} não vai acontecer. Avisei {_nome(banco, x)} e os "
        "outros. Vale conversar com quem pediu.",
    }


def _convite_recente(con: sqlite3.Connection, ator: Ator, x: sqlite3.Row) -> None:
    """Quem pediu não pode entrar no nome de quem liberaria, por um convite ou por um e-mail que
    trocou, e liberar no lugar dele."""
    desde = (datetime.fromisoformat(x["criada_em"]) - REFEITO).isoformat(timespec="seconds")
    if con.execute(
        "SELECT 1 FROM evento WHERE pessoa_id = ? AND quando >= ? AND json_extract(depois_json, "
        "'$.pessoa') = ? AND (acao = 'convidou' OR (acao = 'mudou na equipe' "
        "AND json_extract(depois_json, '$.email') IS NOT NULL))",
        (x["pedido_por"], desde, ator.pessoa_id),
    ).fetchone():
        raise SemPermissao(
            "O seu acesso foi refeito há pouco por quem pediu isto: liberar antes, só outra "
            "pessoa. Segurar, você pode.",
            "Ninguém precisa fazer nada: a contagem segue.",
            regra="R-388",
        )


def _nome(banco: Path, x: sqlite3.Row) -> str:
    with db.leitura(banco) as con:
        return pessoas.nomes(con).get(x["pedido_por"], "quem pediu")


def _e(nomes: list[str]) -> str:
    return " e ".join([", ".join(nomes[:-1]), nomes[-1]]) if len(nomes) > 1 else "".join(nomes)


def _no_que_deu(con: sqlite3.Connection, x: sqlite3.Row) -> str:
    por = pessoas.nomes(con).get(x["decidida_por"] or "", "")
    return {
        "segurada": f"{por} segurou",
        "desistiu": "o pedido foi retirado",
        "feita": f"{por} liberou, e foi feito" if por else "a contagem acabou, e foi feito",
        "falhou": f"não deu para fazer ({x['motivo']})",
    }[x["situacao"]]


def _fechar(
    con: sqlite3.Connection, ident: str, situacao: str, por: str | None, motivo: str = ""
) -> None:
    con.execute(
        "UPDATE espera SET situacao = ?, decidida_por = ?, decidida_em = ?, motivo = ? "
        "WHERE id = ?",
        (situacao, por, agora(), motivo or None, ident),
    )


def perdeu_o_sentido(con: sqlite3.Connection, ator: Ator, pessoa_id: str) -> None:
    """A pessoa saiu da equipe: o que se contava sobre ela já se resolveu ou passa na hora."""
    for x in con.execute(
        "SELECT id FROM espera WHERE situacao = 'contando' AND alvo = ? "
        "AND ato IN ('passar', 'equipe', 'saida')",
        (pessoa_id,),
    ).fetchall():
        _fechar(con, x["id"], "desistiu", ator.pessoa_id, "a pessoa saiu da equipe")


def _contar(con: sqlite3.Connection, ator: Ator | None, x: sqlite3.Row, texto: str) -> None:
    """O que deu, a quem pediu e a todos os que tinham sido avisados."""
    recados.anotar(con, ator, "decidiu mudança grande", {"espera": x["id"], "texto": texto})
    for p in {x["pedido_por"], *json.loads(x["quem"])}:
        recados.avisar(con, ator, p, texto)


# ---------------------------------------------------------------- acontecer


def _executar(con: sqlite3.Connection, x: sqlite3.Row, liberou: Ator | None = None) -> str:
    """Faz o que foi pedido, em nome de quem pediu. Não deu: diz por quê, a todos."""
    por = con.execute(
        "SELECT nome, papel, ativo FROM pessoa WHERE id = ?", (x["pedido_por"],)
    ).fetchone()
    cortado = con.execute(
        "SELECT 1 FROM evento WHERE acao = 'tirou o acesso' AND quando >= ? "
        "AND json_extract(depois_json, '$.pessoa') = ?",
        (x["criada_em"], x["pedido_por"]),
    ).fetchone()
    motivo, feito = "", ""
    if not por["ativo"] or cortado or por["papel"] != x["papel"]:
        motivo = f"o acesso de {por['nome']} mudou no meio da contagem"
    else:
        pediu = Ator(
            x["pedido_por"], por["nome"], por["papel"], "total", x["via"], x["agente"] or ""
        )
        con.execute("SAVEPOINT ato")
        try:
            fazer = FAZER.get(x["ato"])
            feito = (fazer(con, pediu, x["alvo"], json.loads(x["dados"])) or "") if fazer else ""
        except ErroTemis as erro:
            con.execute("ROLLBACK TO ato")
            motivo = erro.mensagem.rstrip(".")
        finally:
            con.execute("RELEASE ato")
    quem = liberou.pessoa_id if liberou else None
    if motivo:
        _fechar(con, x["id"], "falhou", quem, motivo)
        texto = f"Não deu para {x['frase']}: {motivo}. Nada mudou."
    else:
        _fechar(con, x["id"], "feita", quem)
        como = f"{liberou.nome} liberou" if liberou else "A contagem acabou"
        texto = f"{como}: {x['frase']}, a pedido de {por['nome']}. {feito or 'Feito.'}"
    _contar(con, liberou, x, texto)
    return texto


def vencer(banco: Path) -> int:
    """A rotina de cada minuto: o que chegou ao fim sem ninguém segurar acontece."""
    with db.leitura(banco) as con:
        prontas = [
            x["id"]
            for x in con.execute(
                "SELECT id FROM espera WHERE situacao = 'contando' AND vale_em <= ? "
                "ORDER BY vale_em",
                (agora(),),
            )
        ]
    for i in prontas:
        with db.transacao(banco) as con:
            x = con.execute("SELECT * FROM espera WHERE id = ?", (i,)).fetchone()
            if x["situacao"] != "contando" or x["vale_em"] > agora():
                continue
            if x["ato"] == "serie":  # ninguém deu o ok, e o assunto passou
                _fechar(con, i, "desistiu", None, "ninguém respondeu")
            else:
                _executar(con, x)
    return len(prontas)


def contando(banco: Path) -> bool:
    with db.leitura(banco) as con:
        return bool(con.execute("SELECT 1 FROM espera WHERE situacao = 'contando'").fetchone())


# ---------------------------------------------------------------- atos em série (R-389)

EM_SERIE, NA_HORA = 10, timedelta(hours=1)
SERIE = "seguir encerrando ou tirando o que é dos outros"


def frear(con: sqlite3.Connection, ator: Ator, de: str | None) -> dict[str, str]:
    """Dez atos que apagam trabalho dos outros em uma hora: os próximos esperam o ok de alguém. Vale
    na IA e na tela. Devolve a marca que o histórico guarda, e que esta mesma conta lê."""
    if not de or de == ator.pessoa_id or ator.papel == "agente":
        return {}
    desde = (datetime.fromisoformat(agora()) - NA_HORA).isoformat(timespec="seconds")
    n = con.execute(
        "SELECT count(*) AS n FROM (SELECT * FROM evento ORDER BY id DESC LIMIT 2000) "
        "WHERE pessoa_id = ? AND quando > ? AND json_extract(antes_json, '$._de') IS NOT NULL",
        (ator.pessoa_id, desde),
    ).fetchone()["n"]
    if n < EM_SERIE:
        return {"_de": de}
    outros = quem_segura(con, ator, de, controladoria=True)
    livre = con.execute(
        "SELECT 1 FROM espera WHERE ato = 'serie' AND pedido_por = ? AND situacao = 'feita' "
        "AND decidida_por IS NOT NULL AND substr(decidida_em, 1, 10) = substr(?, 1, 10)",
        (ator.pessoa_id, agora()),
    ).fetchone()
    if outros and not livre:
        _recusar(
            lambda c: _pedir_ok(c, ator, outros),
            "Diga à pessoa quem foi avisado. O trabalho normal continua. Foi engano? A página "
            "`mudanca-grande` diz como desfazer tudo de uma vez.",
            "R-389",
        )
    return {"_de": de}


def _pedir_ok(con: sqlite3.Connection, ator: Ator, outros: list[str]) -> str:
    comecar(
        con,
        ator,
        "serie",
        ator.pessoa_id,
        SERIE,
        outros,
        texto=f"{ator.nome} já encerrou ou tirou {EM_SERIE} itens de outras pessoas em uma hora. "
        "Os próximos esperam o ok de alguém. Veja com a sua IA ou na sua lista no Têmis.",
    )
    nomes = pessoas.nomes(con)
    return (
        f"Já foram {EM_SERIE} itens de outras pessoas em uma hora. Os próximos esperam o ok de "
        f"{_e([nomes[p] for p in outros]).replace(' e ', ' ou ')}, que já sabem."
    )
