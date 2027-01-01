"""Conexão entre as pessoas do escritório: o que espera cada um, pedidos, passagem de bastão,
ausências e "quem sabe".

- `onde_estamos` é a caixa de entrada (IA e tela usam a mesma).
- Pedido termina com resposta (R-87). Passagem só vale com nota completa e confirmação (R-88).
- Ausência com trabalho no período pede cobertura (R-89).
"""

import json
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from prumo import (
    agenda,
    agentes,
    arrumacao,
    assentos,
    avisos,
    boletim,
    caderno,
    catalogo,
    chamados,
    chegou,
    cobrancas,
    contagem,
    convite_email,
    copia,
    correio,
    cuidados,
    db,
    diario,
    distribuicao,
    escritorio,
    espera,
    esteira,
    etiquetas,
    fechamento,
    fluxos,
    guia,
    ias,
    levar,
    limites,
    minimo,
    noticias,
    passado,
    pedidos,
    pendencias,
    pessoas,
    primeiros_dias,
    propositura,
    protocolos,
    recados,
    remessas,
    saida,
    socorro,
    subtipos,
    tempo,
    trabalho,
    triagem,
    versao_vista,
    vigia,
    wiki,
)
from prumo import dia as lista_do_dia
from prumo.acesso import Ator, clausula_visivel, exigir_decisao, exigir_escrita
from prumo.agenda import RECEBEM_TRANSFERENCIA
from prumo.caderno import nota_visivel
from prumo.erros import Conflito, ErroPrumo, Invalido, JaExiste, SemPermissao
from prumo.relogio import agora, dizer_dia, hoje

PRAZO_ABERTO = (
    "json_extract(n.campos_json, '$.situacao') NOT IN ('cumprido', 'dispensado', 'perdido')"
)
campo = "json_extract(n.campos_json, '$.{}')".format


def notas(
    con: sqlite3.Connection,
    ator: Ator,
    onde: str,
    params: dict[str, Any] | None = None,
    ordem: str = "n.atualizada_em DESC",
    limite: int = 20,
    dia: date | None = None,
) -> list[dict[str, Any]]:
    clausula, p = clausula_visivel(ator, dia=dia)
    linhas = con.execute(
        f"SELECT n.id, n.tipo, n.titulo, n.campos_json, n.corpo_md, n.dono_id, n.versao, "
        f"n.criada_em, n.caso_id, c.titulo AS caso, "
        f"max(n.sigiloso, coalesce(c.sigiloso, 0)) AS sigiloso FROM nota n "
        f"LEFT JOIN nota c ON c.id = n.caso_id "
        f"WHERE {clausula} AND {onde} ORDER BY {ordem} LIMIT {int(limite)}",
        {**p, **(params or {})},
    ).fetchall()
    return [{**dict(x), "campos": json.loads(x["campos_json"])} for x in linhas]


def _item(n: dict[str, Any], quando: str | None, **extra: Any) -> dict[str, Any]:
    return {
        "id": n["id"],
        "tipo": n["tipo"],
        "titulo": n["titulo"],
        "caso": n["caso"] if n["caso_id"] != n["id"] else None,
        "data": quando,
        "quando": dizer_dia(quando),
        "atrasado": bool(quando and quando[:10] < hoje().isoformat()),
        "para_hoje": bool(quando and quando[:10] <= hoje().isoformat()),
        "situacao": n["campos"].get("situacao"),
        "duracao_min": n["campos"].get("duracao_min"),
        "sigiloso": bool(n["sigiloso"]),
        **extra,
    }


# ---------------------------------------------------------------- caixa de entrada

PROXIMOS = 3  # compromissos depois de hoje: o bastante para ninguém ser pego de surpresa


def equipe(banco: Path, ator: Ator) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Quem é da equipe e, dos próximos 7 dias, quem está mais livre (R-448)."""
    with db.leitura(banco) as con:
        return caderno.equipe(banco, ator), tempo.equipe(con, ator)


def _semana_da_equipe(con: sqlite3.Connection, ator: Ator, dia: date) -> list[dict[str, Any]]:
    """Na segunda, quem está com o quê, sem ninguém pedir nem configurar (R-379)."""
    from prumo import painel  # painel usa este módulo

    if dia.weekday() or ator.papel not in painel.PAPEIS:
        return []
    cada = tempo.equipe(con, ator)
    return cada if len(cada) > 1 else []


def onde_estamos(banco: Path, ator: Ator, *, foco: str = "") -> dict[str, Any]:
    """Primeira chamada de cada conversa: quem sou, o que espera por mim e o que há de novo."""
    eu = ator.pessoa_id
    dia = hoje()
    primeiros_dias.acertar(banco, ator)
    novo = versao_vista.dizer(banco, ator)
    with db.leitura(banco) as con:
        quem = pessoas.nomes(con)
        por_data = f"coalesce({campo('ate_quando')}, '9999')"
        aberto = f"{campo('situacao')} IN ('aberto', 'aceito')"

        pedidos_para_mim = [
            _item(
                n,
                n["campos"].get("ate_quando"),
                de=quem.get(n["dono_id"], ""),
                detalhes=n["corpo_md"],
                link=n["campos"].get("link"),
                devolvido=n["campos"].get("devolvido"),
                sobre=pedidos.sobre(con, ator, n["campos"]),
            )
            for n in notas(
                con, ator, f"n.tipo = 'pedido' AND {campo('para')} = :eu AND {aberto}", {}, por_data
            )
        ]
        pedidos_meus = [
            _item(
                n,
                n["campos"].get("ate_quando"),
                para=quem.get(n["campos"].get("para"), ""),
                sobre=pedidos.sobre(con, ator, n["campos"]),
            )
            for n in notas(
                con, ator, f"n.tipo = 'pedido' AND n.dono_id = :eu AND {aberto}", {}, por_data
            )
        ]
        passagens = [
            _passagem_legivel(con, n, quem)
            for n in notas(
                con,
                ator,
                f"n.tipo = 'passagem' AND {campo('de')} = :eu AND {campo('situacao')} = 'rascunho'",
            )
        ]
        meus_prazos = [
            _item(
                n,
                n["campos"].get("data_fatal"),
                interna=contagem.data_de_trabalho(n["campos"]),
                fazer=contagem.campo_de_trabalho(n["campos"]),
                campos=n["campos"],
                caso_id=n["caso_id"],
            )
            for n in notas(
                con,
                ator,
                f"n.tipo = 'prazo' AND {campo('responsavel')} = :eu AND {PRAZO_ABERTO}",
                {},
                campo("data_fatal"),
                10,
            )
        ]
        minhas_tarefas = [
            _item(n, n["campos"].get("ate_quando"), campos=n["campos"], caso_id=n["caso_id"])
            for n in notas(
                con,
                ator,
                f"n.tipo = 'tarefa' AND {campo('quem')} = :eu AND {campo('situacao')} != 'feito'",
                {},
                por_data,
                10,
            )
        ]
        na_fila = ias.na_fila(con, eu)
        compromissos, proximos = (
            [
                {**_item(n, n["campos"]["quando"]), "hora": n["campos"]["quando"][11:16]}
                for n in notas(
                    con,
                    ator,
                    f"n.tipo = 'compromisso' AND {campo('dono')} = :eu "
                    f"AND substr({campo('quando')}, 1, 10) {quais} :dia",
                    {"dia": dia.isoformat()},
                    campo("quando"),
                    limite,
                )
            ]
            for quais, limite in (("=", 20), (">", PROXIMOS))
        )
        trabalho.agrupar_ias(con, ator, meus_prazos)
        for lista in (meus_prazos, minhas_tarefas):
            for x in lista:
                x.update(trabalho.passo(con, ator, x))
                x["cliente"] = caderno.cliente_do_caso(con, ator, x["caso_id"])
                x.pop("campos")
        lados = etiquetas.dos_casos(
            con, ator, [x["caso_id"] for x in (*meus_prazos, *minhas_tarefas) if x["caso_id"]]
        )
        for x in (*meus_prazos, *minhas_tarefas):
            x["lados"] = lados.get(x.pop("caso_id"))
        conferir, a_validar = (
            trabalho.para_conferir(con, ator, foco=foco),
            esteira.a_validar(con, ator),
        )
        chegaram = [x for x in chegou.pendentes(con, ator) if x["meu"]]
        sem_destino = {x["id"] for x in chegaram}
        # pedido e entrega já têm lista própria, com o que fazer: não se repetem embaixo
        listado = {("pedido", x["id"]) for x in pedidos_para_mim}
        a_decidir = pendencias.do_ator(con, ator)
        listado |= {("pendencia", x["id"]) for x in a_decidir}
        listado |= {
            ("dispensou" if x["tipo"] == "dispensa" else "conferir", x["id"]) for x in conferir
        }
        esperas, dos_recados = espera.abertas(con, ator), recados.novos(con, ator)
        # a devolução já aparece no próprio prazo ou tarefa
        meus = {x["id"] for x in (*meus_prazos, *minhas_tarefas)}
        novidades = [
            x
            for x in avisos.novos(con, ator)
            if x["id"] not in sem_destino
            and (x["motivo"], x["id"]) not in listado
            and not (x["motivo"] == "devolvida" and x["campos"].get("trabalho") in meus)
        ]
        # tarefa nova já está na lista de tarefas: diz ali quem deixou, sem repetir embaixo
        deixadas = {
            x["id"]: x["frase"] + (f": {x['trecho']}" if x["trecho"] else "")
            for x in novidades
            if x["motivo"] == "tarefa"
        }
        for t in minhas_tarefas:
            t["frase"] = deixadas.get(t["id"], "")
        listadas = {t["id"] for t in minhas_tarefas}
        novidades = [x for x in novidades if x["motivo"] != "tarefa" or x["id"] not in listadas]
        alertas, cobrindo = _ausencias(con, ator, quem)
        respostas = chamados.respostas(con, ator)
        para_clientes = noticias.do_ator(con, ator)
        alertas = fechamento.alertas(con, ator) + cobrancas.alertas(con, ator) + alertas
        alertas = propositura.alertas(con, ator) + alertas
        fechar = fechamento.para_fechar(con, ator)
        semana_da_equipe = _semana_da_equipe(con, ator, dia)
        do_boletim = boletim.do_dia(con, ator)
        if ator.papel == "socio":
            alertas += noticias.alertas(con, ator)
        do_diario: list[str] = []
        if ator.papel in diario.PAPEIS:
            do_diario = diario.alertas(con)
            alertas = [
                *do_diario,
                *esteira.alertas(con),
                *vigia.alertas(con),
                *triagem.alertas(con, ator),
                *copia.alertas_da_casa(con),
                *alertas,
            ]
        alertas = [*protocolos.alertas(con, ator), *alertas]
        alertas += [
            *fluxos.alertas(con, ator),
            *ias.alertas(con, ator),
            *wiki.alertas(con, ator),
            *agentes.alertas(con, ator),
            *assentos.alertas(con, ator),
            *distribuicao.alertas(con, ator),
            *correio.alertas(con, ator),
            *convite_email.alertas(con, ator),
            *levar.alertas(con, ator),
            *saida.alertas(con, ator),
        ]
        if ator.papel != "agente":
            alertas = [*esteira.alarme(chegaram, a_validar), *alertas]
        alertas = [*socorro.alertas(con), *limites.alertas(con, ator), *alertas]
        ficha = ias.ficha(con, eu) if ator.papel == "agente" else None
        parado, da_equipe = _do_escritorio(con, ator)
        alertas += [a for a in da_equipe if a not in alertas]
        totais = _totais(con, ator)
        if ator.papel == "agente":  # o que espera uma pessoa não é fila
            minhas_tarefas = [x for x in minhas_tarefas if x["id"] in na_fila]
        etapas = escritorio.etapas(con, ator) if ator.papel == "socio" else []
        montagem = [e["id"] for e in etapas if not (e["pronta"] or e["pulada"] or e["com"])]
        passo = guia.passo(con, ator, etapas)
        usa = escritorio.usa(con, ator)
        primeira_vez = escritorio.primeira_vez(con, ator)
        termos = escritorio.termos(con)
        da_casa = wiki.assuntos_da_casa(con, ator)
        ve_tudo = pessoas.ve_tudo(con, eu)
        minhas_ias = [
            {"nome": x["nome"], "dito": ias.como_vai(x)}
            for x in ias.em_servico(con)
            if x["responsavel_id"] == eu
        ]
    dados = {
        "eu": {
            "id": eu,
            "nome": ator.nome,
            "papel": ator.papel,
            "escopo": ator.escopo,
            "ve_tudo": ve_tudo,
        },
        "ia": ficha,
        "versao_nova": novo,
        "minhas_ias": minhas_ias,
        "montagem": montagem,
        "passo": passo,
        "usa": usa,
        "primeira_vez": primeira_vez,
        "termos": termos,
        "regras_da_casa": da_casa,
        "hoje": compromissos,
        "proximos": proximos,
        "semana_da_equipe": semana_da_equipe,
        "boletim": do_boletim,
        "pedidos_para_mim": pedidos_para_mim,
        "passagens_para_confirmar": passagens,
        "chegou": chegaram,
        "para_conferir": conferir,
        "a_validar": a_validar,
        "a_decidir": a_decidir,
        "esperas": esperas,
        "recados": dos_recados,
        "do_prumo": respostas,
        "noticias": para_clientes,
        "fechar": fechar,
        "meus_prazos": meus_prazos,
        "minhas_tarefas": minhas_tarefas,
        "novidades": novidades,
        "pedidos_que_fiz": pedidos_meus,
        "cobrindo": cobrindo,
        "alertas": alertas,
        "diario_parado": bool(do_diario),
        "parado": parado,
        "totais": totais,
    }
    return {**dados, "dia": lista_do_dia.montar(dados)}


def _do_escritorio(con: sqlite3.Connection, ator: Ator) -> tuple[list[dict[str, Any]], list[str]]:
    """O que parou com os outros e o que falhou na casa: só sócio e controladoria veem."""
    from prumo import painel  # painel usa este módulo

    if ator.papel not in painel.PAPEIS:
        return [], []
    return painel.atencao(con, ator), painel.alertas(con, ator)


def _totais(con: sqlite3.Connection, ator: Ator) -> dict[str, int]:
    """As listas param nos primeiros: quem lê precisa saber quantos são ao todo."""
    from prumo import consultas  # idem

    if ator.papel == "agente":
        return {}
    return {
        t: consultas.contar(con, ator, {"tipo": t, "quem": consultas.EU})
        for t in ("prazo", "tarefa")
    }


def marcar_visto(banco: Path, ator: Ator, ate: int | None = None) -> dict[str, Any]:
    """Tira as novidades da caixa. `ate` limita às que a pessoa de fato viu na tela."""
    exigir_decisao(ator)  # quem leu foi a IA, e não a pessoa
    with db.transacao(banco) as con:
        cur = con.execute(
            "UPDATE aviso SET visto_em = :agora WHERE pessoa_id = :eu AND visto_em IS NULL "
            "AND (:ate IS NULL OR ordem <= :ate)",
            {"agora": agora(), "eu": ator.pessoa_id, "ate": ate},
        )
        con.execute(
            "UPDATE chamado SET visto_em = ? WHERE pessoa_id = ? AND respondido_em IS NOT NULL "
            "AND visto_em IS NULL",
            (agora(), ator.pessoa_id),
        )
        # "entraram no seu nome" pede um sim ou um não: ler a lista não responde
        n = cur.rowcount + recados.vistos(con, ator)
    return {"vistas": n, "mensagem": f"{n} novidade(s) marcada(s) como lida."}


def concluir_tarefa(banco: Path, ator: Ator, tarefa_id: str, feito: bool = True) -> dict[str, Any]:
    with db.transacao(banco) as con:
        linha = nota_visivel(con, ator, tarefa_id)
        if linha["tipo"] != "tarefa":
            raise Invalido(f"{tarefa_id} não é um prazo interno.")
        avisos.visto(con, ator, tarefa_id)
        return caderno.aplicar_mudanca(
            con, ator, linha, {"situacao": "feito" if feito else "a_fazer"}
        )


# ---------------------------------------------------------------- passagem de bastão (R-88)

RESPONSAVEL = {"caso": "responsavel", "prazo": "responsavel", "tarefa": "quem"}
PARTES_DA_NOTA = {
    "quadro": "como está hoje",
    "pendencias": "o que está pendente",
    "riscos": "riscos (ou 'nenhum')",
    "proximos_passos": "o que fazer primeiro",
}


def _passagem_legivel(
    con: sqlite3.Connection, n: dict[str, Any], quem: dict[str, str]
) -> dict[str, Any]:
    c = n["campos"]
    item = con.execute("SELECT id, tipo, titulo FROM nota WHERE id = ?", (c["item"],)).fetchone()
    return {
        "id": n["id"],
        "item": dict(item),
        "de": quem.get(c["de"], ""),
        "para": quem.get(c["para"], ""),
        "situacao": c["situacao"],
        **{p: c.get(p, "") for p in PARTES_DA_NOTA},
    }


def _vai_junto(con: sqlite3.Connection, ator: Ator, caso_id: str, de: str) -> list[dict[str, Any]]:
    """Ao passar um caso, o que ele tem em aberto com a mesma pessoa vai junto."""
    return notas(
        con,
        ator,
        "n.caso_id = :caso AND n.visibilidade = 'escritorio' AND ("
        f"(n.tipo = 'prazo' AND {campo('responsavel')} = :de AND {PRAZO_ABERTO}) OR "
        f"(n.tipo = 'tarefa' AND {campo('quem')} = :de AND {campo('situacao')} != 'feito') OR "
        f"(n.tipo = 'compromisso' AND {campo('dono')} = :de "
        f"AND substr({campo('quando')}, 1, 10) >= :dia))",
        {"caso": caso_id, "de": de, "dia": hoje().isoformat()},
        "n.tipo, n.id",
        500,
    )


def _pode_passar(con: sqlite3.Connection, ator: Ator, tipo: str, de: str) -> bool:
    return (
        ator.pessoa_id == de
        or ator.papel == "socio"
        or (ator.papel == "controladoria" and tipo in ("prazo", "tarefa"))
        or (ias.ficha(con, de) or {}).get("responsavel_id") == ator.pessoa_id
    )


def passar(
    banco: Path,
    ator: Ator,
    item: str | None = None,
    para: str | None = None,
    quadro: str = "",
    pendencias: str = "",
    riscos: str = "",
    proximos_passos: str = "",
    confirmar: str | None = None,
    cancelar: str | None = None,
) -> dict[str, Any]:
    """Rascunha (item + para + nota), confirma ou cancela uma passagem."""
    if sum(bool(x) for x in (item, confirmar, cancelar)) != 1:
        raise Invalido(
            "Diga uma coisa por vez: `item` (com `para` e a nota), `confirmar` ou `cancelar`."
        )
    exigir_escrita(ator, "passagem")
    if confirmar:
        exigir_decisao(ator)
    if item and para:
        with db.leitura(banco) as con:
            linha = nota_visivel(con, ator, item)
            solto = json.loads(linha["campos_json"]).get(distribuicao.ESPERA)
        if linha["tipo"] == "cliente" or solto:
            return distribuicao.distribuir(banco, ator, item, para)
        if primeiros_dias.e_passo(linha):  # sem histórico a contar: vale na hora (R-513)
            return primeiros_dias.passar(banco, ator, item, para)
    with db.transacao(banco) as con:
        if confirmar or cancelar:
            return _concluir_passagem(con, ator, confirmar or cancelar, bool(confirmar))
        nota = {
            "quadro": quadro.strip(),
            "pendencias": pendencias.strip(),
            "riscos": riscos.strip(),
            "proximos_passos": proximos_passos.strip(),
        }
        return _rascunhar(con, ator, item, para, nota)


def _rascunhar(
    con: sqlite3.Connection, ator: Ator, item: str, para: str | None, nota: dict[str, str]
) -> dict[str, Any]:
    linha = nota_visivel(con, ator, item)
    if linha["tipo"] not in RESPONSAVEL:
        raise Invalido(
            f"Não se passa {linha['tipo']}: só cliente, caso ou prazo.",
            "Para compromisso, use `mover_compromisso`: `quando` remarca, `dono` transfere.",
            regra="R-88",
        )
    if linha["visibilidade"] == "privado":
        raise Invalido("Esta nota é privada: só quem criou a vê.", "Registre-a como do escritório.")
    if not para:
        raise Invalido("Falta dizer para quem (`para`).")
    campos = json.loads(linha["campos_json"])
    de = campos.get(RESPONSAVEL[linha["tipo"]]) or ator.pessoa_id
    quem = pessoas.nomes(con)
    if not _pode_passar(con, ator, linha["tipo"], de):
        raise SemPermissao(
            f"Quem passa é {quem.get(de)}, responsável hoje, ou um sócio.", regra="R-88"
        )
    destino = pessoas.resolver(con, para, ator.pessoa_id)
    if destino == de:
        raise Invalido(f"{quem.get(destino)} já é responsável.")
    papel = avisos.como_ator(con, destino).papel
    if papel == "agente" or (linha["tipo"] != "tarefa" and papel not in RECEBEM_TRANSFERENCIA):
        raise Invalido(f"{quem.get(destino)} é {papel}: passe para um advogado ou sócio.")
    # um caso sigiloso abre para quem vira responsável; prazo ou tarefa, não
    if linha["tipo"] != "caso" and not caderno.alcanca(con, ator, destino, item):
        raise SemPermissao(
            f"{quem.get(destino)} não tem acesso ao caso.",
            "Inclua a pessoa como participante do caso antes de passar.",
            regra="R-40, R-95",
        )
    faltam = [f"{c} ({d})" for c, d in PARTES_DA_NOTA.items() if not nota[c]]
    if faltam:
        raise Invalido(
            "A nota de passagem está incompleta. Falta: " + ", ".join(faltam) + ".",
            "Leia `contexto_do_caso`, rascunhe o que falta e confira com a pessoa.",
            regra="R-88",
        )
    for antiga in notas(
        con,
        ator,
        f"n.tipo = 'passagem' AND {campo('item')} = :i AND {campo('situacao')} = 'rascunho'",
        {"i": item},
    ):
        _mudar_situacao(con, ator, antiga["id"], "cancelada")
    r = caderno.registrar_em(
        con, ator, "passagem", {"item": item, "de": de, "para": destino, **nota}
    )
    junto = _vai_junto(con, ator, item, de) if linha["tipo"] == "caso" else []
    alertas = _alerta_ausente(con, ator, destino, quem)
    dia = hoje().isoformat()
    vencidos = [
        n["titulo"]
        for n in ([{"tipo": linha["tipo"], "titulo": linha["titulo"], "campos": campos}, *junto])
        if n["tipo"] == "prazo"
        and n["campos"]["data_fatal"] < dia
        and n["campos"]["situacao"] not in cuidados.ENCERRADO
    ]
    if vencidos:
        alertas.append(
            f"Já venceu e segue aberto: {'; '.join(vencidos)}. Quem recebe e quem controla serão "
            "avisados disso."
        )
    return {
        "id": r["id"],
        "situacao": "rascunho",
        "vai_junto": [f"{subtipos.dito(n['tipo'])}: {n['titulo']}" for n in junto],
        **({"alertas": alertas} if alertas else {}),
        "mensagem": (
            f"Rascunho pronto: {linha['titulo']}, de {quem.get(de)} para {quem.get(destino)}. "
            f"Ainda não vale. Mostre a nota à pessoa e, com o ok dela, chame "
            f"passar(confirmar='{r['id']}')."
        ),
    }


def _alerta_ausente(
    con: sqlite3.Connection, ator: Ator, pessoa: str, quem: dict[str, str]
) -> list[str]:
    fora = notas(
        con,
        ator,
        f"n.tipo = 'ausencia' AND {campo('pessoa')} = :p AND {campo('fim')} >= :dia "
        f"AND {campo('inicio')} <= :ate",
        {"p": pessoa, "dia": hoje().isoformat(), "ate": (hoje() + timedelta(days=14)).isoformat()},
    )
    if not fora:
        return []
    c = fora[0]["campos"]
    return [f"{quem.get(pessoa)} estará fora de {_br(c['inicio'])} a {_br(c['fim'])}."]


def _mudar_situacao(
    con: sqlite3.Connection, ator: Ator, passagem_id: str, situacao: str
) -> dict[str, Any]:
    linha = nota_visivel(con, ator, passagem_id)
    return caderno.aplicar_mudanca(
        con, ator, linha, {"situacao": situacao}, liberar=("situacao",), acao=situacao
    )


def _concluir_passagem(
    con: sqlite3.Connection, ator: Ator, passagem_id: str, confirma: bool
) -> dict[str, Any]:
    linha = nota_visivel(con, ator, passagem_id)
    if linha["tipo"] != "passagem":
        raise Invalido(f"{passagem_id} não é uma passagem.")
    c = json.loads(linha["campos_json"])
    if c["situacao"] != "rascunho":
        raise Conflito(f"Esta passagem já foi {c['situacao']}.")
    quem = pessoas.nomes(con)
    item = nota_visivel(con, ator, c["item"])
    if not _pode_passar(con, ator, item["tipo"], c["de"]):
        raise SemPermissao(f"Quem confirma é {quem.get(c['de'])} ou um sócio.", regra="R-88")
    if not confirma:
        _mudar_situacao(con, ator, passagem_id, "cancelada")
        return {"id": passagem_id, "situacao": "cancelada", "mensagem": "Passagem cancelada."}

    dados = json.loads(item["campos_json"])
    chave = RESPONSAVEL[item["tipo"]]
    if dados.get(chave) and dados[chave] != c["de"]:
        raise Conflito(
            f"O responsável mudou desde o rascunho (agora é {quem.get(dados[chave])}).",
            "Faça uma nova passagem.",
        )
    junto = _vai_junto(con, ator, item["id"], c["de"]) if item["tipo"] == "caso" else []
    mudancas: dict[str, Any] = {chave: c["para"]}
    de = avisos.como_ator(con, c["de"])
    if item["tipo"] == "caso" and de and (item["sigiloso"] or pessoas.so_os_seus(con, de)):
        # quem passa segue vendo o caso, para tirar dúvidas de quem recebe
        mudancas["participantes"] = sorted({*dados.get("participantes", []), c["de"]})
    # a passagem é confirmada antes: quem passa um item sem caso ainda a enxerga
    _mudar_situacao(con, ator, passagem_id, "confirmada")
    caderno.aplicar_mudanca(
        con, ator, item, mudancas, liberar=(chave,), acao="passou", avisar=False
    )
    for n in junto:
        campo_dono = "dono" if n["tipo"] == "compromisso" else RESPONSAVEL[n["tipo"]]
        caderno.aplicar_mudanca(
            con,
            ator,
            nota_visivel(con, ator, n["id"]),
            {campo_dono: c["para"]},
            liberar=(campo_dono,),
            acao="passou",
            avisar=False,
        )
    avisos.avisar(con, ator, c["para"], "passagem", passagem_id)
    avisos.avisar(con, ator, c["de"], "passaram", c["item"])
    return {
        "id": passagem_id,
        "situacao": "confirmada",
        "item": item["id"],
        "foi_junto": len(junto),
        "mensagem": f"{item['titulo']} agora é de {quem.get(c['para'])}"
        + (f", com {len(junto)} item(ns) em aberto." if junto else "."),
    }


# ---------------------------------------------------------------- ausência e cobertura (R-89)


def _br(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}"


def trabalho_no_periodo(
    con: sqlite3.Connection,
    ator: Ator,
    pessoa: str,
    inicio: str,
    fim: str,
    dia: date | None = None,
) -> list[dict[str, Any]]:
    """Prazos fatais, compromissos e revisões de alguém no período, do que o ator pode ver."""
    achadas = notas(
        con,
        ator,
        f"((n.tipo = 'prazo' AND {campo('responsavel')} = :p AND {PRAZO_ABERTO} "
        f"AND {campo('data_fatal')} BETWEEN :i AND :f) OR "
        f"(n.tipo = 'compromisso' AND {campo('dono')} = :p "
        f"AND substr({campo('quando')}, 1, 10) BETWEEN :i AND :f) OR "
        f"(n.tipo = 'processo' AND {campo('situacao')} = 'ativo' "
        f"AND {campo('proxima_revisao')} BETWEEN :i AND :f "
        "AND json_extract(c.campos_json, '$.responsavel') = :p))",
        {"p": pessoa, "i": inicio, "f": fim},
        limite=100,
        dia=dia,
    )
    datas = {"prazo": "data_fatal", "compromisso": "quando", "processo": "proxima_revisao"}
    itens = [_item(n, n["campos"][datas[n["tipo"]]]) for n in achadas]
    return sorted(itens, key=lambda x: x["data"])


def alertas_de_ausencia(con: sqlite3.Connection, ator: Ator, c: dict[str, Any]) -> list[str]:
    itens = trabalho_no_periodo(con, ator, c["pessoa"], c["inicio"], c["fim"])
    if not itens:
        return []
    quem = pessoas.nomes(con)
    nome, periodo = quem.get(c["pessoa"]), f"{_br(c['inicio'])} a {_br(c['fim'])}"
    if not c.get("cobre"):
        return [
            f"{nome} estará fora de {periodo} com {len(itens)} item(ns) no período e sem ninguém "
            "cobrindo."
        ]
    alertas = []
    comeco = max(date.fromisoformat(c["inicio"]), hoje())
    cegos = [i for i in itens if not avisos.enxerga(con, c["cobre"], i["id"], comeco)]
    if cegos:
        alertas.append(
            f"{quem.get(c['cobre'])} cobre {nome} de {periodo}, mas não tem acesso a "
            f"{len(cegos)} item(ns) sigiloso(s)."
        )
    return alertas


def _o_que_a_cobertura_abre(con: sqlite3.Connection, c: dict[str, Any]) -> list[str]:
    """Dito uma vez, a quem registra: na caixa de cada dia seria ruído (R-192)."""
    cobre = avisos.como_ator(con, c["cobre"]) if c.get("cobre") else None
    if not cobre or not pessoas.so_os_seus(con, cobre):
        return []
    nome = pessoas.nomes(con).get(c["pessoa"])
    return [
        f"De {_br(c['inicio'])} a {_br(c['fim'])}, {cobre.nome} vê os casos de {nome}, menos os "
        "sigilosos. Depois, não."
    ]


def _ausencias(
    con: sqlite3.Connection, ator: Ator, quem: dict[str, str]
) -> tuple[list[str], list[dict[str, Any]]]:
    dia, logo = hoje(), hoje() + timedelta(days=14)
    futuras = notas(
        con,
        ator,
        f"n.tipo = 'ausencia' AND {campo('fim')} >= :dia AND {campo('inicio')} <= :logo",
        {"dia": dia.isoformat(), "logo": logo.isoformat()},
        campo("inicio"),
    )
    alertas: list[str] = []
    cobrindo = []
    for n in futuras:
        c = n["campos"]
        if c["pessoa"] == ator.pessoa_id or ator.papel in ("controladoria", "socio"):
            alertas += alertas_de_ausencia(con, ator, c)
        if c.get("cobre") == ator.pessoa_id:
            inicio = max(c["inicio"], dia.isoformat())
            cobrindo.append(
                {
                    "pessoa": quem.get(c["pessoa"]),
                    "periodo": f"{_br(c['inicio'])} a {_br(c['fim'])}",
                    # desde já, o que vai vencer: quem cobre precisa se preparar
                    "itens": trabalho_no_periodo(
                        con, ator, c["pessoa"], inicio, c["fim"], date.fromisoformat(inicio)
                    ),
                }
            )
    return alertas, cobrindo


def _ninguem_cuida(con: sqlite3.Connection, cliente_id: str) -> list[str]:
    """A secretaria cadastra para um advogado: sem dizer qual, ele procuraria e não acharia."""
    x = con.execute(
        "SELECT json_extract(campos_json, '$.responsavel') AS r FROM nota WHERE id = ?",
        (cliente_id,),
    ).fetchone()
    fechado = con.execute(
        "SELECT 1 FROM pessoa WHERE papel = 'advogado' AND ativo = 1 AND ve_tudo = 0"
    ).fetchone()
    if x["r"] or not fechado:
        return []
    return [
        "Falta dizer qual advogado cuida deste cliente (`responsavel`): sem isso, ele não o vê."
    ]


def _ja_e_cliente(banco: Path, ator: Ator, campos: dict[str, Any]) -> None:
    """ "O telefone da Maria mudou" não é um contato novo. Quem diz o papel sabe o que quer."""
    nome = pessoas.normalizar(str(campos.get("nome") or ""))
    if not nome or campos.get("papel"):
        return
    with db.leitura(banco) as con:
        for x in notas(con, ator, "n.tipo = 'cliente'"):
            if pessoas.normalizar(x["titulo"]) == nome:
                raise JaExiste(
                    f"{x['titulo']} já é cliente ({x['id']}).",
                    f"Para mudar o cadastro, `atualizar` {x['id']}. Se é outra pessoa, diga o "
                    "`papel` dela.",
                )


def _processo_e_caso(banco: Path, ator: Ator, dados: dict[str, Any]) -> dict[str, Any]:
    """Processo com o cliente, sem o caso: o caso é o jeito de o Prumo juntar os dois, e nasce
    junto (R-510)."""
    campos = dict(dados.pop("campos"))
    do_caso = {
        k: campos.pop(k)
        for k in ("cliente", "parte_contraria", "polo", "area", "responsavel", "sigiloso")
        if k in campos
    }
    if not do_caso.get("cliente"):
        raise Invalido(
            "De qual cliente é este processo?",
            "Mande `cliente`. É mais um processo de um caso que já existe: mande `caso`.",
            regra="R-510",
        )
    with db.transacao(banco) as con:
        cliente = caderno.achar(con, ator, str(do_caso["cliente"]), ("cliente",))
        if numero := campos.get("numero") or dados.get("titulo"):
            try:
                ja = caderno.achar(con, ator, str(numero), ("processo",))
            except ErroPrumo:
                pass  # é novo, ou é de um caso que esta pessoa não vê
            else:
                return {
                    **{k: ja[k] for k in ("id", "tipo", "titulo", "versao")},
                    "caso": ja["caso_id"],
                    "repetida": True,
                    "mensagem": f"{ja['titulo']} já está na carteira. Não dupliquei.",
                }
        outra = do_caso.get("parte_contraria") or campos.get("numero") or "processo"
        titulo = f"{cliente['titulo']} {'x' if 'parte_contraria' in do_caso else '—'} {outra}"
        if minimo.ja_ha(con, titulo) and campos.get("numero"):
            titulo = f"{titulo} ({campos['numero']})"
        caso = caderno.registrar_em(
            con,
            ator,
            "caso",
            {
                **do_caso,
                "cliente": cliente["id"],
                "titulo": titulo,
            },
            servico=False,
        )
        r = caderno.registrar_em(
            con, ator, "processo", {**campos, "caso": caso["id"]}, servico=False, **dados
        )
        if any(x["id"] == r["id"] for x in passado.faltam(con, -1)):
            r["alertas"] = [*r.get("alertas", []), passado.AVISO]
        mandar = propositura.procuracao_e_contrato(con, ator, caso["id"])
    r["alertas"] = [*caso.get("alertas", []), *r.get("alertas", []), *mandar]
    return r | {"caso": caso["id"]}


def registrar(banco: Path, ator: Ator, tipo: str, **dados: Any) -> dict[str, Any]:
    """`caderno.registrar` com os alertas que dependem do resto do escritório (ausência)."""
    if catalogo.igual(tipo) in catalogo.ARQUIVOS and not (dados.get("campos") or {}).get("link"):
        raise Invalido(
            f"Falta o `link` do arquivo ({tipo}).",
            "Arquivo é tipo documento, com `link` e `cliente` ou `caso`. Peça feita: `entregar`.",
        )
    tipo, dados["campos"], do_subtipo = subtipos.ao_registrar(
        tipo, dados.get("campos"), dados.get("titulo")
    )
    tipo, pelo_nome = catalogo.qual(tipo)
    if pelo_nome:
        dados["campos"] = {**pelo_nome, **(dados.get("campos") or {})}
    dados["campos"], dados["titulo"], dados["corpo_md"] = catalogo.aproveitar(
        tipo, dados.get("campos"), dados.get("titulo"), dados.get("corpo_md") or ""
    )
    if tipo == "pendencia":
        return pendencias.abrir(banco, ator, **dados)
    if tipo == "publicacao":
        return chegou.registrar_publicacao(banco, ator, **dados)
    if tipo == "chegada" and remessas.e_email(dados.get("campos")):
        return remessas.receber(banco, ator, **dados)
    if tipo == "contato":
        _ja_e_cliente(banco, ator, dados.get("campos") or {})
    if tipo == "processo" and not dados["campos"].get("caso"):
        return _processo_e_caso(banco, ator, dados)
    r = caderno.registrar(banco, ator, tipo, **dados)
    if r.get("repetida"):
        return r
    if do_subtipo:
        r["alertas"] = [do_subtipo, *r.get("alertas", [])]
    if ja_existe := tipo in arrumacao.JUNTAVEIS and arrumacao.parecidos(banco, ator, r["id"]):
        r["alertas"] = [*r.get("alertas", []), *ja_existe]
    if tipo == "cliente" and ator.papel == "secretaria":
        with db.leitura(banco) as con:
            falta = _ninguem_cuida(con, r["id"])
        if falta:
            r["alertas"] = [*r.get("alertas", []), *falta]
    if tipo == "processo":
        with db.leitura(banco) as con:
            if any(x["id"] == r["id"] for x in passado.faltam(con, -1)):
                r["alertas"] = [*r.get("alertas", []), passado.AVISO]
    if tipo == "caso":
        with db.leitura(banco) as con:
            mandar = propositura.procuracao_e_contrato(con, ator, r["id"])
        r["alertas"] = [*r.get("alertas", []), *mandar]
    if tipo == "ausencia":
        with db.leitura(banco) as con:
            c = json.loads(nota_visivel(con, ator, r["id"])["campos_json"])
            alertas = alertas_de_ausencia(con, ator, c) + _o_que_a_cobertura_abre(con, c)
        if alertas:
            r["alertas"] = [*r.get("alertas", []), *alertas]
    return r


def atualizar(
    banco: Path,
    ator: Ator,
    nota_id: str,
    versao: int | None = None,
    campos: dict[str, Any] | None = None,
    titulo: str | None = None,
    corpo_md: str | None = None,
    acrescentar_ao_corpo: str | None = None,
    ligar_a: str = "",
    rotulo: str = "relacionado",
) -> dict[str, Any]:
    """Muda a nota, liga a outra, ou os dois de uma vez: ou grava tudo, ou nada (R-238)."""
    textos = {
        "titulo": titulo,
        "corpo_md": corpo_md,
        "acrescentar_ao_corpo": acrescentar_ao_corpo,
    }
    muda = bool(campos) or any(t is not None for t in textos.values())
    if not muda and not ligar_a:
        raise Invalido(
            "Não veio nada para mudar.", "Mande `campos`, `titulo`, `corpo_md` ou `ligar_a`."
        )
    r: dict[str, Any] = {}
    with db.transacao(banco) as con:
        limites.exigir_calma(con, ator)
        if muda:
            tipo = nota_visivel(con, ator, nota_id)["tipo"]
            campos, da_agenda = subtipos.ao_mudar(tipo, campos), tipo == "compromisso"
            # remarcar ou transferir não apaga o que outro escreveu: dispensa ler antes
            so_move = (
                da_agenda
                and set(campos or {}) <= {"quando", "dono"}
                and all(t is None for t in textos.values())
            )
            if versao is None and not so_move:
                raise Invalido(
                    "Falta a `versao`.", "Leia a nota com `ler` e mande a versão que vier."
                )
            servico = agenda if da_agenda else caderno
            r = servico.atualizar_em(con, ator, nota_id, versao, campos, **textos)
        if ligar_a:
            outra = caderno.achar(con, ator, ligar_a)["id"]  # caso, cliente ou processo: o nome
            r["vinculo"] = caderno.vincular_em(con, ator, nota_id, outra, rotulo)
    return r if muda else r["vinculo"]


# ---------------------------------------------------------------- quem sabe (R-95)

_VAZIAS = {"para", "sobre", "como", "quem", "sabe", "com", "que", "dos", "das", "por", "uma", "nos"}


def quem_sabe(banco: Path, ator: Ator, assunto: str) -> dict[str, Any]:
    """Quem do escritório já trabalhou com um assunto, com as notas que mostram isso.

    Conta só o que quem pergunta pode ver: experiência em caso sigiloso não é inferida.
    """
    palavras = [
        p
        for p in re.findall(r"\w+", assunto)
        if len(p) > 2 and pessoas.normalizar(p) not in _VAZIAS
    ]
    if not palavras:
        raise Invalido("Diga o assunto em uma ou mais palavras.", "Ex.: 'FIES', 'horas extras'.")
    clausula, params = clausula_visivel(ator)
    with db.leitura(banco) as con:
        achados: list[sqlite3.Row] = []
        for juncao in (" AND ", " OR "):  # primeiro tudo; se nada, qualquer palavra
            achados = con.execute(
                f"SELECT n.id, n.tipo, n.titulo, n.dono_id, n.caso_id, "
                f"json_extract(c.campos_json, '$.responsavel') AS responsavel, "
                f"c.titulo AS caso_titulo "
                f"FROM nota_busca b JOIN nota n ON n.id = b.nota_id "
                f"LEFT JOIN nota c ON c.id = n.caso_id "
                f"WHERE nota_busca MATCH :q AND {clausula} "
                f"ORDER BY bm25(nota_busca) LIMIT 80",
                {**params, "q": juncao.join(f'"{p}"*' for p in palavras)},
            ).fetchall()
            if achados:
                break
        equipe = {p["id"]: p for p in pessoas.listar(con) if p["papel"] != "agente"}
        parcial = pessoas.so_os_seus(con, ator)
        # a tese é de todos; o caso de onde ela saiu, não
        alheios = {
            n["caso_id"]
            for n in achados
            if n["tipo"] == "conhecimento"
            and n["caso_id"]
            and not avisos.enxerga(con, ator.pessoa_id, n["caso_id"])
        }
    pontos: dict[str, dict[str, tuple[int, str]]] = {}

    def somar(pessoa: str | None, nota_id: str, peso: int, prova: str) -> None:
        if pessoa in equipe:
            provas = pontos.setdefault(pessoa, {})
            if peso > provas.get(nota_id, (0, ""))[0]:
                provas[nota_id] = (peso, prova)

    for n in achados:
        if n["caso_id"] and n["caso_id"] not in alheios:
            somar(n["responsavel"], n["caso_id"], 3, f"responsável: {n['caso_titulo']}")
        if n["tipo"] == "conhecimento":
            somar(n["dono_id"], n["id"], 3, f"escreveu: {n['titulo']}")
        elif n["tipo"] in ("nota", "comentario"):
            somar(n["dono_id"], n["id"], 1, f"anotou: {n['titulo']}")
    ordem = sorted(pontos.items(), key=lambda kv: -sum(p for p, _ in kv[1].values()))
    return {
        "assunto": assunto,
        "parcial": parcial,
        "pessoas": [
            {
                "id": pid,
                "nome": equipe[pid]["nome"],
                "papel": equipe[pid]["papel"],
                "porque": [
                    {"id": nid, "texto": texto}
                    for nid, (_, texto) in sorted(provas.items(), key=lambda kv: -kv[1][0])[:3]
                ],
            }
            for pid, provas in ordem[:5]
        ],
    }
