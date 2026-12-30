"""Distribuição de um prazo em entregas, sem trocar o responsável (R-535)."""

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from prumo import caderno, chaves, db, ias, pessoas, trabalho
from prumo.acesso import Ator, clausula_visivel, confirmou, exigir_decisao
from prumo.erros import Conflito, Invalido, SemPermissao


class Entrega(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    quem: str = Field(min_length=1, max_length=120)
    o_que: str = Field(min_length=1, max_length=300)
    antes_do_fatal: int = Field(ge=0, le=30)
    depois_de: int | None = Field(
        default=None, ge=1, description="Número de uma etapa anterior, a partir de 1"
    )


def distribuir(
    banco: Path, ator: Ator, prazo: str, plano: list[Entrega], confirmar: str | None = None
) -> dict[str, Any]:
    exigir_decisao(ator)
    if ator.papel not in ("advogado", "socio", "controladoria"):
        raise SemPermissao("Só advogado, sócio ou controladoria distribui um prazo.")
    if not prazo or not 1 <= len(plano) <= 10:
        raise Invalido("Informe o id do prazo e de uma a dez entregas.")
    with db.transacao(banco) as con:
        nota, campos = trabalho.abrir_trabalho(con, ator, prazo)
        if nota["tipo"] != "prazo" or not nota["caso_id"]:
            raise Invalido("Escolha um prazo processual com caso.")
        trabalho.exigir_aberto(nota, campos)
        if ator.papel == "advogado" and campos.get("responsavel") != ator.pessoa_id:
            raise SemPermissao("Peça a distribuição ao responsável pelo prazo.")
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
        con.execute("SAVEPOINT plano")
        for i, e in enumerate(plano, 1):
            chave = pessoas.normalizar(e.o_que)
            if not chave or chave in usados:
                raise Conflito(
                    f"Entrega já prevista ou sem descrição distinta: {e.o_que}.",
                    "Confira a fila e envie somente as novas entregas.",
                )
            usados.add(chave)
            quem = pessoas.resolver(con, e.quem, ator.pessoa_id)
            dados = {
                "caso": nota["caso_id"],
                "origem": prazo,
                "quem": quem,
                "o_que": e.o_que,
                "antes_do_fatal": e.antes_do_fatal,
            }
            if e.depois_de:
                if e.depois_de >= i:
                    raise Invalido("A dependência deve indicar uma etapa anterior.")
                dados["depois_de"] = ids[e.depois_de - 1]
            nova = caderno.registrar_em(con, ator, "tarefa", dados, servico=False)
            ids.append(nova["id"])
            salvo = json.loads(caderno.nota_visivel(con, ator, nova["id"])["campos_json"])
            if e.depois_de and etapas[e.depois_de - 1]["ate"] > salvo["ate_quando"]:
                raise Invalido("A etapa anterior termina depois da entrega que depende dela.")
            ficha = ias.ficha(con, quem)
            etapas.append(
                {
                    **e.model_dump(),
                    "etapa": i,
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
        codigo = chaves.da_previa(
            "plano",
            chaves.do_banco(con),
            ator.pessoa_id,
            nota["versao"],
            [(n["id"], n["versao"]) for n in existentes],
            resumo,
        )
        if not confirmou(ator, confirmar or "", codigo):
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
