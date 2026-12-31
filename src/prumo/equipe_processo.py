"""Administração do assunto pela ficha do processo (R-550)."""

import json

from pydantic import BaseModel, Field

from prumo import caderno, chaves, espera, ias, pessoas
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import hoje


class Mudanca(BaseModel):
    revisao: str
    versao: int
    participantes: list[str] = Field(max_length=100)
    sigiloso: bool
    tarefas: dict[str, str] = Field(default_factory=dict, max_length=100)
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
    con.execute("ROLLBACK TO previa_equipe")
    con.execute("RELEASE previa_equipe")
    sem_executor = []
    for t in con.execute(
        """SELECT id,titulo,json_extract(campos_json,'$.quem') AS quem
        FROM nota WHERE tipo='tarefa' AND caso_id=? AND arquivada=0
        AND json_extract(campos_json,'$.situacao')!='feito' ORDER BY id""",
        (caso["id"],),
    ):
        if (
            t["id"] not in m.tarefas
            and t["id"] in antes.get(t["quem"], ())
            and t["id"] not in depois[t["quem"]]
        ):
            sem_executor.append(t["titulo"])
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
        sem_executor,
        espera_ok,
        dia,
    )
    if not m.confirmar:
        return dict(
            confirmar=codigo,
            mudancas=mudancas,
            sem_executor=sem_executor,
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
    if not espera_ok and _leituras(con, equipe, dia) != depois:
        raise Conflito("O resultado mudou. Nenhuma alteração foi salva.")
    return {
        "mensagem": "Retirada de sigilo solicitada. O sigilo continua durante a espera."
        if espera_ok
        else "Equipe e sigilo atualizados."
    }
