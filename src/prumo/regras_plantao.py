"""Distribuição de futuros prazos pela triagem. Nunca muda a equipe do caso."""

import json
from pathlib import Path

from prumo import avisos, caderno, db, esteira, pessoas, plantao
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import agora, hoje


def _atual(con, alvo):
    r = con.execute(
        "SELECT versao, escolha FROM regra_plantao WHERE alvo=? ORDER BY versao DESC LIMIT 1",
        (alvo,),
    ).fetchone()
    return dict(r) if r else {"versao": 0, "escolha": ""}


def disponiveis(con, processo):
    fora = pessoas.nao_advogam(con)
    fora.update(
        r[0]
        for r in con.execute(
            """SELECT json_extract(campos_json,'$.pessoa') FROM nota
        WHERE tipo='ausencia' AND arquivada=0 AND ? BETWEEN json_extract(campos_json,'$.inicio')
        AND json_extract(campos_json,'$.fim')""",
            (str(hoje()),),
        )
    )
    return {
        p["id"]: p["nome"]
        for p in pessoas.listar(con)
        if p["papel"] in ("advogado", "socio")
        and p["id"] not in fora
        and avisos.enxerga(con, p["id"], processo)
    }


def _ultimo(con, ator, processo):
    visivel, params = clausula_visivel(ator)
    r = con.execute(
        f"""SELECT e.pessoa_id, n.id FROM nota n JOIN evento e ON n.id=e.nota_id
        WHERE n.tipo='prazo' AND e.acao='cumpriu' AND {visivel}
        AND json_extract(n.campos_json,'$.processo')=:proc
        AND json_extract(n.campos_json,'$.situacao')='cumprido'
        ORDER BY e.id DESC LIMIT 1""",
        {**params, "proc": processo},
    ).fetchone()
    return (r[0], r[1]) if r else (None, None)


def avaliar(con, ator, processo, cliente, teste=None):
    if not processo or not cliente:
        return {}
    alvos = {"processo": processo, "cliente": cliente}
    regras = {k: _atual(con, v) for k, v in alvos.items()}
    if teste:
        regras[teste[0]]["escolha"] = teste[1]
    designados = plantao.ativos(con)
    if (
        not designados
        and not teste
        and not any(r["escolha"] for r in regras.values())
        and ator.papel not in ("socio", "controladoria")
    ):
        return {}
    if not all(avisos.enxerga(con, ator.pessoa_id, v) for v in alvos.values()):
        return {}
    pode = ator.escopo == "total" and (
        ator.papel in ("socio", "controladoria") or ator.pessoa_id in designados
    )
    p, c = (regras[k]["escolha"] for k in alvos)
    if not (p or c or pode or teste or designados):
        return {}
    equipe = disponiveis(con, processo)
    r = {
        "versoes": {alvos[k]: v["versao"] for k, v in regras.items()},
        "quem": None,
        "motivo": "",
        "duvida": False,
    }
    if pode:
        r.update(
            equipe=equipe, regras=regras, cliente=caderno.nota_visivel(con, ator, cliente)["titulo"]
        )
    if not (p or c):
        if designados:
            r.update(
                duvida=True, motivo="Sem regra. Peça ao plantão que escolha quem assume este prazo."
            )
        return r
    if p and p != "historico" and c and p != c:
        return {
            **r,
            "duvida": True,
            "motivo": "Processo e cliente divergem. Escolha quem assume este prazo.",
        }
    if p == "historico" and not c:
        quem, r["anterior"] = _ultimo(con, ator, processo)
        fonte = "Último cumprimento"
    else:
        quem = p if p and p != "historico" else c
        fonte = "Regra do processo" if p == quem else "Regra do cliente"
    if quem not in equipe:
        return {
            **r,
            "duvida": True,
            "motivo": f"{fonte} sem advogado disponível. Escolha quem assume este prazo.",
        }
    return {**r, "quem": quem, "motivo": f"{fonte} → {equipe[quem]}"}


def mudar(
    banco: Path,
    ator: Ator,
    publicacao: str,
    alvo: str,
    versoes: dict[str, int],
    escolha: str,
    simular: bool,
):
    exigir_decisao(ator)
    with db.transacao(banco) as con:
        pub = caderno.nota_visivel(con, ator, publicacao)
        dados = json.loads(pub["campos_json"])
        if pub["tipo"] != "publicacao" or dados["destino"] != "nova" or not pub["caso_id"]:
            raise Conflito("Atualize a fila e escolha uma publicação vinculada.")
        proc = dados.get("processo")
        cli = json.loads(caderno.nota_visivel(con, ator, pub["caso_id"])["campos_json"])["cliente"]
        atual = avaliar(con, ator, proc, cli)
        if "regras" not in atual:
            raise SemPermissao("Só o plantão, a controladoria ou um sócio pode alterar regras.")
        if versoes != atual["versoes"]:
            raise Conflito("As regras mudaram. Atualize e confira.")
        if (
            escolha
            and escolha not in atual["equipe"]
            and not (alvo == "processo" and escolha == "historico")
        ):
            raise Invalido("Escolha um advogado disponível para o processo.")
        alvo_id = {"processo": proc, "cliente": cli}[alvo]
        if not simular:
            con.execute(
                "INSERT INTO regra_plantao VALUES (?,?,?,?,?)",
                (alvo_id, versoes[alvo_id] + 1, escolha, ator.pessoa_id, agora()),
            )
        resultado = avaliar(con, ator, proc, cli, (alvo, escolha))
        return {
            "simulacao": simular,
            "distribuicao": resultado,
            "mensagem": resultado["motivo"] or "Sem regra ativa. Confira o responsável do caso.",
        }


def aplicar(con, ator, c, caso, lida, cache=None):
    chave = (c.get("processo"), caso.get("cliente"))
    if cache is None:
        cache = {}
    if chave not in cache:
        cache[chave] = avaliar(con, ator, *chave)
    r = cache[chave]
    lida["distribuicao"] = r
    if r.get("quem"):
        lida["quem"] = r["quem"]
    elif r.get("duvida"):
        lida["quem"] = None
        if lida["monte"] == esteira.COM_VOCE:
            lida["monte"] = esteira.DUVIDA
            lida["porque"] = r["motivo"]


def registrar(con, ator, pub, prazo, r, quem):
    if r.get("motivo"):
        prova = {k: r.get(k) for k in ("versoes", "anterior", "quem", "motivo")}
        prova["responsavel"] = quem
        con.execute(
            "INSERT INTO decisao_plantao VALUES (?,?,?,?,?)",
            (prazo, pub, ator.pessoa_id, agora(), json.dumps(prova)),
        )
