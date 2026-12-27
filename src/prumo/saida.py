"""Quando alguém deixa o escritório: tudo o que está com a pessoa, passar de uma vez e encerrar
(R-317 a R-319).

O ensaio faz a transferência de verdade e desfaz: a prévia nunca promete o que a gravação recusaria.
O que não pôde ir volta numa lista, com o motivo, e continua cobrado enquanto alguém não resolver.
"""

import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from prumo import avisos, caderno, convites, db, espera, ias, pessoas, recados
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.agenda import ENCERRADOS_PRAZO, RECEBEM_TRANSFERENCIA
from prumo.erros import ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.pessoas import normalizar
from prumo.relogio import hoje


def _c(nome: str) -> str:
    return f"json_extract(n.campos_json, '$.{nome}')"


# o que está com a pessoa, na ordem em que passa: o caso primeiro, porque abre acesso ao resto
COM_ELA: tuple[tuple[str, str, str, str], ...] = (
    ("caso", "responsavel", "casos", f"{_c('situacao')} != 'encerrado'"),
    ("caso", "controlador", "casos em que controla os prazos", f"{_c('situacao')} != 'encerrado'"),
    ("cliente", "responsavel", "clientes", "1"),
    ("prazo", "responsavel", "prazos", f"{_c('situacao')} NOT IN {ENCERRADOS_PRAZO}"),
    ("tarefa", "quem", "tarefas", f"{_c('situacao')} != 'feito'"),
    ("compromisso", "dono", "compromissos", f"substr({_c('quando')}, 1, 10) >= :dia"),
    ("pedido", "para", "pedidos recebidos", f"{_c('situacao')} IN ('aberto', 'aceito')"),
    ("pendencia", "para", "decisões pendentes", f"{_c('situacao')} = 'aberta'"),
    ("documento", "revisor", "entregas a conferir", f"{_c('situacao')} = 'recebido'"),
    ("contrato", "responsavel", "contratos", f"{_c('situacao')} != 'encerrado'"),
    (
        "lead",
        "responsavel",
        "possíveis clientes",
        f"{_c('etapa')} NOT IN ('virou_cliente', 'perdido')",
    ),
    ("ausencia", "cobre", "ausências que cobriria", f"{_c('fim')} >= :dia"),
)
SO_ADVOGADO = ("caso:responsavel", "prazo:responsavel", "compromisso:dono")
MOSTRA = 15  # títulos por grupo na conversa; a tela mostra todos


def de_quem(banco: Path, ator: Ator, dito: str) -> str | None:
    """O id da pessoa, se `dito` é uma: id, nome inteiro ou o primeiro nome, quando só há uma. Vale
    para quem já saiu: o que ficou no nome dela também se passa."""
    dito = normalizar(dito or "")
    if not dito or dito.startswith(("cas", "prz_", "tar_", "psg_")) and "_" in dito:
        return None
    with db.leitura(banco) as con:
        gente = con.execute("SELECT id, nome, ativo FROM pessoa WHERE papel != 'agente'").fetchall()
    for igual in (
        lambda x: x["id"] == dito,
        lambda x: normalizar(x["nome"]) == dito,
        lambda x: normalizar(x["nome"]).split()[0] == dito,
    ):
        achados = [x["id"] for x in gente if igual(x)]
        if len(achados) == 1:
            return achados[0]
    return None


def _exigir(ator: Ator, pessoa: str) -> None:
    if ator.papel == "agente" or (ator.papel != "socio" and ator.pessoa_id != pessoa):
        raise SemPermissao(
            "Só um sócio vê e passa tudo o que está com outra pessoa.",
            "Um caso, prazo ou tarefa por vez: `passar` com o `item`.",
            regra="R-317",
        )


def _uma(con: sqlite3.Connection, pessoa_id: str) -> sqlite3.Row:
    x = con.execute(
        "SELECT id, nome, papel, ativo FROM pessoa WHERE id = ?", (pessoa_id,)
    ).fetchone()
    if not x or x["papel"] == "agente":
        raise NaoEncontrado("Não encontrei esta pessoa.", "Use `equipe` para ver os nomes.")
    return x


def com_ela(con: sqlite3.Connection, ator: Ator, pessoa: str) -> list[dict[str, Any]]:
    """Cada coisa em aberto que depende da pessoa, nos casos dela e nos dos outros."""
    clausula, p = clausula_visivel(ator)
    p = {**p, "p": pessoa, "dia": hoje().isoformat()}
    quem, r = pessoas.nomes(con), []
    for tipo, campo, grupo, aberto in COM_ELA:
        for x in con.execute(
            "SELECT n.id, n.titulo, n.caso_id, n.sigiloso, n.campos_json, c.titulo AS caso, "
            "c.sigiloso AS de_sigiloso, json_extract(c.campos_json, '$.responsavel') AS do_caso "
            "FROM nota n LEFT JOIN nota c ON c.id = n.caso_id WHERE n.tipo = :tipo "
            f"AND n.visibilidade = 'escritorio' AND {_c(campo)} = :p AND {aberto} AND {clausula} "
            f"ORDER BY coalesce({_c('data_fatal')}, {_c('quando')}, {_c('ate_quando')}, n.titulo)",
            {**p, "tipo": tipo},
        ):
            c = json.loads(x["campos_json"])
            r.append(
                {
                    "id": x["id"],
                    "tipo": tipo,
                    "campo": campo,
                    "grupo": grupo,
                    "titulo": x["titulo"].removeprefix("Prazo: "),
                    "data": (c.get("data_fatal") or c.get("quando") or c.get("ate_quando")),
                    "caso": x["caso"] if tipo != "caso" else None,
                    "caso_id": x["caso_id"],
                    "caso_de": quem.get(x["do_caso"], "")
                    if x["do_caso"] not in (None, pessoa)
                    else "",
                    "sigiloso": bool(x["sigiloso"] or x["de_sigiloso"]),
                }
            )
    return r


def _fora_das_notas(con: sqlite3.Connection, pessoa: str) -> tuple[list[Any], list[Any]]:
    """As IAs por quem responde e os fluxos que dão trabalho a ela."""
    dela = [x for x in ias.listar(con) if x["responsavel_id"] == pessoa]
    fluxos = [
        x
        for x in con.execute("SELECT * FROM fluxo WHERE ativo = 1 ORDER BY nome").fetchall()
        if pessoa in (x["revisor_id"], *(p.get("quem") for p in json.loads(x["passos_json"])))
    ]
    return dela, fluxos


def _notas(con: sqlite3.Connection, ator: Ator, onde: str, pessoa: str) -> list[sqlite3.Row]:
    clausula, p = clausula_visivel(ator)
    return con.execute(
        f"SELECT n.* FROM nota n WHERE {clausula} AND {onde} ORDER BY n.rowid",
        {**p, "p": pessoa},
    ).fetchall()


def _rascunhos(con: sqlite3.Connection, ator: Ator, pessoa: str) -> list[sqlite3.Row]:
    return _notas(
        con,
        ator,
        f"n.tipo = 'passagem' AND {_c('situacao')} = 'rascunho' "
        f"AND :p IN ({_c('de')}, {_c('para')})",
        pessoa,
    )


def _espera_resposta(con: sqlite3.Connection, ator: Ator, pessoa: str) -> list[sqlite3.Row]:
    return _notas(
        con,
        ator,
        f"n.tipo = 'pedido' AND n.dono_id = :p AND {_c('situacao')} IN ('aberto', 'aceito')",
        pessoa,
    )


def o_que_resta(con: sqlite3.Connection, ator: Ator, pessoa: str) -> list[dict[str, Any]]:
    """Tudo o que ficaria sem dono: as notas, as IAs, os fluxos e as respostas que espera."""
    dela, fluxos = _fora_das_notas(con, pessoa)
    return [
        *com_ela(con, ator, pessoa),
        *({"grupo": "IAs", "titulo": x["nome"]} for x in dela),
        *({"grupo": "fluxos", "titulo": x["nome"]} for x in fluxos),
        *(
            {"id": x["id"], "grupo": "pedidos que fez", "titulo": x["titulo"]}
            for x in _espera_resposta(con, ator, pessoa)
        ),
    ]


def ver(banco: Path, ator: Ator, pessoa: str) -> dict[str, Any]:
    """Tudo o que está com a pessoa, numa vista só."""
    _exigir(ator, pessoa)
    with db.leitura(banco) as con:
        x = _uma(con, pessoa)
        return {"pessoa": dict(x), "itens": o_que_resta(con, ator, pessoa)}


# ---------------------------------------------------------------- passar tudo (R-317)


SAIU = "A pessoa saiu do escritório? Tire da equipe primeiro: aí tudo passa na hora."


def passar_tudo(
    banco: Path, ator: Ator, pessoa: str, para: str | None = None, confirmar: bool = False
) -> dict[str, Any]:
    """Sem `para`, só mostra. Com ele, o que iria e o que não iria; com `confirmar`, passa."""
    if not para:
        if confirmar:
            raise Invalido("Falta dizer para quem (`para`).")
        return ver(banco, ator, pessoa)
    _exigir(ator, pessoa)
    if confirmar:
        exigir_decisao(ator)
    with db.transacao(banco) as con:
        con.execute("SAVEPOINT ensaio")
        r = passar_em(con, ator, pessoa, para)
        if outros := _quem_segura(con, ator, r):
            con.execute("ROLLBACK TO ensaio")
            r["alerta"] = (
                "É mudança grande: só vale em 48 horas ou mais, e quem perde o trabalho pode "
                f"segurar. Um caso, prazo ou tarefa por vez passa na hora. {SAIU}"
            )
            if confirmar:
                r["espera"] = _esperar(con, ator, "passar", r, outros) + f" {SAIU}"
                confirmar = False
        elif not confirmar:
            con.execute("ROLLBACK TO ensaio")
        con.execute("RELEASE ensaio")
    return {**r, "confirmado": confirmar}


def _quem_segura(con: sqlite3.Connection, ator: Ator, r: dict[str, Any]) -> list[str]:
    """Tirar de quem está na equipe tudo o que é dela espera (R-387). Dela mesma, ou de quem já
    saiu, não."""
    p = r["pessoa"]
    if not p["ativo"] or p["id"] == ator.pessoa_id or not r["foram"]:
        return []
    return espera.quem_segura(con, ator, p["id"], controladoria=True)


def _esperar(
    con: sqlite3.Connection, ator: Ator, ato: str, r: dict[str, Any], outros: list[str]
) -> str:
    de, para = r["pessoa"], r["para"]
    frase = f"passar tudo o que está com {de['nome']} para {para['nome']}"
    if ato == "saida":
        frase = f"tirar {de['nome']} da equipe" + (
            f" e passar tudo para {para['nome']}" if para else ""
        )
    dados = {"para": para["id"] if para else None}
    return espera.comecar(con, ator, ato, de["id"], frase, outros, dados)


@espera.faz("passar")
def _passar_agora(con: sqlite3.Connection, ator: Ator, pessoa: str, x: dict[str, Any]) -> str:
    return dizer(passar_em(con, ator, pessoa, x["para"]))


@espera.faz("saida")
def _encerrar_agora(con: sqlite3.Connection, ator: Ator, pessoa: str, x: dict[str, Any]) -> str:
    return _encerrar_em(con, ator, pessoa, x["para"])["mensagem"]


def passar_em(con: sqlite3.Connection, ator: Ator, pessoa: str, para: str) -> dict[str, Any]:
    sai = _uma(con, pessoa)
    destino = avisos.como_ator(con, pessoas.resolver(con, para, ator.pessoa_id))
    if destino.papel == "agente":
        raise Invalido("Quem recebe é uma pessoa.", "À IA, dê uma tarefa.", regra="R-317")
    if destino.pessoa_id == pessoa:
        raise Invalido("Já está com esta pessoa.", "Diga em `para` quem vai receber.")
    foram, ficaram = [], []
    itens = com_ela(con, ator, pessoa)
    for x in itens:
        if motivo := _um_item(con, ator, x, destino):
            ficaram.append({**x, "motivo": motivo})
        else:
            foram.append(x)
    dela, fluxos = _fora_das_notas(con, pessoa)
    for i in dela:
        if destino.papel == "estagiario":
            motivo = "estagiário não responde por IA"
            ficaram.append({"grupo": "IAs", "titulo": i["nome"], "motivo": motivo})
            continue
        con.execute(
            "UPDATE ia SET responsavel_id = ? WHERE pessoa_id = ?", (destino.pessoa_id, i["id"])
        )
        convites.derrubar(con, i["id"])  # rodava com quem está saindo: quem recebe liga de novo
        caderno.evento(
            con, ator, "passou a IA", None, {"de": pessoa}, {"ia": i["id"], "para": para}
        )
        foram.append({"grupo": "IAs", "titulo": i["nome"], "sigiloso": False})
    for f in fluxos:
        _um_fluxo(con, ator, f, pessoa, destino.pessoa_id)
        foram.append({"grupo": "fluxos", "titulo": f["nome"], "sigiloso": False})
    for n in _rascunhos(con, ator, pessoa):
        # o que o rascunho passaria já foi, ou iria para quem não fica
        caderno.aplicar_mudanca(
            con,
            ator,
            n,
            {"situacao": "cancelada"},
            liberar=("situacao",),
            acao="cancelada",
            avisar=False,
            conferir_papel=False,
        )
    for n in _espera_resposta(con, ator, pessoa):
        motivo = (
            f"foi {sai['nome']} quem pediu: a resposta não teria a quem voltar. Cancele ou refaça"
        )
        ficaram.append(
            {"id": n["id"], "grupo": "pedidos que fez", "titulo": n["titulo"], "motivo": motivo}
        )
    tarefa = _avisar_quem_recebe(con, ator, sai["nome"], destino, foram)
    if foram and sai["ativo"]:
        recados.avisar(
            con,
            ator,
            pessoa,
            f"{ator.nome} passou para {destino.nome} o que estava com você: {contar(foram)}.",
        )
    return {
        "pessoa": dict(sai),
        "para": {"id": destino.pessoa_id, "nome": destino.nome},
        "foram": foram,
        "ficaram": ficaram,
        "tarefa": tarefa,
    }


def _um_item(con: sqlite3.Connection, ator: Ator, x: dict[str, Any], destino: Ator) -> str:
    """Passa um. Devolve o motivo, se não deu."""
    chave = f"{x['tipo']}:{x['campo']}"
    linha = con.execute("SELECT * FROM nota WHERE id = ?", (x["id"],)).fetchone()
    if chave in SO_ADVOGADO and destino.papel not in RECEBEM_TRANSFERENCIA:
        return f"{destino.nome} é {destino.papel}: isto vai para um advogado ou sócio"
    if x["tipo"] in ("pedido", "documento") and linha["dono_id"] == destino.pessoa_id:
        return (
            f"foi {destino.nome} quem pediu: cancele ou peça a outra pessoa"
            if x["tipo"] == "pedido"
            else f"foi {destino.nome} quem fez, e quem faz não confere"
        )
    if (
        x["tipo"] != "caso"
        and x["caso_id"]
        and not caderno.alcanca(con, ator, destino.pessoa_id, x["id"])
    ):
        return f"{destino.nome} não tem acesso ao caso {x['caso']}: inclua como participante"
    con.execute("SAVEPOINT item")
    try:
        caderno.aplicar_mudanca(
            con,
            ator,
            linha,
            {x["campo"]: destino.pessoa_id},
            liberar=(x["campo"],),
            acao="passou",
            avisar=False,
            conferir_papel=False,
        )
    except ErroPrumo as erro:
        con.execute("ROLLBACK TO item")
        return erro.mensagem.rstrip(".")
    finally:
        con.execute("RELEASE item")
    return ""


def _um_fluxo(con: sqlite3.Connection, ator: Ator, f: sqlite3.Row, de: str, para: str) -> None:
    passos = json.loads(f["passos_json"])
    for p in passos:
        if p.get("quem") == de:
            p["quem"] = para
    revisor = para if f["revisor_id"] == de else f["revisor_id"]
    if any(p.get("quem") == revisor for p in passos):
        revisor = None  # quem faz não confere: volta ao responsável pelo caso
    con.execute(
        "UPDATE fluxo SET passos_json = ?, revisor_id = ? WHERE id = ?",
        (json.dumps(passos, ensure_ascii=False), revisor, f["id"]),
    )
    caderno.evento(con, ator, "passou fluxo", None, {"quem": de}, {"nome": f["nome"], "quem": para})


def _avisar_quem_recebe(
    con: sqlite3.Connection, ator: Ator, de: str, destino: Ator, foram: list[dict[str, Any]]
) -> str | None:
    """Uma tarefa com a lista, em vez de um aviso por item. A tarefa é sem caso, e a controladoria a
    vê: o que é de caso sigiloso entra só como número."""
    if not foram or destino.pessoa_id == ator.pessoa_id:
        return None
    abertos = [x for x in foram if not x["sigiloso"]]
    linhas = [
        f"- {x['grupo']}: {x['titulo']}" + (f" (`{x['id']}`)" if x.get("id") else "")
        for x in abertos[:200]
    ]
    if resto := len(abertos) - len(linhas):
        linhas.append(f"- e mais {resto}")
    if fechados := len(foram) - len(abertos):
        linhas.append(f"- mais {fechados} de caso sigiloso: estão na sua lista")
    r = caderno.registrar_em(
        con,
        ator,
        "tarefa",
        {
            "o_que": f"Conhecer o que você recebeu de {de}: {contar(foram)}",
            "quem": destino.pessoa_id,
            "ate_quando": hoje().isoformat(),
        },
        corpo_md="\n".join(linhas),
    )
    return r["id"]


def dizer(r: dict[str, Any]) -> str:
    foram = contar(r["foram"]) or "nada"
    return f"{r['para']['nome']} recebeu {foram}." + (
        f" Ainda no nome de {r['pessoa']['nome']}: {contar(r['ficaram'])}." if r["ficaram"] else ""
    )


def contar(itens: list[dict[str, Any]]) -> str:
    """'3 casos, 2 prazos'. Singular só no rótulo de uma palavra."""
    return ", ".join(
        f"{n} {g if n > 1 else _no_singular(g)}"
        for g, n in Counter(x["grupo"] for x in itens).items()
    )


def _no_singular(grupo: str) -> str:
    return {
        "decisões pendentes": "decisão pendente",
        "possíveis clientes": "possível cliente",
        "ausências que cobriria": "ausência que cobriria",
        "casos em que controla os prazos": "caso em que controla os prazos",
        "pedidos recebidos": "pedido recebido",
        "entregas a conferir": "entrega a conferir",
        "pedidos que fez": "pedido que fez",
        "IAs": "IA",
    }.get(grupo, grupo.removesuffix("s"))


# ---------------------------------------------------------------- sair da equipe (R-318)


def desativar_em(con: sqlite3.Connection, ator: Ator, pessoa: str) -> None:
    """Fecha as portas e tira da equipe. O nome fica em tudo o que ela fez."""
    if pessoa == ator.pessoa_id:
        raise Invalido("Você não encerra a própria entrada.", "Peça a outro sócio.")
    dela, _ = _fora_das_notas(con, pessoa)
    for alvo in (pessoa, *(x["id"] for x in dela)):
        convites.derrubar(con, alvo)
    con.execute("UPDATE pessoa SET ativo = 0 WHERE id = ?", (pessoa,))
    caderno.evento(con, ator, "saiu da equipe", None, None, {"pessoa": pessoa})
    espera.perdeu_o_sentido(con, ator, pessoa)
    nome = pessoas.nomes(con)[pessoa]
    recados.aos_socios(con, ator, f"{ator.nome} tirou {nome} da equipe.")


def encerrar(banco: Path, ator: Ator, pessoa: str, para: str | None = None) -> dict[str, Any]:
    """Pela tela, de uma vez: passa o que está com a pessoa e a tira da equipe."""
    convites.exigir_socio(ator)
    with db.transacao(banco) as con:
        x = _uma(con, pessoa)
        socio = x["papel"] == "socio" and x["ativo"] and pessoa != ator.pessoa_id
        if socio and (outros := espera.quem_segura(con, ator, pessoa)):
            quem = pessoas.resolver(con, para, ator.pessoa_id) if para else None
            destino = {"id": quem, "nome": pessoas.nomes(con)[quem]} if quem else None
            r = {"pessoa": dict(x), "para": destino}
            dito = _esperar(con, ator, "saida", r, outros)
            return {"foram": [], "ficaram": [], "restam": [], "espera": dito, "mensagem": dito}
        return _encerrar_em(con, ator, pessoa, para)


def _encerrar_em(
    con: sqlite3.Connection, ator: Ator, pessoa: str, para: str | None
) -> dict[str, Any]:
    x = _uma(con, pessoa)
    if x["papel"] == "socio" and x["ativo"]:
        outros = [p for p in pessoas.listar(con) if p["papel"] == "socio" and p["id"] != pessoa]
        if not outros:
            raise Invalido("O escritório precisa de pelo menos um sócio.", regra="R-120")
    r = passar_em(con, ator, pessoa, para) if para else {"foram": [], "ficaram": []}
    if x["ativo"]:
        desativar_em(con, ator, pessoa)
    restam = o_que_resta(con, ator, pessoa)
    frase = f"{x['nome']} não faz mais parte da equipe."
    if r["foram"]:
        frase += f" {r['para']['nome']} recebeu {contar(r['foram'])}."
    if restam:
        frase += f" Ainda no nome de {x['nome']}: {contar(restam)}. Passe para alguém."
    return {**r, "restam": restam, "mensagem": frase}


def dizer_o_que_tem(con: sqlite3.Connection, ator: Ator, pessoa: str, nome: str) -> str:
    """Antes de tirar alguém: o que ficaria sem dono."""
    if not (itens := o_que_resta(con, ator, pessoa)):
        return ""
    return (
        f"Ainda está com {nome}: {contar(itens)}. Veja e passe de uma vez: `passar` com "
        f"item={nome} e `para`."
    )


def sairam(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Quem já saiu e ainda tem algo no nome (R-319)."""
    r = []
    for x in con.execute(
        "SELECT id, nome FROM pessoa WHERE ativo = 0 AND papel != 'agente' ORDER BY nome"
    ).fetchall():
        if itens := o_que_resta(con, ator, x["id"]):
            perto = min((i["data"] for i in itens if i.get("tipo") == "prazo"), default="")
            r.append({"id": x["id"], "nome": x["nome"], "resta": contar(itens), "prazo": perto})
    return r


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """O que ficou no nome de quem já saiu não some: aparece até alguém receber."""
    if ator.papel != "socio":
        return []
    return [
        f"{x['nome']} saiu da equipe e ainda tem no nome: {x['resta']}."
        + (f" O primeiro prazo vence em {_dia(x['prazo'])}." if x["prazo"] else "")
        + f" Passe: `passar` com item={x['nome']} e `para`."
        for x in sairam(con, ator)
    ]


def _dia(data: str) -> str:
    return f"{data[8:10]}/{data[5:7]}/{data[:4]}"
