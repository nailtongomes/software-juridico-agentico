"""Administração do assunto pela ficha do processo (R-550)."""

import json
from datetime import timedelta

from pydantic import BaseModel, Field

from prumo import caderno, chaves, conexao, contagem, espera, ias, pessoas, tempo, trabalho
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import hoje


class Mudanca(BaseModel):
    revisao: str
    versao: int
    participantes: list[str] = Field(max_length=100)
    sigiloso: bool
    tarefas: dict[str, str] = Field(default_factory=dict, max_length=100)
    redistribuir: dict[str, str] = Field(default_factory=dict)
    notas: dict[str, dict[str, str]] = Field(default_factory=dict)
    confirmar: str = ""


def opcoes(con, ator, processo):
    if ator.papel != "socio" or ator.escopo != "total":
        raise SemPermissao("Só um sócio pode administrar o assunto.")
    if processo["tipo"] != "processo" or not processo["caso_id"]:
        raise Invalido("Escolha um processo com assunto.")
    caso = caderno.nota_visivel(con, ator, processo["caso_id"])
    campos = json.loads(caso["campos_json"])
    atuais = campos.get("participantes") or []
    equipe = pessoas.listar(con)
    humanos = [
        dict(id=x["id"], nome=x["nome"], incluido=x["id"] in atuais)
        for x in equipe
        if x["papel"] not in ("agente", "socio") and x["id"] != campos.get("responsavel")
    ]
    agentes = [
        dict(id=x["id"], nome=x["nome"])
        for x in equipe
        if x["papel"] == "agente"
        and (ias.ficha(con, x["id"]) or {}).get("responsavel_id") == ator.pessoa_id
    ]
    minhas = {x["id"] for x in agentes}
    tarefas = []
    processos = []
    for n in con.execute(
        f"""SELECT n.id,n.titulo,n.tipo,n.versao,
         json_extract(n.campos_json,'$.quem') AS quem FROM nota n
         WHERE n.caso_id=? AND n.arquivada=0 AND (n.tipo='processo' OR ({ias.NA_FILA}))
         ORDER BY n.id""",
        (caso["id"],),
    ):
        if n["tipo"] == "processo":
            processos.append(n["titulo"])
        elif n["quem"] in minhas:
            tarefas.append(dict(n))
    return dict(
        revisao=chaves.da_previa("opcoes", caso["id"], processos, tarefas, humanos, agentes),
        versao=caso["versao"],
        titulo=caso["titulo"],
        humanos=humanos,
        agentes=agentes,
        tarefas=tarefas,
        processos=processos,
        sigiloso=bool(caso["sigiloso"]),
    )


def _leituras(con, equipe, dia):
    resultado = {}
    for p in equipe:
        regra, args = clausula_visivel(Ator(p["id"], p["nome"], p["papel"]), dia=dia)
        resultado[p["id"]] = {
            x[0] for x in con.execute(f"SELECT n.id FROM nota n WHERE {regra}", args)
        }
    return resultado


def _redistribuir(con, ator, caso, m, equipe, antes, depois, dono):
    """Propor somente destinos que já terão acesso pela nova composição."""
    nomes = {p["id"]: p["nome"] for p in equipe}
    itens = []
    ausencias = {}
    rascunhos = {
        n["item"]: (n["id"], n["versao"])
        for n in con.execute(
            """SELECT id,versao,json_extract(campos_json,'$.item') AS item FROM nota
           WHERE tipo='passagem' AND caso_id=? AND arquivada=0
           AND json_extract(campos_json,'$.situacao')='rascunho' ORDER BY id""",
            (caso,),
        )
    }
    for n in con.execute(
        """SELECT id,titulo,tipo,versao,campos_json,visibilidade FROM nota
        WHERE tipo IN ('prazo','tarefa') AND caso_id=? AND arquivada=0 ORDER BY id""",
        (caso,),
    ):
        i, tipo = n["id"], n["tipo"]
        dados = json.loads(n["campos_json"])
        chave = conexao.RESPONSAVEL[tipo]
        de = dados.get(chave)
        if (
            dados["situacao"] in trabalho.ENCERRADO[tipo]
            or i in m.tarefas
            or i not in antes.get(de, ())
            or i in depois[de]
        ):
            continue
        quando = contagem.data_de_trabalho(dados) if tipo == "prazo" else dados.get("ate_quando")
        itens.append(
            dict(
                id=i,
                versao=n["versao"],
                titulo=n["titulo"],
                judicial=tipo == "prazo",
                data=dados.get("data_fatal") or dados.get("ate_quando"),
                trabalhar=quando,
                estimativa=tempo.minutos(tipo, dados),
                de=nomes[de],
                executor=de,
                situacao=dados["situacao"],
                privado=n["visibilidade"] == "privado",
            )
        )
    ids_itens = {t["id"] for t in itens}
    if (set(m.redistribuir) | set(m.notas)) - ids_itens:
        raise Conflito("Os prazos mudaram. Refaça a prévia.")
    if not itens:
        return []
    cargas = {x["id"]: x for x in tempo.equipe(con, ator, redistribuindo=ids_itens)}
    dia = hoje()
    fim = (dia + timedelta(days=tempo.DIAS - 1)).isoformat()
    itens.sort(key=lambda t: (t["trabalhar"] or "9999", not t["judicial"], -t["estimativa"]))
    for t in itens:
        i = t["id"]
        urgente = bool(t["trabalhar"] and t["trabalhar"] <= dia.isoformat())
        semana = bool(t["trabalhar"] and t["trabalhar"] <= fim)
        destinos = []
        for p in equipe:
            k = p["id"]
            if (
                k not in cargas
                or i not in depois[k]
                or (t["judicial"] and p["papel"] not in conexao.RECEBEM_TRANSFERENCIA)
            ):
                continue
            x = cargas[k]
            destinos.append(
                dict(
                    id=k,
                    nome=p["nome"],
                    hoje=x["minutos_hoje"],
                    semana=x["minutos"],
                    fora=x["fora"],
                )
            )
        if not destinos or t["privado"]:
            raise Invalido("Confira o acesso do novo responsável antes de continuar.")
        destinos.sort(
            key=lambda x: (
                bool(x["fora"]),
                x["hoje"] if urgente else 0,
                x["semana"],
                x["id"] != dono,
                x["id"] != ator.pessoa_id,
                x["nome"],
            )
        )
        sugestao = destinos[0]["id"]
        para = m.redistribuir.get(i, sugestao)
        if para not in {x["id"] for x in destinos}:
            raise Invalido("Confira o acesso do novo responsável antes de continuar.")
        if semana:
            cargas[para]["minutos"] += t["estimativa"]
        if urgente:
            cargas[para]["minutos_hoje"] += t["estimativa"]
        data = t["data"]
        if para not in ausencias:
            ausencias[para] = conexao._alerta_ausente(con, ator, para, nomes)
        alertas = list(ausencias[para])
        if i in rascunhos:
            alertas.append("A confirmação substituirá o rascunho de passagem anterior.")
        if data and data < hoje().isoformat():
            alertas.append("O prazo está vencido e continua aberto.")
        nota = dict(
            quadro=f"{t['titulo']} · {t['situacao'].replace('_', ' ')}",
            pendencias="Conferir o andamento e as entregas já registradas.",
            riscos=f"Preservar o vencimento de {data}." if data else "Conferir a data de entrega.",
            proximos_passos="Revisar o histórico e assumir o acompanhamento.",
        )
        if i in m.notas:
            personalizada = {k: v.strip() for k, v in m.notas[i].items()}
            if personalizada.keys() != nota.keys() or not all(personalizada.values()):
                raise Invalido("Preencha as quatro partes da nota de passagem.")
            nota = personalizada
        t.update(
            para=para,
            sugestao=sugestao,
            destinos=destinos,
            nota=nota,
            alertas=alertas,
            rascunho=rascunhos.get(i),
            urgente=urgente,
            na_semana=semana,
        )
    for t in itens:
        for d in t["destinos"]:
            d["projecao"] = cargas[d["id"]]["minutos"]
    return itens


def administrar(con, ator, processo, m: Mudanca):
    op = opcoes(con, ator, processo)
    caso = caderno.nota_visivel(con, ator, processo["caso_id"])
    caderno.conferir_versao(caso, m.versao)
    if op["revisao"] != m.revisao:
        raise Conflito("A equipe ou a fila mudou. Reabra a ficha do processo.")
    campos = json.loads(caso["campos_json"])
    atuais = set(campos.get("participantes") or [])
    editaveis = {h["id"] for h in op["humanos"]}
    if not set(m.participantes) <= editaveis:
        raise Invalido("Confira as pessoas da equipe.")
    novos = (atuais - editaveis) | set(m.participantes)
    tarefas = {t["id"]: t for t in op["tarefas"]}
    agentes = {a["id"] for a in op["agentes"]}
    for i, para in m.tarefas.items():
        if i not in tarefas or para not in agentes or tarefas[i]["quem"] == para:
            raise Conflito("A fila mudou. Reabra o processo.")
    if m.tarefas and (m.sigiloso or op["sigiloso"]):
        raise Invalido("Só redistribua tarefas de IA em assunto sem sigilo.")
    alterar = {}
    if novos != atuais:
        alterar["participantes"] = sorted(novos)
    if m.sigiloso != op["sigiloso"]:
        alterar["sigiloso"] = m.sigiloso
    if not alterar and not m.tarefas:
        raise Invalido("Altere a equipe, o sigilo ou uma tarefa antes de revisar.")
    dono = campos.get("responsavel")
    espera_ok = bool(
        op["sigiloso"]
        and not m.sigiloso
        and dono not in (None, ator.pessoa_id)
        and espera.quem_segura(con, ator, dono)
    )
    if espera_ok and novos != atuais:
        raise Invalido("Peça a retirada do sigilo separadamente da mudança de equipe.")
    dia = hoje()
    equipe = pessoas.listar(con)
    antes = _leituras(con, equipe, dia)
    # Simular a visibilidade final sem disparar notificações nem iniciar a espera.
    con.execute("SAVEPOINT previa_equipe")
    con.execute("UPDATE politica_acesso SET sigiloso=? WHERE id=?", (m.sigiloso, caso["id"]))
    caderno._participantes(con, caso["id"], {"participantes": sorted(novos)})
    for i, para in m.tarefas.items():
        con.execute(
            "UPDATE nota SET campos_json=json_set(campos_json,'$.quem',?) WHERE id=?", (para, i)
        )
    depois = _leituras(con, equipe, dia)
    repasses = _redistribuir(con, ator, caso["id"], m, equipe, antes, depois, dono)
    if repasses and espera_ok:
        raise Invalido("Solicite a retirada do sigilo separadamente.")
    for t in repasses:
        campo = "$.responsavel" if t["judicial"] else "$.quem"
        con.execute(
            "UPDATE nota SET campos_json=json_set(campos_json,?,?) WHERE id=?",
            (campo, t["para"], t["id"]),
        )
    if repasses:
        depois = _leituras(con, equipe, dia)
    con.execute("ROLLBACK TO previa_equipe")
    con.execute("RELEASE previa_equipe")
    mudancas = []
    impacto = []
    for p in equipe:
        i = p["id"]
        ganha = sorted(depois[i] - antes[i])
        perde = sorted(antes[i] - depois[i])
        impacto.append((i, p["nome"], p["papel"], ganha, perde, processo["id"] in depois[i]))
        if ganha or perde:
            mudancas.append(
                dict(nome=p["nome"], ia=p["papel"] == "agente", ganha=len(ganha), perde=len(perde))
            )
    codigo = chaves.da_previa(
        "equipe",
        chaves.do_banco(con),
        ator.pessoa_id,
        processo["id"],
        caso["id"],
        op,
        alterar,
        sorted(m.tarefas.items()),
        impacto,
        repasses,
        espera_ok,
        dia,
    )
    if not m.confirmar:
        return dict(
            confirmar=codigo,
            mudancas=mudancas,
            repasses=repasses,
            espera=espera_ok,
            leitores=[p["nome"] for p in equipe if processo["id"] in depois[p["id"]]],
        )
    if codigo != m.confirmar:
        raise Conflito("A prévia mudou. Confira novamente antes de aplicar.")
    if alterar:
        caderno.atualizar_em(con, ator, caso["id"], m.versao, alterar)
    for i, para in m.tarefas.items():
        caderno.aplicar_mudanca(
            con,
            ator,
            caderno.nota_visivel(con, ator, i),
            {"quem": para},
            liberar=("quem",),
            acao="passou",
        )
    passagens = set()
    for t in repasses:
        r = conexao._rascunhar(con, ator, t["id"], t["para"], t["nota"])
        conexao._concluir_passagem(con, ator, r["id"], True)
        passagens.add(r["id"])
    if not espera_ok and any(
        visiveis - passagens != depois[i] for i, visiveis in _leituras(con, equipe, dia).items()
    ):
        raise Conflito("O resultado mudou. Nenhuma alteração foi salva.")
    return {
        "mensagem": "Retirada de sigilo solicitada. O sigilo continua durante a espera."
        if espera_ok
        else f"Equipe e sigilo atualizados. Prazos redistribuídos: {len(repasses)}."
    }
