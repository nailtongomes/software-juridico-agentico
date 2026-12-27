"""Pedido entre colegas: pedir, fazer por fora e concluir (R-87, R-208).

O trabalho acontece onde cada um já trabalha. Aqui fica quem pediu a quem, de que prazo ou
publicação se trata e o que voltou: o link do que foi feito, um resumo, ou os dois.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any

from prumo import avisos, caderno, db, pessoas
from prumo.acesso import Ator, exigir_decisao
from prumo.erros import Conflito, Invalido, SemPermissao

VIVOS = ("aberto", "aceito")
MAX_RESUMO = 4000


def sobre(con: sqlite3.Connection, ator: Ator, campos: dict[str, Any]) -> dict[str, str] | None:
    """O prazo, a publicação ou a tarefa de que o pedido trata, se a pessoa pode ver."""
    alvo = campos.get("origem")
    if not alvo or not avisos.enxerga(con, ator.pessoa_id, alvo):
        return None
    return dict(con.execute("SELECT id, tipo, titulo FROM nota WHERE id = ?", (alvo,)).fetchone())


def _vivo(linha: sqlite3.Row) -> dict[str, Any]:
    if linha["tipo"] != "pedido":
        raise Invalido(f"{linha['id']} não é um pedido.")
    campos = json.loads(linha["campos_json"])
    if campos["situacao"] not in VIVOS:
        raise Conflito(
            f"Este pedido já terminou ({campos['situacao']}).", "Se precisar, faça outro."
        )
    return campos


def _so_quem_recebeu(con: sqlite3.Connection, ator: Ator, campos: dict[str, Any]) -> None:
    if ator.pessoa_id != campos["para"]:
        raise SemPermissao(
            f"Quem responde este pedido é {pessoas.nomes(con).get(campos['para'])}.", regra="R-87"
        )


def responder(
    banco: Path,
    ator: Ator,
    pedido_id: str,
    situacao: str,
    resposta: str | None = None,
    link: str = "",
    horas: float = 0,
) -> dict[str, Any]:
    exigir_decisao(ator)  # responde a um colega em nome da pessoa
    if situacao not in ("aceito", "atendido", "recusado", "cancelado"):
        raise Invalido(
            f"Um pedido não fica '{situacao}'.", "Use aceito, atendido, recusado ou cancelado."
        )
    resposta, link = (resposta or "").strip(), link.strip()
    if len(resposta) > MAX_RESUMO:
        raise Invalido(
            "A resposta é longa demais: aqui vai só o resumo.",
            "Salve o texto no Drive e mande o `link`. Sem Drive: `entregar` no caso, com `nome`, "
            "e responda o pedido em uma frase.",
            regra="R-208",
        )
    with db.transacao(banco) as con:
        linha = caderno.nota_visivel(con, ator, pedido_id)
        if linha["tipo"] == "pedido" and _ja_respondido(linha, ator, situacao, resposta, link):
            return {
                "id": linha["id"],
                "situacao": situacao,
                "repetida": True,
                "mensagem": f"Este pedido já estava {situacao}, com a mesma resposta.",
            }
        campos = _vivo(linha)
        nomes = pessoas.nomes(con)
        if situacao == "cancelado":
            if ator.pessoa_id != linha["dono_id"] and ator.papel != "socio":
                raise SemPermissao(
                    f"Só {nomes.get(linha['dono_id'])}, que fez o pedido, ou um sócio cancela.",
                    "Se você não pode atender, responda 'recusado' com o motivo.",
                    regra="R-87",
                )
        else:
            _so_quem_recebeu(con, ator, campos)
        if situacao == "atendido" and not (resposta or link or campos.get("entrega")):
            raise Invalido(
                "Falta o que foi feito.",
                "Mande o `link` do arquivo ou um resumo em uma frase. Não sabe? Pergunte à pessoa.",
                regra="R-208",
            )
        if situacao == "recusado" and not resposta:
            raise Invalido(
                "Falta o motivo.",
                "Pergunte à pessoa, em uma frase.",
                regra="R-87",
            )
        mudancas: dict[str, Any] = {"situacao": situacao, "devolvido": None}
        if resposta:
            mudancas["resposta"] = resposta
        if link and situacao in ("aceito", "atendido"):
            mudancas["entrega"] = link
        if horas:
            mudancas["horas"] = horas
        r = _gravar(con, ator, linha, mudancas, "respondeu")
        outro = campos["para"] if situacao == "cancelado" else linha["dono_id"]
        avisos.visto(con, ator, pedido_id)
        avisos.sem_efeito(con, outro, "pedido", pedido_id)
        avisos.avisar(con, ator, outro, f"pedido_{situacao}", pedido_id)
        do_que = sobre(con, ator, campos)
    mensagem = f"Pedido {situacao}: {linha['titulo']}."
    if situacao == "atendido":
        mensagem = f"Pronto. {nomes.get(linha['dono_id'])} recebe o que você fez."
        if do_que and do_que["tipo"] == "prazo":
            mensagem += " O prazo continua aberto até o comprovante."
    return {**r, "situacao": situacao, "mensagem": mensagem}


def _ja_respondido(linha: sqlite3.Row, ator: Ator, situacao: str, resposta: str, link: str) -> bool:
    """A mesma resposta outra vez: a conexão caiu e a IA repetiu (R-270)."""
    campos = json.loads(linha["campos_json"])
    return (
        campos["para"] == ator.pessoa_id
        and situacao in ("atendido", "recusado")
        and campos["situacao"] == situacao
        and resposta == (campos.get("resposta") or "")
        and link in ("", campos.get("entrega") or "")
        and linha["atualizada_em"] >= caderno.ha_pouco()
    )


def _gravar(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, mudancas: dict[str, Any], acao: str
) -> dict[str, Any]:
    return caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        mudancas,
        liberar=("situacao", "resposta", "entrega", "devolvido"),
        acao=acao,
    )


def devolver(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, certo: bool, motivo: str
) -> dict[str, Any]:
    """Quem pediu olhou o que voltou. Falta corrigir: o mesmo pedido volta a quem fez (R-312)."""
    campos, quem = json.loads(linha["campos_json"]), pessoas.nomes(con)
    if ator.pessoa_id != linha["dono_id"] and ator.papel != "socio":
        raise SemPermissao(f"Quem confere este pedido é {quem.get(linha['dono_id'])}, que o fez.")
    if campos["situacao"] != "atendido":
        raise Conflito(
            f"Não há o que conferir: o pedido está {campos['situacao']}.",
            "Desistiu dele: `encerrar` como cancelado."
            if campos["situacao"] in VIVOS
            else "Se ainda precisa, faça outro pedido.",
        )
    avisos.visto(con, ator, linha["id"])
    if certo:
        return {
            "id": linha["id"],
            "situacao": "atendido",
            "mensagem": "Este pedido já está concluído: não falta mais nada nele.",
        }
    if not avisos.como_ator(con, campos["para"]):
        raise Conflito(
            f"{quem.get(campos['para'])} não está mais na equipe.", "Faça o pedido a outra pessoa."
        )
    r = _gravar(con, ator, linha, {"situacao": "aceito", "devolvido": motivo}, "devolveu")
    avisos.avisar(con, ator, campos["para"], "pedido_devolvido", linha["id"])
    return {
        **r,
        "situacao": "aceito",
        "mensagem": f"Devolvido: {quem.get(campos['para'])} recebe o que falta corrigir, no mesmo "
        "pedido.",
    }


def pegar(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, link: str = ""
) -> dict[str, Any]:
    """Quem recebeu começou: quem pediu fica sabendo, uma vez. Devolve os campos."""
    campos = _vivo(linha)
    _so_quem_recebeu(con, ator, campos)
    mudancas = {}
    if campos["situacao"] == "aberto" and not ator.sozinha:  # aceitar é resposta da pessoa
        mudancas["situacao"] = "aceito"
    if link and link != campos.get("entrega"):
        mudancas["entrega"] = link
    if mudancas:
        _gravar(con, ator, linha, mudancas, "pegou")
    if "situacao" in mudancas:
        avisos.avisar(con, ator, linha["dono_id"], "pedido_aceito", linha["id"])
    avisos.visto(con, ator, linha["id"])
    return {**campos, **mudancas}


def entregar(
    banco: Path,
    ator: Ator,
    linha: sqlite3.Row,
    link: str,
    texto: str,
    comprovante: bool,
    horas: float = 0,
) -> dict[str, Any]:
    if comprovante:
        alvo = json.loads(linha["campos_json"]).get("origem") or ""
        qual = f": {alvo}" if alvo.startswith("prz") else ""
        raise Invalido(
            "O comprovante encerra um prazo, não um pedido.",
            f"Entregue o comprovante no prazo{qual}. Depois, conclua o pedido.",
            regra="R-05",
        )
    r = responder(banco, ator, linha["id"], "atendido", texto, link, horas)
    return {**r, **({"abrir": link} if link else {})}


def conferir(
    con: sqlite3.Connection, ator: Ator, campos: dict[str, Any], antigos: dict[str, Any] | None
) -> None:
    """O que vale para todo pedido, antes de gravar."""
    novo = antigos is None
    if not novo and all(campos.get(c) == antigos.get(c) for c in ("para", "caso", "origem")):
        return
    para, nome = campos["para"], pessoas.nomes(con).get(campos["para"])
    if novo and para == ator.pessoa_id:
        raise Invalido("Pedido é para um colega.", "Para você mesmo, registre uma tarefa.")
    quem = avisos.como_ator(con, para)
    if quem and quem.papel == "agente":
        raise Invalido(
            "Uma IA não responde pedido.", "Registre uma tarefa para ela.", regra="R-208"
        )
    origem = campos.get("origem")
    if origem:
        x = con.execute("SELECT tipo, caso_id FROM nota WHERE id = ?", (origem,)).fetchone()
        if x["tipo"] not in ("prazo", "publicacao", "tarefa", "chegada"):
            raise Invalido(
                "O pedido trata de um prazo, uma publicação, uma tarefa ou algo que chegou.",
                "Para o caso, use `caso`.",
            )
        if campos.get("caso") and x["caso_id"] not in (None, campos["caso"]):
            raise Invalido("Isto é de outro caso.", "Mande só `origem`: o caso vem dela.")
    for alvo in (campos.get("caso"), origem):
        if alvo and not caderno.alcanca(con, ator, para, alvo):
            o_que = "a este caso" if alvo == campos.get("caso") else "a isto de que trata o pedido"
            raise SemPermissao(
                f"{nome} não tem acesso {o_que}.",
                "Inclua a pessoa como participante do caso ou faça o pedido sem citá-lo.",
                regra="R-40, R-95",
            )
