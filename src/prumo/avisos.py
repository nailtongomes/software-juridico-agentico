"""Novidades da caixa de entrada: quem precisa saber do que os outros fizeram (R-31, R-88, R-100).

Tudo é passivo: grava uma linha em `aviso`, que a pessoa vê quando abre a IA ou a tela. Quem não
pode ver a nota nunca é avisado dela (R-95); quem escreveu recebe um alerta dizendo isso.
"""

import json
import re
import sqlite3
from datetime import date
from typing import Any

from prumo import cuidados, pessoas
from prumo.acesso import Ator, clausula_visivel, por_onde
from prumo.relogio import agora, hoje

# tipo → (campo com a pessoa, motivo do aviso)
DESTINATARIO = {
    "compromisso": ("dono", "agenda"),
    "prazo": ("responsavel", "prazo"),
    "tarefa": ("quem", "tarefa"),
    "caso": ("responsavel", "caso"),
    "ausencia": ("cobre", "cobertura"),
    "contrato": ("responsavel", "contrato"),
    "lead": ("responsavel", "lead"),
    "pedido": ("para", "pedido"),
    "pendencia": ("para", "pendencia"),
}

FRASES = {
    "agenda": "{quem} colocou na sua agenda",
    "no_seu_caso": "{quem} marcou algo num caso seu, na agenda de outra pessoa",
    "remarcado": "{quem} mudou o horário",
    "saiu_da_agenda": "{quem} tirou da sua agenda e passou para outra pessoa",
    "saiu": "{quem} tirou da lista: tinha entrado por engano",
    "voltou": "{quem} trouxe de volta: tinha saído por engano",
    "prazo": "{quem} deixou um prazo com você",
    "tarefa": "{quem} deixou uma tarefa com você",
    "caso": "{quem} deixou um caso com você",
    "contrato": "{quem} deixou um contrato de honorários com você",
    "lead": "{quem} deixou um possível cliente com você",
    "acompanha": "{quem} incluiu você na conversa com um possível cliente",
    "documento": "Chegou documento por e-mail",
    "andamento": "Andamento novo no tribunal",
    "padrao": "{quem} definiu como nomear pastas e arquivos",
    "orientacao": "{quem} mudou uma regra da casa",
    "receita_sugerida": "{quem} sugeriu uma receita: falta um sócio ou a controladoria decidir",
    "receita_aceita": "{quem} aceitou a receita que você sugeriu: agora ela é da casa",
    "receita_fechada": "{quem} fechou a sua sugestão de receita: juntou a outra ou não vai usar",
    "participa": "{quem} incluiu você no caso",
    "cobertura": "{quem} indicou você para cobrir",
    "mencao": "{quem} citou você",
    "passagem": "{quem} passou para você",
    "chegou": "Publicação de um caso seu",
    "radar": "Pode haver processo novo contra um cliente seu",
    "rede": "Mensagem de outro advogado, pela rede",
    "aprovada": "{quem} conferiu e aprovou",
    "devolvida": "{quem} devolveu para você corrigir",
    "cumprido": "{quem} cumpriu o prazo",
    "data_mudou": "{quem} mudou a data fatal deste prazo",
    "mexeu_vencido": "{quem} mexeu num prazo que já tinha vencido",
    "liberada": "Pode começar: acabou o que vinha antes",
    "dispensou": "{quem} dispensou um prazo seu: está certo?",
    "reaberto": "{quem} reabriu o prazo que você tinha dispensado",
    "passaram": "{quem} passou para outra pessoa o que estava com você",
    "ciencia": "{quem} deu por lida, sem providência, uma publicação de caso seu",
    "contestado": "{quem} viu erro na data do prazo",
    "data_do_diario": "O diário trouxe outra data para a publicação deste prazo: confira a conta",
    "perdido": "{quem} registrou prazo perdido",
    "pedido": "{quem} pediu algo a você",
    "conferir": "{quem} terminou: falta você conferir",
    "feita": "Ficou pronta a tarefa que você passou",
    "pedido_aceito": "{quem} vai fazer o que você pediu",
    "pedido_atendido": "{quem} fez o que você pediu",
    "pedido_devolvido": "{quem} olhou o que você fez: falta corrigir",
    "pedido_recusado": "{quem} não pode fazer o que você pediu",
    "pedido_cancelado": "{quem} cancelou o pedido",
    "pendencia": "{quem} precisa que você decida",
    "pendencia_decidida": "{quem} decidiu",
    "protocolado": "Protocolado: o comprovante chegou",
    "protocolo_falhou": "Não foi protocolado: precisa de você",
    "protocolo_conferir": "Confira no tribunal se o protocolo saiu",
}


DE_FLUXO = {
    "tarefa": "Um fluxo do escritório abriu uma tarefa para você",
    "prazo": "Um fluxo do escritório abriu um prazo para você",
}
COM_TRECHO = ("mencao", "contestado")  # o aviso só faz sentido com o que foi escrito
COM_RESPOSTA = ("pedido_atendido", "pedido_recusado", "pedido_aceito", "pendencia_decidida")


def como_ator(con: sqlite3.Connection, pessoa_id: str) -> Ator | None:
    linha = con.execute(
        "SELECT id, nome, papel FROM pessoa WHERE id = ? AND ativo = 1", (pessoa_id,)
    ).fetchone()
    return Ator(linha["id"], linha["nome"], linha["papel"]) if linha else None


def enxerga(con: sqlite3.Connection, pessoa_id: str, nota_id: str, dia: date | None = None) -> bool:
    alvo = como_ator(con, pessoa_id)
    if not alvo:
        return False
    clausula, params = clausula_visivel(alvo, dia=dia)
    return bool(
        con.execute(
            f"SELECT 1 FROM nota n WHERE n.id = :id AND {clausula}", {**params, "id": nota_id}
        ).fetchone()
    )


def avisar(con: sqlite3.Connection, ator: Ator, pessoa_id: str, motivo: str, nota_id: str) -> bool:
    """Grava a novidade. Devolve False se a pessoa não pode ver a nota."""
    if pessoa_id == ator.pessoa_id and ator.via != "extensao":  # o que um sistema fez é novidade
        return True
    if not enxerga(con, pessoa_id, nota_id):
        return False
    con.execute(
        "INSERT INTO aviso (pessoa_id, motivo, nota_id, por, quando, via, agente, ordem) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, (SELECT coalesce(max(ordem), 0) + 1 FROM aviso)) "
        "ON CONFLICT (pessoa_id, motivo, nota_id) WHERE visto_em IS NULL "
        "DO UPDATE SET por = excluded.por, quando = excluded.quando, via = excluded.via, "
        "agente = excluded.agente, ordem = excluded.ordem",
        (pessoa_id, motivo, nota_id, ator.pessoa_id, agora(), ator.via, ator.agente or None),
    )
    return True


def mencoes(con: sqlite3.Connection, texto: str) -> tuple[dict[str, str], list[str]]:
    """Acha `@Bruno` e `@Bruno Costa`. Devolve {id: nome} e as menções ambíguas."""
    equipe = [
        (p["id"], p["nome"], pessoas.normalizar(p["nome"]).split()) for p in pessoas.listar(con)
    ]
    achadas: dict[str, str] = {}
    ambiguas: list[str] = []
    for m in re.finditer(r"(?<![\w.])@(\w[^\n@]{0,60})", texto):
        palavras = re.findall(r"\w+", pessoas.normalizar(m.group(1)))
        pontos = []
        for pid, nome, partes in equipe:
            iguais = 0
            for a, b in zip(partes, palavras, strict=False):
                if a != b:
                    break
                iguais += 1
            if iguais:
                pontos.append((iguais, pid, nome))
        if not pontos:
            continue
        melhor = max(p[0] for p in pontos)
        melhores = [p for p in pontos if p[0] == melhor]
        if len(melhores) > 1:
            ambiguas.append(" ou ".join(p[2] for p in melhores))
        else:
            achadas[melhores[0][1]] = melhores[0][2]
    return achadas, ambiguas


def _da_wiki(
    con: sqlite3.Connection,
    ator: Ator,
    nota_id: str,
    campos: dict[str, Any],
    antes: dict[str, Any],
) -> None:
    """Regra que vale chega a todos; sugestão, a quem decide; a decisão, a quem sugeriu (R-267)."""
    autor = campos.get("sugerida_por")
    if campos.get("situacao") == "sugestao":
        if ator.pessoa_id != autor:
            if not campos.get("texto"):
                avisar(con, ator, autor, "receita_fechada", nota_id)
        elif campos.get("texto"):
            for p in pessoas.listar(con):
                if p["papel"] in ("socio", "controladoria"):
                    avisar(con, ator, p["id"], "receita_sugerida", nota_id)
        return
    aceita = antes.get("situacao") == "sugestao"
    for p in pessoas.listar(con):  # vale para a IA de todos: ninguém descobre depois
        if p["papel"] != "agente":
            motivo = "receita_aceita" if aceita and p["id"] == autor else "orientacao"
            avisar(con, ator, p["id"], motivo, nota_id)


def apos_gravar(
    con: sqlite3.Connection,
    ator: Ator,
    tipo: str,
    nota_id: str,
    campos: dict[str, Any],
    antigos: dict[str, Any] | None,
    corpo: str,
    corpo_antigo: str,
) -> list[str]:
    """Avisa quem é afetado por uma gravação e devolve alertas para quem gravou."""
    antes = antigos or {}
    alertas: list[str] = []
    destino, motivo = DESTINATARIO.get(tipo, (None, ""))
    if destino:
        novo, velho = campos.get(destino), antes.get(destino)
        if novo and novo != velho:
            if not avisar(con, ator, novo, motivo, nota_id):
                nome = pessoas.nomes(con).get(novo, novo)
                alertas.append(
                    f"{nome} não tem acesso ao caso e não verá isto. "
                    "Inclua a pessoa como participante do caso."
                )
            if velho:
                saiu = "saiu_da_agenda" if tipo == "compromisso" else "passaram"
                avisar(con, ator, velho, saiu, nota_id)
        elif tipo == "compromisso" and antes and campos["quando"] != antes.get("quando"):
            avisar(con, ator, novo, "remarcado", nota_id)
    if tipo == "compromisso" and not antes and campos.get("caso"):
        x = con.execute(
            "SELECT json_extract(campos_json, '$.responsavel') AS quem FROM nota WHERE id = ?",
            (campos["caso"],),
        ).fetchone()
        if x and x["quem"] and x["quem"] != campos.get("dono"):  # R-410
            avisar(con, ator, x["quem"], "no_seu_caso", nota_id)
    # o padrão só pega se cada um souber e puder dizer o que não serve
    padrao = {c: campos.get(c) for c in ("pasta", "subpastas", "arquivo")}
    de_antes = {c: antes.get(c) for c in padrao}
    if (
        tipo == "organizacao"
        and campos.get("arquivo")
        and (padrao, corpo) != (de_antes, corpo_antigo)
    ):
        for p in pessoas.listar(con):
            if p["papel"] != "agente":
                avisar(con, ator, p["id"], "padrao", nota_id)
    if tipo == "orientacao" and campos != antes:
        _da_wiki(con, ator, nota_id, campos, antes)
    # tarefa que uma pessoa pediu a outra; a que nasceu de publicação se acompanha no painel
    acabou = tipo == "tarefa" and campos["situacao"] == "feito"
    if acabou and antes and antes["situacao"] != "feito" and not campos.get("origem"):
        dono = con.execute("SELECT dono_id FROM nota WHERE id = ?", (nota_id,)).fetchone()
        avisar(con, ator, dono["dono_id"], "feita", nota_id)
    mudou = tipo == "prazo" and antes and campos["data_fatal"] != antes["data_fatal"]
    passou = mudou and cuidados.venceu(antes, campos)  # tem aviso próprio, mais forte
    # escolher a data de um prazo proposto não é mudá-la
    if mudou and not passou and not antes.get("opcoes"):
        alertas += _data_fatal_mudou(con, ator, nota_id, campos, antes)
    if antes and tipo in ("tarefa", "prazo") and _acabou_agora(campos, antes):
        _liberar(con, ator, nota_id)
    if tipo in ("caso", "lead"):
        motivo = "participa" if tipo == "caso" else "acompanha"
        for p in set(campos.get("participantes", [])) - set(antes.get("participantes", [])):
            avisar(con, ator, p, motivo, nota_id)
    if "@" in corpo and corpo != corpo_antigo:
        agora_citados, ambiguas = mencoes(con, corpo)
        ja_citados, _ = mencoes(con, corpo_antigo)
        for pid, nome in agora_citados.items():
            if pid not in ja_citados and not avisar(con, ator, pid, "mencao", nota_id):
                alertas.append(f"{nome} foi citado, mas não pode ver esta nota e não foi avisado.")
        alertas += [f"Menção ambígua: {a}. Escreva o nome completo." for a in ambiguas]
    return alertas


def quem_controla(con: sqlite3.Connection, ator: Ator, prazo_id: str, todos: bool) -> set[str]:
    """Quem controla o caso; se foi quem mudou, ou não há, a controladoria, e sem ela os sócios.
    `todos`: a controladoria e os sócios juntos."""
    caso = con.execute(
        "SELECT json_extract(c.campos_json, '$.controlador') AS controlador FROM nota n "
        "JOIN nota c ON c.id = n.caso_id WHERE n.id = ?",
        (prazo_id,),
    ).fetchone()
    equipe = [p for p in pessoas.listar(con) if p["id"] != ator.pessoa_id]
    por_papel = [{p["id"] for p in equipe if p["papel"] == x} for x in ("controladoria", "socio")]
    if todos:
        por_papel = [por_papel[0] | por_papel[1]]
    dele = {caso["controlador"]} if caso and caso["controlador"] else set()
    return next((g for g in (dele - {ator.pessoa_id}, *por_papel) if g), set())


def mexeu_vencido(
    con: sqlite3.Connection,
    ator: Ator,
    prazo_id: str,
    campos: dict[str, Any],
    antes: dict[str, Any],
) -> list[str]:
    """Mudar é livre; depois de vencer, quem controla sabe na hora, com antes e depois (R-348)."""
    quem = quem_controla(con, ator, prazo_id, todos=True)
    avisados = [p for p in quem if avisar(con, ator, p, "mexeu_vencido", prazo_id)]
    data = campos["data_fatal"] != antes["data_fatal"]
    if data and campos["responsavel"] not in (ator.pessoa_id, *avisados):
        avisar(con, ator, campos["responsavel"], "data_mudou", prazo_id)
    nomes = pessoas.nomes(con)
    dito = f"Este prazo venceu em {_dia(antes['data_fatal'])}. A mudança ficou registrada"
    if avisados:
        dito += f", e avisei {' e '.join(sorted(nomes[p] for p in avisados))}"
    dito += "."
    if data and not campos.get("motivo_da_data"):
        dito += " Ficou sem motivo: pergunte por que mudou e guarde em `motivo_da_data`."
    return [dito]


def _data_fatal_mudou(
    con: sqlite3.Connection,
    ator: Ator,
    prazo_id: str,
    campos: dict[str, Any],
    antes: dict[str, Any],
) -> list[str]:
    """Mudar é livre, calado não: quem controla fica sabendo; sem ninguém, os sócios (R-308)."""
    quem = quem_controla(con, ator, prazo_id, todos=False)
    avisados = [p for p in quem if avisar(con, ator, p, "data_mudou", prazo_id)]
    if campos["responsavel"] not in (ator.pessoa_id, *avisados):
        avisar(con, ator, campos["responsavel"], "data_mudou", prazo_id)
    nomes = pessoas.nomes(con)
    dito = f"A data fatal mudou de {_dia(antes['data_fatal'])} para {_dia(campos['data_fatal'])}"
    if avisados:
        dito += f", e avisei {' e '.join(sorted(nomes[p] for p in avisados))}"
    falta = (
        ""
        if campos.get("motivo_da_data")
        else (" Pergunte por que mudou e guarde em `motivo_da_data`.")
    )
    return [f"{dito}.{falta}"]


def _dia(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}"


def _acabou_agora(campos: dict[str, Any], antes: dict[str, Any]) -> bool:
    fim = ("feito", "cumprido", "dispensado", "perdido")
    return campos["situacao"] in fim and antes["situacao"] not in fim


def _liberar(con: sqlite3.Connection, ator: Ator, nota_id: str) -> None:
    """Quem esperava por isto fica sabendo que a vez é sua (R-303)."""
    for x in con.execute(
        "SELECT id, json_extract(campos_json, '$.quem') AS quem FROM nota WHERE tipo = 'tarefa' "
        "AND arquivada = 0 AND json_extract(campos_json, '$.depois_de') = ? "
        "AND json_extract(campos_json, '$.situacao') != 'feito'",
        (nota_id,),
    ).fetchall():
        if x["quem"]:
            avisar(con, ator, x["quem"], "liberada", x["id"])


def visto(con: sqlite3.Connection, ator: Ator, nota_id: str) -> None:
    """Quem já resolveu o item não precisa mais ser avisado dele."""
    con.execute(
        "UPDATE aviso SET visto_em = ? WHERE pessoa_id = ? AND nota_id = ? AND visto_em IS NULL",
        (agora(), ator.pessoa_id, nota_id),
    )


def sem_efeito(con: sqlite3.Connection, pessoa_id: str, motivo: str, nota_id: str) -> None:
    """O assunto acabou antes de a pessoa ver: a novidade velha só confundiria."""
    con.execute(
        "UPDATE aviso SET visto_em = ? WHERE pessoa_id = ? AND motivo = ? AND nota_id = ? "
        "AND visto_em IS NULL",
        (agora(), pessoa_id, motivo, nota_id),
    )


def _passou_vencido(con: sqlite3.Connection, item: str) -> str:
    """Quem recebe um prazo vencido precisa saber que ele já venceu (R-348)."""
    x = con.execute("SELECT tipo, campos_json FROM nota WHERE id = ?", (item,)).fetchone()
    c = json.loads(x["campos_json"]) if x and x["tipo"] == "prazo" else None
    if not c or c["data_fatal"] >= hoje().isoformat() or c["situacao"] in cuidados.ENCERRADO:
        return ""
    return f"Atenção: este prazo venceu em {_dia(c['data_fatal'])} e segue aberto."


def _do_fluxo(con: sqlite3.Connection, ator: Ator, x: sqlite3.Row, campos: dict[str, Any]) -> str:
    """Qual fluxo abriu, e a partir do quê: sem isto, a tarefa parece ter vindo de um colega."""
    dito = f"{x['origem']}"
    de = campos.get("origem") or campos.get("publicacao")
    if not de or not enxerga(con, ator.pessoa_id, de):
        return dito
    n = con.execute(
        "SELECT n.titulo, p.nome FROM nota n LEFT JOIN pessoa p ON p.id = n.dono_id WHERE n.id = ?",
        (de,),
    ).fetchone()
    return f"{dito}, a partir de {n['titulo']}" + (f", de {n['nome']}" if n["nome"] else "")


def _andamentos(con: sqlite3.Connection, processo_id: str) -> str:
    """Os últimos, do mais novo: vieram de fora, e prazo não conta daqui (R-335)."""
    linhas = con.execute(
        "SELECT data, texto FROM andamento WHERE processo_id = ? ORDER BY data DESC, id DESC "
        "LIMIT 2",
        (processo_id,),
    )
    return " · ".join(f"{_dia(x['data'][:10])}: {_trecho(x['texto'], 110)}" for x in linhas)


def _trecho(texto: str, limite: int = 240) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "…"


def _ainda_e_meu(ator: Ator, x: sqlite3.Row) -> bool:
    """A frase "deixou com você" perde o sentido se o item já passou para outra pessoa."""
    if x["motivo"] == "conferir":
        return json.loads(x["campos_json"])["situacao"] == "recebido"
    campo, motivo = DESTINATARIO.get(x["tipo"], (None, ""))
    if x["motivo"] not in (motivo, "remarcado"):
        return True
    return json.loads(x["campos_json"]).get(campo) == ator.pessoa_id


def novos(con: sqlite3.Connection, ator: Ator, limite: int = 20) -> list[dict[str, Any]]:
    """Novidades ainda não vistas, só do que a pessoa ainda pode ver."""
    return ler(con, ator, "a.visto_em IS NULL", {}, "a.ordem DESC", limite)[0]


def ler(
    con: sqlite3.Connection,
    ator: Ator,
    onde: str,
    params: dict[str, Any],
    ordem: str,
    limite: int,
) -> tuple[list[dict[str, Any]], int | None]:
    """(avisos, até onde leu). O segundo só vem quando sobrou o que ler."""
    clausula, p = clausula_visivel(ator)
    tirada, _ = clausula_visivel(ator, tirada=True)  # o que saiu já não está à vista (R-385)
    linhas = con.execute(
        f"SELECT a.id, a.motivo, a.quando, a.por, a.via, a.agente, a.ordem, n.id AS nota, n.tipo, "
        f"n.titulo, n.campos_json, n.corpo_md, n.origem "
        f"FROM aviso a JOIN nota n ON n.id = a.nota_id "
        f"WHERE a.pessoa_id = :eu AND {onde} "
        f"AND CASE a.motivo WHEN 'saiu' THEN {tirada} ELSE {clausula} END "
        f"ORDER BY {ordem} LIMIT :limite",
        {**p, **params, "limite": limite + 1},
    ).fetchall()
    parou = linhas[limite - 1]["ordem"] if len(linhas) > limite else None
    quem = pessoas.nomes(con)
    itens = []
    for x in linhas[:limite]:
        if not _ainda_e_meu(ator, x):
            continue
        campos = json.loads(x["campos_json"])
        frase = FRASES[x["motivo"]].format(quem=quem.get(x["por"], "Alguém").split()[0])
        # citação e resposta só fazem sentido com o que foi dito
        trecho = x["corpo_md"] if x["motivo"] in COM_TRECHO else ""
        if x["motivo"] == "data_mudou":
            trecho = f"agora {_dia(campos['data_fatal'])}. {campos.get('motivo_da_data') or ''}"
        if x["motivo"] == "andamento":
            trecho = _andamentos(con, x["nota"])
        if x["motivo"] == "mexeu_vencido":
            trecho = cuidados.do_prazo(con, x["nota"])
        if x["motivo"] in DE_FLUXO and (x["origem"] or "").startswith("fluxo "):
            frase, trecho = DE_FLUXO[x["motivo"]], _do_fluxo(con, ator, x, campos)
        if x["motivo"] == "passagem":
            trecho = _passou_vencido(con, campos["item"])
        if x["motivo"] in ("dispensou", "reaberto"):
            trecho = campos.get("justificativa") or ""
        if x["motivo"] == "ciencia":
            trecho = campos.get("motivo") or ""
        if x["motivo"] == "devolvida":
            trecho = campos.get("motivo") or ""
        if x["motivo"] in COM_RESPOSTA:
            trecho = campos.get("resposta") or ""
        if x["motivo"] == "pedido_devolvido":
            trecho = campos.get("devolvido") or ""
        itens.append(
            {
                "aviso": x["id"],
                "ordem": x["ordem"],
                "id": x["nota"],
                "tipo": x["tipo"],
                "titulo": x["titulo"],
                "motivo": x["motivo"],
                "frase": frase,
                "quando": x["quando"],
                "quem": quem.get(x["por"], ""),
                "por_onde": por_onde(x["via"], x["agente"]) if x["via"] else "",
                "campos": campos,
                "trecho": _trecho(trecho, 600 if x["motivo"] == "mexeu_vencido" else 240),
                "link": campos.get("entrega") if x["motivo"] == "pedido_atendido" else None,
            }
        )
    return itens, parou
