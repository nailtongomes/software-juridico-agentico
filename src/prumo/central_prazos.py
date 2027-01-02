"""Prazos do painel, API e MCP e troca de executor entre IAs da mesma pessoa."""

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from prumo import caderno, chaves, chegou, db, ias, pessoas, revisao, trabalho
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import hoje


class Etapa(BaseModel):
    descricao: str = Field(min_length=1, max_length=300)
    quem: str
    data: str
    revisor: str = ""
    duracao_min: int = Field(default=30, ge=5, le=1440)


class Pedido(BaseModel):
    etapas: list[Etapa] = Field(default_factory=list, max_length=10)
    tipo: Literal["prazo", "tarefa", "trocar"]
    descricao: str = Field("", max_length=300)
    data: str = Field("", max_length=10)
    quem: str
    processo: str = ""
    cliente: str = ""
    caso: str = ""
    origem: str = ""
    versao_origem: int | None = None
    confirmar: str = ""
    duracao_min: int | None = Field(None, ge=5, le=1440)
    revisor: str = ""


def _autorizar(ator: Ator) -> None:
    exigir_decisao(ator)
    if ator.papel not in revisao.PAPEIS:
        raise SemPermissao("Peça a um advogado ou à controladoria para organizar os prazos.")


def _equipe(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    return [
        dict(id=p["id"], nome=p["nome"], papel=p["papel"])
        for p in pessoas.listar(con)
        if p["papel"] in (*revisao.PAPEIS, "estagiario", "secretaria")
        or (
            p["papel"] == "agente"
            and (ias.ficha(con, p["id"]) or {}).get("responsavel_id") == ator.pessoa_id
        )
    ]


def exigir_responsavel(ator: Ator, responsavel: str | None) -> None:
    if ator.papel == "advogado" and responsavel != ator.pessoa_id:
        raise SemPermissao("Peça a distribuição ao responsável pelo prazo.")


def versoes_assuntos(con: sqlite3.Connection, ator: Ator, casos: set[str]) -> list[tuple[str, int]]:
    """A autoria de uma nota pode sobreviver à perda de acesso ao assunto."""
    return [(i, caderno.nota_visivel(con, ator, i)["versao"]) for i in sorted(casos)]


def opcoes(
    banco: Path, ator: Ator, origem: str = "", caso: str = "", processo: str = "", cliente: str = ""
) -> dict[str, Any]:
    _autorizar(ator)
    with db.leitura(banco) as con:
        visivel, params = clausula_visivel(ator)
        titulo = tipo = limite = ""
        if origem:
            pai = caderno.nota_visivel(con, ator, origem)
            titulo, tipo = pai["titulo"], pai["tipo"]
            if tipo not in ("publicacao", "prazo", "tarefa"):
                raise Invalido("Escolha uma publicação ou um prazo.")
            caso = pai["caso_id"] or ""
            campos = json.loads(pai["campos_json"])
            processo = campos.get("processo") or ""
            limite = campos.get("data_fatal") or campos.get("ate_quando") or ""
            if processo and not caso:
                caso = caderno.nota_visivel(con, ator, processo)["caso_id"] or ""
        casos = {
            n["id"]: n["titulo"]
            for n in con.execute(
                f"""SELECT n.id,n.titulo FROM nota n WHERE n.tipo='caso' AND {visivel}
            AND (:cliente='' OR json_extract(n.campos_json,'$.cliente')=:cliente)
            AND (:caso='' OR n.id=:caso) ORDER BY n.titulo""",
                {**params, "cliente": cliente, "caso": caso},
            )
        }
        processos = [
            dict(n)
            for n in con.execute(
                f"""SELECT n.id,n.titulo,n.caso_id FROM nota n WHERE n.tipo='processo' AND {visivel}
            AND (:processo='' OR n.id=:processo) ORDER BY n.titulo""",
                {**params, "processo": processo},
            )
            if n["caso_id"] in casos
        ]
        filhos = []
        if tipo in ("prazo", "tarefa"):
            nomes = pessoas.nomes(con)
            for n in con.execute(
                f"""SELECT n.id,n.titulo,n.campos_json FROM nota n
                WHERE n.tipo='tarefa' AND {visivel} AND json_extract(n.campos_json,'$.origem')=:pai
                ORDER BY json_extract(n.campos_json,'$.ate_quando')""",
                {**params, "pai": origem},
            ):
                c = json.loads(n["campos_json"])
                filhos.append(
                    dict(
                        id=n["id"],
                        nome=n["titulo"],
                        quem=nomes.get(c.get("quem"), ""),
                        data=c.get("ate_quando", ""),
                        estado=c["situacao"],
                    )
                )
        return dict(
            equipe=_equipe(con, ator),
            eu=ator.pessoa_id,
            casos=casos,
            processos=processos,
            origem=origem,
            versao_origem=pai["versao"] if tipo == "publicacao" else None,
            tipo=tipo,
            titulo=titulo,
            filhos=filhos,
            limite=limite,
        )


class EtapaNova(Etapa, extra="forbid"):
    data: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class Cadastro(EtapaNova):
    tipo: Literal["prazo", "tarefa"]
    processo: str = ""
    cliente: str = ""
    caso: str = ""
    origem: str = ""
    duracao_min: int | None = Field(None, ge=5, le=1440)
    etapas: list[EtapaNova] = Field(min_length=1, max_length=10)


Chave = Annotated[str, Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")]


class Rascunho(BaseModel, extra="forbid"):
    """Dados parciais para conferência. Não cria uma identidade nem um prazo judicial."""

    tipo: Literal["cadastro"]
    assunto: Literal["cliente", "processo"]
    descricao: str = Field(min_length=1, max_length=240, pattern=r"\S")
    quem: str = ""
    data: str = Field("", pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    caso: str = ""


class RascunhoMCP(Rascunho):
    tentativa: Chave


class CadastroMCP(Cadastro):
    tentativa: Chave


def criar(banco: Path, ator: Ator, cadastro: Cadastro | Rascunho, tentativa: str) -> dict[str, Any]:
    """Compartilha recibos entre API e MCP. Revalidar acesso antes de devolver os ids."""
    _autorizar(ator)
    if cadastro.tipo == "prazo" and (cadastro.cliente or cadastro.caso):
        raise Invalido("Para prazo judicial, vincule apenas o processo.")
    if isinstance(cadastro, Rascunho):
        pedido = Pedido(
            tipo="tarefa",
            descricao=f"Completar cadastro de {cadastro.assunto} — {cadastro.descricao.strip()}",
            quem=cadastro.quem or ator.pessoa_id,
            data=cadastro.data or hoje().isoformat(),
            caso=cadastro.caso,
        )
        # O dia sugerido pode mudar entre a gravação e o reenvio.
        original = cadastro.model_dump_json(exclude={"tentativa"})
    else:
        pedido = Pedido.model_validate(cadastro.model_dump(exclude={"tentativa"}))
        original = pedido.model_dump_json()
    chave = hashlib.sha256(tentativa.encode()).hexdigest()
    conteudo = hashlib.sha256(original.encode()).hexdigest()
    with db.transacao(banco) as con:
        ja = con.execute(
            "SELECT * FROM recibo_prazo WHERE pessoa_id=? AND tentativa=?", (ator.pessoa_id, chave)
        ).fetchone()
        if ja:
            if ja["conteudo"] != conteudo:
                raise Conflito("Esta chave já foi usada para outro cadastro.")
            ids = json.loads(ja["etapas"])
            # O autor ainda pode ver as notas que criou após sair do assunto.
            for item in (
                pedido.processo,
                pedido.caso,
                pedido.cliente,
                pedido.origem,
                ja["principal"],
                *ids,
            ):
                if item:
                    caderno.nota_visivel(con, ator, item)
            return {"id": ja["principal"], "etapas": ids}
        if isinstance(cadastro, Rascunho):
            if not cadastro.quem and not cadastro.caso:
                destino = ias.especialista_cadastro(con, ator, cadastro.assunto)
                if destino:
                    pedido.quem = destino
            if ias.ficha(con, pedido.quem):
                pedido.revisor = ator.pessoa_id
        r, ids = _conjunto(con, ator, pedido, novo=True)
        con.execute(
            "INSERT INTO recibo_prazo (pessoa_id,tentativa,conteudo,principal,etapas) "
            "VALUES (?,?,?,?,?)",
            (ator.pessoa_id, chave, conteudo, r["id"], json.dumps(ids)),
        )
        return {
            "id": r["id"],
            "etapas": ids,
            **({"alertas": r["alertas"]} if r.get("alertas") else {}),
        }


def executar(banco: Path, ator: Ator, p: Pedido) -> dict[str, Any]:
    _autorizar(ator)
    with db.transacao(banco) as con:
        r, _ = _conjunto(con, ator, p)
        return r


def _conjunto(
    con: sqlite3.Connection, ator: Ator, p: Pedido, *, novo: bool = False
) -> tuple[dict[str, Any], list[str]]:
    if p.tipo == "trocar" and p.etapas:
        raise Invalido("Transfira a fila separadamente.")
    r = _gravar(con, ator, p)
    if novo and r.get("repetida"):
        raise Conflito("Prazo já cadastrado. Confira o histórico ou repita a chave original.")
    ids = [e["id"] for e in r.get("etapas_fluxo", [])]
    for etapa in p.etapas:
        filha = _gravar(
            con,
            ator,
            Pedido(tipo="tarefa", origem=r["id"], **etapa.model_dump()),
            pai_novo=not r.get("repetida"),
        )
        if novo and filha.get("repetida"):
            raise Invalido("Diferencie as etapas repetidas.")
        ids.append(filha["id"])
        if filha.get("alertas"):
            r.setdefault("alertas", []).extend(filha["alertas"])
    return r, ids


def _gravar(
    con: sqlite3.Connection, ator: Ator, p: Pedido, *, pai_novo: bool = False
) -> dict[str, Any]:
    equipe = {x["id"]: x for x in _equipe(con, ator)}
    if p.quem not in equipe:
        raise Invalido("Escolha alguém da equipe ou uma IA sob sua responsabilidade.")
    if p.tipo == "trocar":
        return _trocar(con, ator, p, equipe)
    extras: dict[str, Any] = {}
    if p.duracao_min:
        extras["duracao_min"] = p.duracao_min
    if p.revisor:
        if p.revisor == p.quem or equipe.get(p.revisor, {}).get("papel") not in revisao.PAPEIS:
            raise Invalido("Escolha outra pessoa para revisar.")
        extras["revisor_padrao"] = p.revisor
    if not p.descricao.strip() or not p.data:
        raise Invalido("Informe o que fazer e até quando.")
    pai = caderno.nota_visivel(con, ator, p.origem) if p.origem else None
    campos = json.loads(pai["campos_json"]) if pai else {}
    if p.tipo == "prazo":
        if not p.processo or caderno.nota_visivel(con, ator, p.processo)["tipo"] != "processo":
            raise Invalido("Escolha o processo.")
        if equipe[p.quem]["papel"] not in ("socio", "advogado"):
            raise Invalido("Escolha o advogado responsável.")
        dados = dict(
            descricao=p.descricao.strip(),
            responsavel=p.quem,
            data_fatal=p.data,
            processo=p.processo,
            **extras,
        )
        if pai:
            if pai["tipo"] != "publicacao" or (
                campos.get("processo") and campos["processo"] != p.processo
            ):
                raise Invalido("Confira o processo da publicação.")
            return chegou.triar_em(
                con,
                ator,
                p.origem,
                "prazo",
                dados,
                versao=p.versao_origem,
                fila="publicacoes" if p.versao_origem is None else None,
            )
        return caderno.registrar_em(con, ator, "prazo", dados, servico=False, passado=False)
    dados = dict(o_que=p.descricao.strip(), quem=p.quem, ate_quando=p.data, **extras)
    if pai:
        if pai["tipo"] not in ("prazo", "tarefa"):
            raise Invalido("Escolha o prazo principal.")
        trabalho.exigir_aberto(pai, campos)
        if pai["tipo"] == "prazo" and not pai_novo:
            exigir_responsavel(ator, campos.get("responsavel"))
        limite = campos.get("data_fatal") or campos.get("ate_quando")
        if limite and p.data > limite:
            raise Invalido("A etapa precisa terminar até a data do prazo principal.")
        dados["origem"] = p.origem
    if pai and any(
        (
            p.caso and p.caso != pai["caso_id"],
            p.cliente and p.cliente != campos.get("cliente"),
            p.processo and p.processo != campos.get("processo"),
        )
    ):
        raise Invalido("As etapas seguem o vínculo do prazo principal.")
    if not pai and sum(bool(x) for x in (p.caso, p.cliente, p.processo)) > 1:
        raise Invalido("Escolha só um vínculo. As etapas seguem o prazo principal.")
    caso = pai["caso_id"] if pai else p.caso
    processo = campos.get("processo") if pai else p.processo
    cliente = campos.get("cliente") if pai else p.cliente
    if processo:
        alvo = caderno.nota_visivel(con, ator, processo)
        if alvo["tipo"] != "processo" or not alvo["caso_id"]:
            raise Invalido("Confira o processo.")
        if pai and caso != alvo["caso_id"]:
            raise Invalido("O processo diverge do prazo principal.")
        caso = alvo["caso_id"]
        dados["processo"] = processo
    elif cliente and not caso:
        if caderno.nota_visivel(con, ator, cliente)["tipo"] != "cliente":
            raise Invalido("Confira o cliente.")
        if (
            not pai
            and con.execute(
                """SELECT 1 FROM vinculo v JOIN nota c ON c.id=v.origem_id
               WHERE v.destino_id=? AND v.rotulo='cliente' AND c.tipo='caso' LIMIT 1""",
                (cliente,),
            ).fetchone()
        ):
            raise Invalido("Selecione o assunto ou processo do cliente para preservar o acesso.")
        dados["cliente"] = cliente
    if caso:
        if caderno.nota_visivel(con, ator, caso)["tipo"] != "caso":
            raise Invalido("Confira o caso.")
        dados["caso"] = caso
    return caderno.registrar_em(con, ator, "tarefa", dados, servico=False, passado=False)


def _trocar(con: sqlite3.Connection, ator: Ator, p: Pedido, equipe: dict) -> dict[str, Any]:
    retomar = p.quem == ator.pessoa_id
    if (
        p.origem == p.quem
        or equipe.get(p.origem, {}).get("papel") != "agente"
        or (not retomar and equipe.get(p.quem, {}).get("papel") != "agente")
    ):
        raise Invalido("Escolha uma IA sua e transfira para você ou outra IA sua.")
    visivel, params = clausula_visivel(ator)
    fila = con.execute(
        f"""SELECT n.* FROM nota n WHERE {visivel} AND {ias.NA_FILA}
        AND json_extract(n.campos_json,'$.quem')=:ia ORDER BY n.id""",
        {**params, "ia": p.origem},
    ).fetchall()
    if not fila:
        raise Invalido("Essa IA não tem entregas disponíveis para transferir.")
    assuntos = versoes_assuntos(con, ator, {n["caso_id"] for n in fila if n["caso_id"]})
    codigo = chaves.da_previa(
        "trocar",
        chaves.do_banco(con),
        ator.pessoa_id,
        ator.papel,
        equipe[p.origem],
        equipe[p.quem],
        assuntos,
        [(n["id"], n["versao"]) for n in fila],
    )
    if not p.confirmar:
        return {
            "confirmar": codigo,
            "itens": [n["titulo"] for n in fila],
            "de": equipe[p.origem]["nome"],
            "para": equipe[p.quem]["nome"],
            "mensagem": (
                "Mostre os trabalhos e peça autorização para devolver a fila ao responsável."
                if retomar
                else "Mostre os trabalhos e peça autorização. A nova IA terá acesso aos casos."
            ),
        }
    if p.confirmar.strip().upper() != codigo:
        raise Conflito("A fila mudou. Confira novamente.")
    for n in fila:
        caderno.aplicar_mudanca(con, ator, n, {"quem": p.quem}, liberar=("quem",), acao="passou")
    return {"mensagem": f"{len(fila)} entrega(s) na fila de {equipe[p.quem]['nome']}."}


def passar_fila(
    banco: Path, ator: Ator, de: str, para: str, confirmar: str | None = None
) -> dict[str, Any]:
    _autorizar(ator)
    with db.transacao(banco) as con:
        p = Pedido(
            tipo="trocar",
            origem=pessoas.resolver(con, de),
            quem=pessoas.resolver(con, para, ator.pessoa_id),
            confirmar=confirmar or "",
        )
        return _trocar(con, ator, p, {x["id"]: x for x in _equipe(con, ator)})
