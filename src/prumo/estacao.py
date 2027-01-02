"""Índice da mesa. Cada ligação só aponta para outra nota visível."""

import json
from datetime import timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from prumo import (
    avisos,
    balanco,
    caderno,
    central_prazos,
    chegou,
    contagem,
    db,
    diario,
    equipe_processo,
    ias,
    origens_djen,
    pessoas,
    plantao,
    progresso,
    revisao,
    tempo,
    trabalho,
)
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import agora, hoje, local, minutos_decorridos

ETIQUETAS = "etiquetou"


class Passo(BaseModel, extra="forbid", str_strip_whitespace=True):
    nome: str = Field(min_length=1, max_length=300)
    quem: str = Field(min_length=1, max_length=100)
    revisor: str = Field("", max_length=100)
    min: int = Field(ge=5, le=1440)


class Modelo(Passo):
    etapas: list[Passo] = Field(default_factory=list, max_length=10)
    judicial: bool = False


def _colecao(con, ator):
    linha = con.execute(
        "SELECT versao, modelos FROM modelos_prazo WHERE pessoa_id=?", (ator.pessoa_id,)
    ).fetchone()
    if not linha:
        return {"versao": 0, "modelos": []}
    return {"versao": linha["versao"], "modelos": json.loads(linha["modelos"])}


def _alterar_modelos(con, ator, p):
    atual = _colecao(con, ator)
    if atual["versao"] != p.versao:
        raise Conflito(
            "Os modelos mudaram em outro aparelho. Atualize a mesa e confira antes de salvar."
        )
    nome = p.id.strip().casefold()
    lista = [m for m in atual["modelos"] if m["nome"].casefold() != nome]
    if p.acao == "salvar_modelo":
        m = p.modelo
        if not m or m.nome.casefold() != nome:
            raise Invalido("Confira o nome do modelo.")
        if len(lista) >= 50:
            raise Invalido("Você já tem 50 modelos. Exclua um antes de adicionar outro.")
        papeis = {x["id"]: x["papel"] for x in central_prazos._equipe(con, ator)}
        if m.judicial and papeis.get(m.quem) not in ("advogado", "socio"):
            raise Invalido("Escolha um advogado para o prazo judicial.")
        for etapa in [m, *m.etapas]:
            if etapa.quem not in papeis:
                raise Invalido("Confira os responsáveis do modelo.")
            if etapa.revisor and (
                etapa.revisor == etapa.quem or papeis.get(etapa.revisor) not in revisao.PAPEIS
            ):
                raise Invalido("Escolha outra pessoa para revisar.")
        lista.append(m.model_dump())
    elif len(lista) == len(atual["modelos"]):
        raise Invalido("Modelo não encontrado.")
    con.execute(
        """INSERT INTO modelos_prazo VALUES(?,?,?)
        ON CONFLICT(pessoa_id) DO UPDATE SET versao=excluded.versao, modelos=excluded.modelos""",
        (ator.pessoa_id, p.versao + 1, json.dumps(lista, ensure_ascii=False)),
    )
    return {"versao": p.versao + 1, "modelos": lista}


class Acao(BaseModel):
    equipe: equipe_processo.Mudanca | None = None
    modelo: Modelo | None = None
    id: str
    versao: int
    acao: Literal[
        "adiar",
        "equipe",
        "feito",
        "cumprir",
        "dispensar",
        "etiquetas",
        "triagem",
        "plantao",
        "ciencia",
        "salvar_modelo",
        "excluir_modelo",
    ]
    mensagem: str = Field("", max_length=2000)
    data: str = ""
    etiquetas: list[str] = Field(default_factory=list, max_length=12)
    ativa: bool = False


def ler(banco: Path, ator: Ator, tribunais: str = "") -> dict[str, Any]:
    central_prazos._autorizar(ator)
    with db.leitura(banco) as con:
        visivel, params = clausula_visivel(ator)
        equipe = central_prazos._equipe(con, ator)
        nomes = pessoas.nomes(con)
        agentes = {x["id"]: x for x in ias.em_servico(con)}
        cargas = {x["id"]: x for x in tempo.equipe(con, ator, redistribuindo=set())}
        escala = plantao.equipe(con)
        designado = ator.pessoa_id in escala and bool(escala[ator.pessoa_id]["triagem_humana"])
        for p in equipe:
            if ator.papel == "socio" and p["id"] in escala:
                ficha = escala[p["id"]]
                p.update(
                    plantao=bool(ficha["triagem_humana"]), versao_triagem=ficha["versao_triagem"]
                )
            if c := cargas.get(p["id"]):
                p["carga"] = dict(hoje=c["minutos_hoje"], semana=c["minutos"], fora=c["fora"])
            p["triagem"] = bool(agentes.get(p["id"], {}).get("triagem"))
        revisar = {
            x["trabalho"]: x["id"]
            for x in con.execute(
                f"""SELECT n.id, json_extract(n.campos_json, '$.trabalho') AS trabalho
                FROM nota n WHERE n.tipo='documento' AND {visivel}
                AND json_extract(n.campos_json, '$.revisor')=:eu
                AND json_extract(n.campos_json, '$.situacao')='recebido'""",
                params,
            )
        }
        instante = agora()
        notas = {}
        atencao = []
        sem_contato = set()
        dia = hoje().isoformat()
        for n in con.execute(
            f"""SELECT n.id,n.titulo,n.tipo,n.caso_id,n.versao,n.criada_em,n.sigiloso,
                n.atualizada_em,
                ({ias.NA_FILA}) AS na_fila,
                json_extract(caso.campos_json, '$.controlador') AS controlador,
                primeira.quando AS proposta, primeira.pessoa_id AS autor,
                json_remove(n.campos_json,'$.teor') AS dados,
                EXISTS(SELECT 1 FROM evento e WHERE e.nota_id=n.id
                       AND e.acao=:progresso) AS tem_progresso,
                substr(json_extract(n.campos_json,'$.teor'),1,220) AS trecho,
                (SELECT e.depois_json FROM evento e WHERE e.nota_id=n.id
                 AND e.acao=:marca ORDER BY e.rowid DESC LIMIT 1) AS marcas
                FROM nota n LEFT JOIN nota caso ON caso.id=n.caso_id
                LEFT JOIN evento primeira ON primeira.id=(
                    SELECT e.id FROM evento e JOIN pessoa a ON a.id=e.pessoa_id
                    WHERE n.tipo='publicacao' AND e.nota_id=n.id
                    AND e.acao='sugeriu' AND a.papel='agente' ORDER BY e.id LIMIT 1
                ) WHERE n.tipo IN ('publicacao','prazo','tarefa',
                    'cliente','processo','caso','compromisso')
                AND {visivel} ORDER BY n.rowid DESC""",
            {**params, "marca": ETIQUETAS, "progresso": progresso.ACAO},
        ):
            c = json.loads(n["dados"])
            tipo = n["tipo"]
            quem = c.get("quem") or c.get("responsavel") or c.get("dono")
            data = (
                c.get("data_fatal") or c.get("ate_quando") or c.get("quando") or c.get("data") or ""
            )
            estado = c.get("destino") or c.get("situacao", "")
            if n["na_fila"] and quem in agentes:
                agente = agentes[quem]
                if agente["responsavel_id"] == ator.pessoa_id and ias.sem_contato(agente):
                    sem_contato.add(agente["nome"])
                atraso = data and data[:10] < dia
                sem_mudanca = (
                    estado == "fazendo" and minutos_decorridos(n["atualizada_em"], instante) >= 1440
                )
                if atraso or sem_mudanca:
                    atencao.append(
                        {
                            "id": n["id"],
                            "ate": data[:10],
                            "motivo": "Em atraso" if atraso else "Sem atualização há 24 h",
                        }
                    )
            triadores = []
            if tipo == "publicacao" and estado == "nova":
                vistos = {s["por"] for s in c.get("sugestoes") or []}
                triadores = [
                    x["nome"] for x in agentes.values() if x["triagem"] and x["id"] not in vistos
                ]
            decisao = "Revisar entrega" if n["id"] in revisar else ""
            if (
                tipo == "prazo"
                and estado == "cadastrado"
                and trabalho.minha_data(con, ator, n["id"], c, n["controlador"])
            ):
                decisao = "Conferir data"
            notas[n["id"]] = dict(
                decisao=decisao,
                conferir=(n["id"] if decisao == "Conferir data" else revisar.get(n["id"])),
                id=n["id"],
                tipo=tipo,
                titulo=n["titulo"],
                versao=n["versao"],
                tem_progresso=bool(n["tem_progresso"]),
                caso=n["caso_id"],
                sigiloso=bool(n["sigiloso"]),
                cliente=c.get("cliente"),
                processo=c.get("processo"),
                origem=c.get("origem") or c.get("publicacao"),
                data=data[:10],
                trabalhar_em=contagem.data_de_trabalho(c)
                if tipo == "prazo" and c.get("data_fatal")
                else data[:10],
                hora=data[11:16],
                interna=c.get("data_interna"),
                estado=estado,
                executor=quem,
                quem=nomes.get(quem, ""),
                ia=quem in agentes,
                revisor=nomes.get(c.get("revisor_padrao"), ""),
                minutos=c.get("duracao_min"),
                trecho=n["trecho"],
                sugestao=c.get("sugestao"),
                triagem=triadores,
                entrada=local(n["criada_em"])[:10],
                etiquetas=json.loads(n["marcas"] or "[]"),
                aberto=estado not in trabalho.ENCERRADO.get(tipo, ()),
            )
            if tipo == "publicacao":
                proposta = n["proposta"]
                notas[n["id"]].update(
                    plantao=designado and not n["controlador"] and estado == "nova",
                    origens_djen=[],
                    ordem_entrada=len(notas),
                    entrada_utc=n["criada_em"],
                    chegada=local(n["criada_em"]),
                    primeira_ia=nomes.get(n["autor"], "") if proposta else "",
                    resposta_min=minutos_decorridos(n["criada_em"], proposta) if proposta else None,
                    espera_min=minutos_decorridos(n["criada_em"], instante)
                    if estado == "nova" and not proposta
                    else None,
                )
        origens_djen.preencher(con, notas)
        for n in notas.values():
            for k in ("caso", "origem", "processo", "cliente"):
                if n[k] not in notas:
                    n[k] = ""
        for n in notas.values():
            caso = notas.get(n["caso"], {})
            n["cliente"] = n["cliente"] or caso.get("cliente", "")
            n["sigiloso"] = n["sigiloso"] or caso.get("sigiloso", False)
        # Notas antigas podem ter só a origem. Nunca atravesse um elo invisível.
        for n in notas.values():
            if n["tipo"] != "tarefa":
                continue
            atual = n
            vistos = set()
            while atual["origem"] in notas and atual["origem"] not in vistos:
                vistos.add(atual["origem"])
                atual = notas[atual["origem"]]
                if atual["caso"] != n["caso"] or atual["tipo"] not in (
                    "prazo",
                    "tarefa",
                    "publicacao",
                ):
                    break
                n["processo"] = n["processo"] or atual["processo"]
                n["cliente"] = n["cliente"] or atual["cliente"]
                if n["processo"] and n["cliente"]:
                    break
        return dict(
            plantao=designado,
            supervisao={
                "balanco": balanco.resumir(con, ator),
                "cobertura": diario.consultar_cobertura(con, ator, tribunais)
                if ator.papel in diario.PAPEIS or designado
                else None,
                "diario": diario.alertas(con) if ator.papel in diario.PAPEIS else [],
                "sem_contato": sorted(sem_contato),
                "etapas": sorted(atencao, key=lambda x: x["ate"] or "9999"),
            },
            colecao=_colecao(con, ator),
            itens=list(notas.values()),
            equipe=equipe,
            fim_carga=(hoje() + timedelta(days=tempo.DIAS - 1)).isoformat(),
            hoje=hoje().isoformat(),
            eu=ator.pessoa_id,
            socio=ator.papel == "socio",
        )


def agir(banco: Path, ator: Ator, p: Acao) -> dict[str, Any]:
    central_prazos._autorizar(ator)
    if p.acao == "cumprir":
        return trabalho.entregar(
            banco, ator, p.id, comprovante=True, texto=p.mensagem, versao=p.versao
        )
    if p.acao == "dispensar":
        return trabalho.encerrar_prazo(banco, ator, p.id, "dispensado", "", versao=p.versao)
    with db.transacao(banco) as con:
        if p.acao == "equipe":
            if not p.equipe or ator.papel != "socio":
                raise SemPermissao("Só o sócio administra a equipe do assunto.")
            processo = caderno.nota_visivel(con, ator, p.id)
            caderno.conferir_versao(processo, p.versao)
            return equipe_processo.administrar(con, ator, processo, p.equipe)
        if p.acao in ("salvar_modelo", "excluir_modelo"):
            return _alterar_modelos(con, ator, p)
        if p.acao == "plantao":
            return plantao.configurar(con, ator, p.id, p.versao, p.ativa)
        if p.acao == "triagem":
            if (
                ator.papel != "socio"
                or p.id not in {x["id"] for x in ias.em_servico(con)}
                or (ias.ficha(con, p.id) or {}).get("responsavel_id") != ator.pessoa_id
            ):
                raise SemPermissao("Só o sócio que responde pela IA pode ajustar a triagem aqui.")
            ias.cadastrar(con, ator, {"id": p.id, "triagem": p.ativa}, True)
            return {"mensagem": "Triagem atualizada."}
        n = caderno.nota_visivel(con, ator, p.id)
        c = json.loads(n["campos_json"])
        caderno.conferir_versao(n, p.versao)
        if p.acao == "etiquetas":
            nomes = list(dict.fromkeys(t.strip().lower() for t in p.etiquetas if t.strip()))
            if any(len(t) > 40 for t in nomes) or n["tipo"] not in (
                "cliente",
                "processo",
                "publicacao",
                "prazo",
                "tarefa",
            ):
                raise Invalido("Use etiquetas de até 40 caracteres.")
            caderno.evento(con, ator, ETIQUETAS, p.id, depois=nomes)
            return {"mensagem": "Etiquetas salvas."}
        if p.acao == "ciencia" and n["tipo"] == "publicacao":
            return chegou.triar_em(con, ator, p.id, "ciencia", motivo="Ciência registrada na mesa.")
        if n["tipo"] not in ("prazo", "tarefa"):
            raise Invalido("Escolha um prazo.")
        trabalho.exigir_aberto(n, c)
        if ator.papel not in ("socio", "controladoria") and ator.pessoa_id not in (
            c.get("responsavel"),
            c.get("quem"),
            n["dono_id"],
        ):
            raise SemPermissao("Peça a quem responde pelo prazo.")
        if p.acao == "feito" and n["tipo"] == "tarefa":
            if c["situacao"] == "aguardando":
                raise Conflito("Confira a entrega antes de encerrar.")
            mudar = {"situacao": "feito"}
        elif p.acao == "adiar":
            campo = contagem.campo_de_trabalho(c) if n["tipo"] == "prazo" else "ate_quando"
            if campo == "data_fatal":
                campo = "data_interna"
            limite = c.get("data_fatal")
            if c.get("origem"):
                pai = caderno.nota_visivel(con, ator, c["origem"])
                dados = json.loads(pai["campos_json"])
                limite = dados.get("data_fatal") or dados.get("ate_quando") or limite
            if not p.data or (limite and p.data > limite):
                raise Invalido("Escolha uma data até o limite do prazo principal.")
            mudar = {campo: p.data}
        else:
            raise Invalido("Confira o tipo de prazo.")
        caderno.aplicar_mudanca(con, ator, n, mudar)
        return {"mensagem": "Prazo atualizado."}


def leitores(banco: Path, ator: Ator, nota: str) -> dict[str, Any]:
    """Perfis ativos que podem consultar esta nota agora, sem alterar o acesso."""
    central_prazos._autorizar(ator)
    if ator.papel != "socio":
        raise SemPermissao("Só um sócio pode consultar os acessos da equipe.")
    with db.leitura(banco) as con:
        n = caderno.nota_visivel(con, ator, nota)
        if n["tipo"] not in ("cliente", "processo", "publicacao", "prazo", "tarefa"):
            raise Invalido("Escolha um cliente, processo, publicação ou prazo.")
        grupos = {"pessoas": [], "ias": []}
        dia = hoje()
        for p in pessoas.listar(con):
            if avisos.enxerga(con, p["id"], nota, dia):
                grupos["ias" if p["papel"] == "agente" else "pessoas"].append(p["nome"])
        politica = con.execute(
            "SELECT * FROM politica_acesso WHERE id=?", (n["caso_id"],)
        ).fetchone()
        if not politica:
            return grupos
        nomes = pessoas.nomes(con)
        return dict(
            **grupos,
            gestao=equipe_processo.opcoes(con, ator, n) if n["tipo"] == "processo" else None,
            assunto={
                "sigiloso": bool(politica["sigiloso"]),
                "responsavel": nomes.get(politica["responsavel"]),
                "controlador": nomes.get(politica["controlador"]),
            },
        )
