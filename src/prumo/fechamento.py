"""A rotina do dia: abrir, fechar e escalar o que parou (R-180 a R-184).

Fechar o dia cabe em um minuto: só pergunta do que era para hoje e não andou. A resposta é feito,
fica para o próximo dia útil ou travou. O que ninguém respondeu sobe sozinho: primeiro para quem
controla o caso, depois para o sócio. Tudo é calculado na leitura, sem robô que possa parar calado.
"""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from prumo import avisos, balanco, caderno, conexao, contagem, db, pessoas, trabalho
from prumo.acesso import Ator, exigir_decisao
from prumo.caderno import nota_visivel
from prumo.contagem import Feriado
from prumo.erros import Invalido, SemPermissao
from prumo.relogio import dizer_dia, hoje, local

FAZ = {"prazo": "responsavel", "tarefa": "quem"}
SEM_DATA = 7  # dias: tarefa sem data entra na rotina depois disso, para não ser esquecida
ATRASO_CONTROLE, ATRASO_SOCIO = 2, 5  # dias úteis de atraso de uma tarefa até subir
ADIADA_DEMAIS = 3  # vezes
ALERTAS_POR_PESSOA = 3
_TODOS = 1_000_000  # cortar aqui seria esconder trabalho parado


def _aberto() -> str:
    """Prazos e tarefas abertos que podem pedir algo até o dia `:ate`. O resto nem sai do banco."""
    campo = conexao.campo
    return (
        # tudo que uma das datas alcança; qual vale para a pessoa, `_limite` diz (R-205)
        f"((n.tipo = 'prazo' AND {conexao.PRAZO_ABERTO} AND min({campo('data_fatal')}, "
        f"coalesce({campo('data_interna')}, {campo('data_fatal')}), "
        f"coalesce({campo('data_inicial')}, {campo('data_fatal')})) <= :ate) "
        f"OR (n.tipo = 'tarefa' AND {campo('situacao')} != 'feito' "
        f"AND coalesce({campo('ate_quando')}, '') <= :ate) "
        f"OR (n.tipo = 'prazo' AND {conexao.PRAZO_ABERTO} AND {campo('travou')} IS NOT NULL) "
        f"OR (n.tipo = 'tarefa' AND {campo('situacao')} != 'feito' "
        f"AND ({campo('travou')} IS NOT NULL OR {campo('adiada')} >= {ADIADA_DEMAIS})))"
    )


def proximo_util(d: date, feriados: list[Feriado]) -> date:
    d += timedelta(days=1)
    while contagem.nao_util(d, feriados):
        d += timedelta(days=1)
    return d


def _uteis_desde(quando: str, feriados: list[Feriado]) -> int:
    """Dias úteis que passaram depois da data até hoje."""
    d, fim, n = date.fromisoformat(quando), hoje(), 0
    while d < fim:
        d += timedelta(days=1)
        n += not contagem.nao_util(d, feriados)
    return n


def _limite(n: dict[str, Any]) -> str:
    """O dia em que o item precisa andar: a data escolhida no prazo, a data da tarefa."""
    c = n["campos"]
    if n["tipo"] == "prazo":
        return contagem.data_de_trabalho(c)
    if c.get("ate_quando"):
        return c["ate_quando"]
    return (date.fromisoformat(local(n["criada_em"])[:10]) + timedelta(days=SEM_DATA)).isoformat()


# ---------------------------------------------------------------- fechar o dia (R-180, R-181)


def _cubro(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Quem está fora hoje e deixou esta pessoa cobrindo."""
    dia = {"dia": hoje().isoformat()}
    onde = (
        f"n.tipo = 'ausencia' AND {conexao.campo('cobre')} = :eu "
        f"AND :dia BETWEEN {conexao.campo('inicio')} AND {conexao.campo('fim')}"
    )
    return [n["campos"]["pessoa"] for n in conexao.notas(con, ator, onde, dia)]


def para_fechar(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    """O que era para hoje, ainda está aberto e depende desta pessoa."""
    feriados = contagem.feriados_de(con, None)
    r: dict[str, Any] = {"itens": [], "seguinte": proximo_util(hoje(), feriados).isoformat()}
    if ator.papel == "agente":
        return r
    dia, nomes = hoje().isoformat(), pessoas.nomes(con)
    for pessoa in dict.fromkeys([ator.pessoa_id, *_cubro(con, ator)]):
        dela = f"coalesce({conexao.campo('responsavel')}, {conexao.campo('quem')}) = :p"
        onde = f"{_aberto()} AND {dela}"
        for n in conexao.notas(con, ator, onde, {"p": pessoa, "ate": dia}, limite=_TODOS):
            c, limite = n["campos"], _limite(n)
            respondido = c.get("travou") and c.get("travou_em") == dia
            if limite > dia or respondido or trabalho.passo(con, ator, n)["esperando"]:
                continue
            fatal = c.get("data_fatal")
            r["itens"].append(
                {
                    "id": n["id"],
                    "tipo": n["tipo"],
                    "titulo": n["titulo"].removeprefix("Prazo: "),
                    "caso": n["caso"],
                    "de": nomes.get(pessoa, "") if pessoa != ator.pessoa_id else "",
                    "quando": _quando(n, limite),
                    "urgente": bool(fatal and fatal <= dia),
                    "pode_adiar": not fatal or fatal >= r["seguinte"],
                    "travou": c.get("travou"),
                    "sigiloso": bool(n["sigiloso"]),
                    "ordem": fatal or limite,
                }
            )
    r["itens"].sort(key=lambda x: (not x["urgente"], x["ordem"]))
    return r


def _quando(n: dict[str, Any], limite: str) -> str:
    c = n["campos"]
    if n["tipo"] == "prazo":
        return f"data fatal: {dizer_dia(c['data_fatal'])}"
    if not c.get("ate_quando"):
        return "sem data"
    return "era para hoje" if limite == hoje().isoformat() else f"era para {_br(limite)}"


def _br(d: str) -> str:
    return date.fromisoformat(d).strftime("%d/%m")


def ver(banco: Path, ator: Ator) -> dict[str, Any]:
    with db.leitura(banco) as con:
        return {**para_fechar(con, ator), "balanco": balanco.resumir(con, ator)}


def responder(
    banco: Path, ator: Ator, nota_id: str, resposta: str, motivo: str = ""
) -> dict[str, Any]:
    """`feito`, `amanha` (o próximo dia útil) ou `travou`, com o motivo."""
    exigir_decisao(ator)
    if resposta == "feito" and motivo.strip():
        with db.leitura(banco) as con:
            judicial = nota_visivel(con, ator, nota_id)["tipo"] == "prazo"
        if judicial:
            return trabalho.entregar(banco, ator, nota_id, comprovante=True, texto=motivo)
    with db.transacao(banco) as con:
        linha = nota_visivel(con, ator, nota_id)
        if linha["tipo"] not in FAZ:
            raise Invalido("Só prazo entra no fechamento do dia.")
        c = json.loads(linha["campos_json"])
        dele = c.get(FAZ[linha["tipo"]])
        cuida = ator.papel in ("socio", "controladoria")
        if dele != ator.pessoa_id and not cuida and dele not in _cubro(con, ator):
            raise SemPermissao("Isto está com outra pessoa.", "Quem responde é ela.", regra="R-180")
        if resposta == "feito":
            if linha["tipo"] == "prazo":
                raise Invalido(
                    "Registre o cumprimento com uma frase ou o link do comprovante.",
                    "Exemplo: Protocolei pelo PJe.",
                    regra="R-05",
                )
            mudar, frase = {"situacao": "feito"}, "Feito."
        elif resposta == "travou":
            if not motivo.strip():
                raise Invalido("Diga o que está travando, em uma frase.")
            mudar = {"travou": motivo.strip()[:500]}
            quem = pessoas.nomes(con)
            sobe = [quem[p].split()[0] for p in _controle(con, linha, dele) if p in quem]
            frase = f"Anotado. {' e '.join(sobe[:2])} vai ver." if sobe else "Anotado."
            if len(sobe) > 1:
                frase = frase.replace("vai ver", "vão ver")
        else:
            seguinte = proximo_util(hoje(), contagem.feriados_de(con, None)).isoformat()
            if c.get("data_fatal", seguinte) < seguinte:
                raise Invalido(
                    "Este prazo não pode ficar para depois.",
                    "Protocole hoje ou diga o que travou, para alguém ajudar.",
                    regra="R-181",
                )
            campo = contagem.campo_de_trabalho(c) if linha["tipo"] == "prazo" else "ate_quando"
            mudar = {campo: seguinte, "travou": None}
            if campo == "data_inicial" and c.get("data_interna", seguinte) < seguinte:
                mudar["data_interna"] = seguinte
            frase = f"Ficou para {dizer_dia(seguinte)}."
            if c.get("data_fatal") == seguinte:
                frase += " É o último dia do prazo."
        caderno.aplicar_mudanca(con, ator, linha, mudar)
    return {"id": nota_id, "mensagem": frase}


# ---------------------------------------------------------------- escalar (R-182)


def _controle(con: sqlite3.Connection, linha: Any, dele: str | None) -> list[str]:
    """Para quem sobe primeiro: quem controla o caso; sem ele, a controladoria; senão, os sócios.

    Só conta quem enxerga: num caso sigiloso, subir para quem não vê seria perder calado."""
    ativos = {
        p["id"]: p["papel"]
        for p in pessoas.listar(con)
        if p["papel"] != "agente" and avisos.enxerga(con, p["id"], linha["id"])
    }
    caso = con.execute("SELECT campos_json FROM nota WHERE id = ?", (linha["caso_id"],)).fetchone()
    do_caso = json.loads(caso["campos_json"]).get("controlador") if caso else None
    if do_caso in ativos and do_caso != dele:
        return [do_caso]
    for papel in ("controladoria", "socio"):
        if achados := [p for p, x in ativos.items() if x == papel and p != dele]:
            return achados
    return []


@db.uma_vez
def parados(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Prazos e tarefas que travaram ou passaram do ponto, com o nível a que já subiram.

    Nível 1: quem controla o caso. Nível 2: também os sócios."""
    feriados = contagem.feriados_de(con, None)
    dia, seguinte = hoje().isoformat(), proximo_util(hoje(), feriados).isoformat()
    quem, r = pessoas.nomes(con), []
    for n in conexao.notas(con, ator, _aberto(), {"ate": seguinte}, limite=_TODOS):
        c, limite = n["campos"], _limite(n)
        fatal, travou = c.get("data_fatal"), c.get("travou")
        nivel, frases = 0, []
        if travou:
            preso = _uteis_desde(c["travou_em"], feriados)
            nivel = 2 if preso >= 1 or (fatal and fatal <= seguinte) else 1
            frases.append(f"Travou: {travou}")
        if fatal and fatal <= seguinte:
            entregas = trabalho.entregas_de(con, ator, n["id"], "entrega")
            pronta = entregas and entregas[0]["campos"]["situacao"] != "recusado"
            if fatal <= dia or not pronta:
                nivel = max(nivel, 2 if fatal <= dia else 1)
                falta = "Falta protocolar" if pronta else "Sem peça pronta"
                frases.append(f"{falta}, data fatal: {dizer_dia(fatal)}")
        if n["tipo"] == "tarefa" and limite < dia:
            atraso = _uteis_desde(limite, feriados)
            if atraso >= ATRASO_CONTROLE:
                nivel = max(nivel, 2 if atraso >= ATRASO_SOCIO else 1)
                frases.append(f"Parada há {atraso} dias úteis")
        if c.get("adiada", 0) >= ADIADA_DEMAIS:
            nivel = max(nivel, 1)
            frases.append(f"Adiada {c['adiada']} vezes")
        if not nivel:
            continue
        dele = c.get(FAZ[n["tipo"]])
        do_socio = nivel == 2 and ator.papel == "socio"  # já é dele, sem perguntar quem controla
        r.append(
            {
                "id": n["id"],
                "tipo": n["tipo"],
                "titulo": n["titulo"].removeprefix("Prazo: "),
                "caso": n["caso"],
                "dele": dele,
                "quem": quem.get(dele, "ninguém"),
                "travou": bool(travou),
                "falta": ". ".join(frases),
                "quando": dizer_dia(fatal or c.get("ate_quando")),
                "ordem": fatal or limite,
                "nivel": nivel,
                "para_mim": dele != ator.pessoa_id
                and (do_socio or ator.pessoa_id in _controle(con, n, dele)),
            }
        )
    return sorted(r, key=lambda x: (-x["nivel"], x["ordem"]))


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """O que subiu para esta pessoa. Muitos da mesma pessoa viram uma frase só."""
    if ator.papel == "agente":
        return []
    por_pessoa: dict[str, list[dict[str, Any]]] = {}
    for x in parados(con, ator):
        if x["para_mim"]:
            por_pessoa.setdefault(x["quem"].split()[0], []).append(x)
    r = []
    for quem, itens in por_pessoa.items():
        if len(itens) > ALERTAS_POR_PESSOA:
            r.append(
                f"{len(itens)} trabalhos parados com {quem}. O mais urgente: {_frase(itens[0])}"
            )
        else:
            r += [f"Parado com {quem}: {_frase(x)}" for x in itens]
    return r


def _frase(x: dict[str, Any]) -> str:
    caso = f" ({x['caso']})" if x["caso"] else ""
    return f"{x['titulo']}{caso}. {x['falta']}."
