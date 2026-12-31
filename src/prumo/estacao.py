"""Índice da mesa. Cada ligação só aponta para outra nota visível."""

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from prumo import caderno, central_prazos, chegou, contagem, db, ias, pessoas, trabalho
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import hoje, local

ETIQUETAS = "etiquetou"


class Acao(BaseModel):
    id: str
    versao: int
    acao: Literal["adiar", "feito", "dispensar", "etiquetas", "triagem", "ciencia"]
    data: str = ""
    etiquetas: list[str] = Field(default_factory=list, max_length=12)
    ativa: bool = False


def ler(banco: Path, ator: Ator) -> dict[str, Any]:
    central_prazos._autorizar(ator)
    with db.leitura(banco) as con:
        visivel, params = clausula_visivel(ator)
        equipe = central_prazos._equipe(con, ator)
        nomes = pessoas.nomes(con)
        agentes = {x["id"]: x for x in ias.em_servico(con)}
        for p in equipe:
            p["triagem"] = bool(agentes.get(p["id"], {}).get("triagem"))
        notas = {}
        for n in con.execute(
            f"""SELECT n.id,n.titulo,n.tipo,n.caso_id,n.versao,n.criada_em,
                json_remove(n.campos_json,'$.teor') AS dados,
                substr(json_extract(n.campos_json,'$.teor'),1,220) AS trecho,
                (SELECT e.depois_json FROM evento e WHERE e.nota_id=n.id
                 AND e.acao=:marca ORDER BY e.rowid DESC LIMIT 1) AS marcas
                FROM nota n WHERE n.tipo IN ('publicacao','prazo','tarefa',
                    'cliente','processo','caso','compromisso')
                AND {visivel} ORDER BY n.rowid DESC""",
            {**params, "marca": ETIQUETAS},
        ):
            c = json.loads(n["dados"])
            tipo = n["tipo"]
            quem = c.get("quem") or c.get("responsavel") or c.get("dono")
            data = (
                c.get("data_fatal") or c.get("ate_quando") or c.get("quando") or c.get("data") or ""
            )
            estado = c.get("destino") or c.get("situacao", "")
            triadores = []
            if tipo == "publicacao" and estado == "nova":
                vistos = {s["por"] for s in c.get("sugestoes") or []}
                triadores = [
                    x["nome"] for x in agentes.values() if x["triagem"] and x["id"] not in vistos
                ]
            notas[n["id"]] = dict(
                id=n["id"],
                tipo=tipo,
                titulo=n["titulo"],
                versao=n["versao"],
                caso=n["caso_id"],
                cliente=c.get("cliente"),
                processo=c.get("processo"),
                origem=c.get("origem") or c.get("publicacao"),
                data=data[:10],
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
        for n in notas.values():
            for k in ("caso", "origem", "processo", "cliente"):
                if n[k] not in notas:
                    n[k] = ""
        for n in notas.values():
            caso = notas.get(n["caso"], {})
            n["cliente"] = n["cliente"] or caso.get("cliente", "")
            n["processo"] = n["processo"] or notas.get(n["origem"], {}).get("processo", "")
        return dict(
            itens=list(notas.values()),
            equipe=equipe,
            hoje=hoje().isoformat(),
            eu=ator.pessoa_id,
            socio=ator.papel == "socio",
        )


def agir(banco: Path, ator: Ator, p: Acao) -> dict[str, Any]:
    central_prazos._autorizar(ator)
    if p.acao == "dispensar":
        return trabalho.encerrar_prazo(banco, ator, p.id, "dispensado", "", versao=p.versao)
    with db.transacao(banco) as con:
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
