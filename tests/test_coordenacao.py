from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from test_plano_prazo import preparar
from test_trabalho import tarefa_de

from prumo import caderno, config, db, estacao, main, pessoas, plano_prazo

ROTA = "/v1/fila/coordenacao"


@pytest.fixture
def api(esc):
    with TestClient(
        main.criar_app(config.Config(banco=esc.banco)),
        headers={"Authorization": "Bearer " + esc.tokens["robo"]},
    ) as c:
        yield c


def escolhas(api):
    return [dict(id=x["id"], versao=x["versao"]) for x in api.get(ROTA).json()["itens"]]


def test_lote(esc, api):
    caso, t = tarefa_de(esc, esc.robo.nome)
    segundo = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {"quem": esc.robo.nome, "o_que": "Conferir fonte", "caso": caso["id"]},
    )
    caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"quem": "Bruno", "o_que": "Outro", "caso": caso["id"]}
    )
    lote = escolhas(api)
    assert {x["id"] for x in lote} == {t["id"], segundo["id"]}
    assert api.post(ROTA, json={"itens": [*lote, lote[0]]}).status_code == 422
    assert api.post(ROTA, json={"itens": [lote[0], dict(lote[1], versao=999)]}).status_code == 409
    assert escolhas(api) == lote
    with ThreadPoolExecutor(2) as pool:
        respostas = list(pool.map(lambda _: api.post(ROTA, json={"itens": lote}), range(2)))
    assert sorted(r.status_code for r in respostas) == [200, 409]
    assert not escolhas(api)
    itens = api.get(ROTA + "?em_andamento=true").json()["itens"]
    assert len(itens) == 2 and all("contexto" not in x and "pasta" not in x for x in itens)
    url = "/v1/trabalhos/" + itens[0]["id"]
    r = api.post(
        url + "/progresso",
        json={"versao": itens[0]["versao"], "feito": "Comparei os dados", "proximo": "Redigir"},
    )
    assert r.status_code == 200
    assert (
        api.get(ROTA + "?em_andamento=true").json()["itens"][0]["progresso"]["proximo"] == "Redigir"
    )
    h = {"Idempotency-Key": "coordenador-1"}
    minuta = {"versao": r.json()["versao"], "texto": "# Análise conjunta"}
    a = api.post(url + "/minutas", json=minuta, headers=h)
    assert a.status_code < 300, a.text
    assert api.post(url + "/minutas", json=minuta, headers=h).json()["id"] == a.json()["id"]
    assert len(api.get(ROTA + "?em_andamento=true").json()["itens"]) == 1


def test_permissoes(esc, api):
    prazo, plano = preparar(esc)

    def distribuir(codigo=None):
        return plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano, codigo)

    _, bloqueado = distribuir(distribuir()["confirmar"])["ids"]
    assert bloqueado not in str(escolhas(api))
    dados = {"itens": [{"id": bloqueado, "versao": 1}]}
    assert api.post(ROTA, json=dados).status_code == 404
    leitura = pessoas.criar_token(esc.banco, esc.robo.pessoa_id, "leitura")
    for token in [leitura, esc.tokens["bruno"]]:
        assert (
            api.post(ROTA, headers={"Authorization": "Bearer " + token}, json=dados).status_code
            == 403
        )
    assert api.post(ROTA, json={"itens": dados["itens"] * 6}).status_code == 422


def test_supervisao_separa_cobertura_e_execucao(esc, api):
    _, t = tarefa_de(esc, esc.robo.nome)
    assert api.post(ROTA, json={"itens": escolhas(api)}).status_code == 200
    with db.transacao(esc.banco) as con:
        con.execute("INSERT INTO diario_fonte(chave,erro) VALUES ('OAB RN 5678','falha simulada')")
        con.execute(
            "UPDATE nota SET criada_em=?, atualizada_em=? WHERE id=?",
            ("2020-01-01T00:00:00+00:00",) * 2 + (t["id"],),
        )

    def ver(quem):
        return estacao.ler(esc.banco, quem)["supervisao"]

    assert "5678" in str(ver(esc.ana)["diario"])
    assert ver(esc.bruno)["diario"] == []
    assert ver(esc.ana)["etapas"][0]["id"] == t["id"]
    assert not ver(esc.ana)["sem_contato"]
    with db.transacao(esc.banco) as con:
        con.execute(
            "UPDATE token SET ultimo_uso='2020-01-02T00:00:00+00:00' WHERE pessoa_id=?",
            (esc.robo.pessoa_id,),
        )
        dono = con.execute(
            "SELECT responsavel_id FROM ia WHERE pessoa_id=?", (esc.robo.pessoa_id,)
        ).fetchone()[0]
    responsavel = next(x for x in [esc.ana, esc.bruno, esc.dora] if x.pessoa_id == dono)
    assert esc.robo.nome in ver(responsavel)["sem_contato"]
    versao = api.get(ROTA + "?em_andamento=true").json()["itens"][0]["versao"]
    assert (
        api.post(
            f"/v1/trabalhos/{t['id']}/progresso",
            json={"versao": versao, "feito": "Li", "proximo": "Revisar"},
        ).status_code
        == 200
    )
    assert not ver(esc.ana)["etapas"]


def test_paginas_e_guia(esc, api):
    caso, t = tarefa_de(esc, esc.robo.nome)
    for i in range(10):
        caderno.registrar(
            esc.banco,
            esc.bruno,
            "tarefa",
            {"quem": esc.robo.nome, "o_que": f"Etapa {i}", "caso": caso["id"]},
        )
    a = api.get(ROTA).json()
    b = api.get(ROTA, params={"inicio": a["proximo"]}).json()
    assert a["proximo"] == 10 and b["proximo"] is None
    assert len({x["id"] for x in a["itens"] + b["itens"]}) == 11
    assert ROTA in api.get("/llms.txt").text
    assert ROTA in api.get("/v1/tipos", params={"tipo": "subagentes"}).text
