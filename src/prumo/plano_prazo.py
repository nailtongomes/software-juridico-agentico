"""Distribuição de um prazo em entregas, sem trocar o responsável (R-535)."""

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from prumo import caderno, central_prazos, chaves, db, ias, pessoas, revisao, trabalho
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import Conflito, Invalido, SemPermissao

Nome = Annotated[str, Field(min_length=1, max_length=120)]


class Entrega(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    quem: Nome | Annotated[list[Nome], Field(min_length=2, max_length=10)] | None = None
    o_que: str = Field(min_length=1, max_length=300)
    antes_do_fatal: int | None = Field(default=None, ge=0, le=30)
    depois_de: int | None = Field(
        default=None, ge=1, description="Número de uma etapa anterior, a partir de 1"
    )


def _antecedencias(plano: list[Entrega], margem: int) -> list[int]:
    """Reserva a margem pessoal para revisão e um dia entre etapas dependentes."""
    dias = [margem if e.antes_do_fatal is None else e.antes_do_fatal for e in plano]
    for i in reversed(range(len(plano))):
        anterior = plano[i].depois_de
        if anterior is None:
            continue
        if anterior > i:
            raise Invalido("A dependência deve indicar uma etapa anterior.")
        if plano[anterior - 1].antes_do_fatal is None:
            dias[anterior - 1] = max(dias[anterior - 1], min(30, dias[i] + 1))
    return dias


def _escolher(
    con: sqlite3.Connection,
    ator: Ator,
    e: Entrega,
    responsavel: str | None,
    equipe: dict[str, dict[str, Any]],
) -> tuple[str, str]:
    if isinstance(e.quem, str):
        return pessoas.resolver(con, e.quem, ator.pessoa_id), "Escolha indicada no pedido."
    if e.quem is None:
        if not responsavel or ias.ficha(con, responsavel):
            raise Invalido("Indique quem fará a entrega ou defina o advogado responsável.")
        return pessoas.resolver(con, responsavel), "Mantive o responsável pelo prazo."
    grupo = list(dict.fromkeys(pessoas.resolver(con, nome) for nome in e.quem))
    if len(grupo) < 2 or any(not ias.ficha(con, i) for i in grupo):
        raise Invalido("Escolha pelo menos duas IAs distintas com responsável ativo.")
    if any(i not in equipe for i in grupo):
        raise SemPermissao("Escolha apenas IAs sob sua responsabilidade.")
    visivel, params = clausula_visivel(ator)
    # As etapas já ensaiadas também contam para equilibrar o próprio lote.
    carga = {i: 0 for i in grupo}
    for linha in con.execute(
        f"""SELECT json_extract(n.campos_json, '$.quem') AS executor, count(*) AS total
        FROM nota n WHERE n.tipo = 'tarefa' AND {visivel}
        AND json_extract(n.campos_json, '$.situacao') != 'feito'
        AND json_extract(n.campos_json, '$.quem') IN (SELECT value FROM json_each(:grupo))
        GROUP BY executor""",
        {**params, "grupo": json.dumps(grupo)},
    ):
        carga[linha["executor"]] = linha["total"]
    return min(grupo, key=carga.__getitem__), (
        "Menor número de trabalhos abertos visíveis entre as IAs indicadas. "
        "Em empate, vale a ordem do pedido."
    )


def pessoal(
    banco: Path, ator: Ator, prazo: str, etapas: list[str], confirmar: str | None
) -> dict[str, Any]:
    if any(not x.strip() or len(x) > 300 for x in etapas):
        raise Invalido("Descreva cada etapa em até 300 caracteres.")
    plano = [
        Entrega(o_que=x, quem=ator.pessoa_id, depois_de=i or None) for i, x in enumerate(etapas)
    ]
    return distribuir(banco, ator, prazo, plano, confirmar)


def distribuir(
    banco: Path, ator: Ator, prazo: str, plano: list[Entrega], confirmar: str | None = None
) -> dict[str, Any]:
    central_prazos._autorizar(ator)
    if not prazo or not 1 <= len(plano) <= 10:
        raise Invalido("Informe o id do prazo e de uma a dez entregas.")
    with db.transacao(banco) as con:
        nota, campos = trabalho.abrir_trabalho(con, ator, prazo)
        if nota["tipo"] != "prazo" or not nota["caso_id"]:
            raise Invalido("Escolha um prazo processual com caso.")
        trabalho.exigir_aberto(nota, campos)
        central_prazos.exigir_responsavel(ator, campos.get("responsavel"))
        assuntos = central_prazos.versoes_assuntos(con, ator, {nota["caso_id"]})
        equipe = {p["id"]: p for p in central_prazos._equipe(con, ator)}
        visivel, params = clausula_visivel(ator)
        existentes = con.execute(
            f"""SELECT n.id, n.versao, n.campos_json FROM nota n
            WHERE n.tipo = 'tarefa' AND json_extract(n.campos_json, '$.origem') = :prazo
            AND {visivel} ORDER BY n.id""",
            {**params, "prazo": prazo},
        ).fetchall()
        usados = {pessoas.normalizar(json.loads(n["campos_json"])["o_que"]) for n in existentes}
        nomes = pessoas.nomes(con)
        ids: list[str] = []
        etapas: list[dict[str, Any]] = []
        dias = _antecedencias(plano, revisao.dias(con, ator))
        con.execute("SAVEPOINT plano")
        for i, e in enumerate(plano, 1):
            chave = pessoas.normalizar(e.o_que)
            if not chave or chave in usados:
                raise Conflito(
                    f"Entrega já prevista ou sem descrição distinta: {e.o_que}.",
                    "Confira a fila e envie somente as novas entregas.",
                )
            usados.add(chave)
            quem, motivo = _escolher(con, ator, e, campos.get("responsavel"), equipe)
            if quem not in equipe:
                raise SemPermissao("Escolha alguém da equipe ou uma IA sob sua responsabilidade.")
            dados = {
                "caso": nota["caso_id"],
                "origem": prazo,
                "quem": quem,
                "o_que": e.o_que,
                "antes_do_fatal": dias[i - 1],
            }
            if e.depois_de:
                dados["depois_de"] = ids[e.depois_de - 1]
            nova = caderno.registrar_em(con, ator, "tarefa", dados, servico=False)
            ids.append(nova["id"])
            salvo = json.loads(caderno.nota_visivel(con, ator, nova["id"])["campos_json"])
            if e.depois_de and etapas[e.depois_de - 1]["ate"] > salvo["ate_quando"]:
                raise Invalido("A etapa anterior termina depois da entrega que depende dela.")
            ficha = ias.ficha(con, quem)
            if e.antes_do_fatal is None:
                motivo += f" Antecedência sugerida de {revisao.descricao(dias[i - 1])}."
            alerta = ""
            if salvo["ate_quando"] >= campos["data_fatal"]:
                alerta = " Atenção, a entrega ficou sem margem antes da data fatal."
            elif e.depois_de and etapas[e.depois_de - 1]["ate"] == salvo["ate_quando"]:
                alerta = " Atenção, duas etapas dependentes ficaram no mesmo dia."
            etapas.append(
                {
                    **e.model_dump(),
                    "etapa": i,
                    "antes_do_fatal": dias[i - 1],
                    "motivo": motivo,
                    "alerta": alerta.strip(),
                    "opcoes": e.quem if isinstance(e.quem, list) else [],
                    "quem": nomes[quem],
                    "executor": quem,
                    "responsavel_ia": ficha["responsavel"] if ficha else None,
                    "ate": salvo["ate_quando"],
                }
            )
        resumo = {
            "prazo": prazo,
            "titulo": nota["titulo"],
            "fatal": campos["data_fatal"],
            "situacao_prazo": campos["situacao"],
            "responsavel": nomes.get(campos.get("responsavel")),
            "interna": campos.get("data_interna"),
            "entregas": etapas,
        }
        resumo["para_revisar"] = [
            f"{x['etapa']}. {x['quem']} — {x['o_que']} até {date.fromisoformat(x['ate']):%d/%m/%Y}"
            + (f" (após a etapa {x['depois_de']})" if x["depois_de"] else "")
            + (f". {x['alerta']}" if x["alerta"] else "")
            for x in etapas
        ]
        codigo = chaves.da_previa(
            "plano",
            chaves.do_banco(con),
            ator.pessoa_id,
            ator.papel,
            assuntos,
            [equipe[e["executor"]] for e in etapas],
            nota["versao"],
            [(n["id"], n["versao"]) for n in existentes],
            resumo,
        )
        if (confirmar or "").strip().upper() != codigo:
            con.execute("ROLLBACK TO plano")
            if confirmar:
                raise Conflito("Confirmação inválida ou plano alterado.", "Peça outra prévia.")
            return {
                **resumo,
                "situacao": "previa",
                "confirmar": codigo,
                "mensagem": "Nada gravado. Mostre o plano. Só confirme com o ok da pessoa.",
            }
        return {**resumo, "situacao": "distribuido", "ids": ids}
