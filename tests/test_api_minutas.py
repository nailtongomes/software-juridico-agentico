from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from test_trabalho import situacao, tarefa_de

from prumo import conexao, db, pessoas, trabalho
from prumo.config import Config
from prumo.main import criar_app


@pytest.fixture
def api(esc):
    with TestClient(criar_app(Config(banco=esc.banco))) as cliente:
        yield cliente


def headers(esc, quem="robo", chave="tentativa-1"):
    return {"Authorization": "Bearer " + esc.tokens[quem], "Idempotency-Key": chave}


def test_entrega_concorrente(esc, api):
    _, t = tarefa_de(esc, esc.robo.nome)
    item = t["id"]
    url = f"/v1/trabalhos/{item}"
    h = headers(esc)
    assert item in [x["id"] for x in api.get("/v1/fila", headers=h).json()["fila"]]
    inicio = api.post(url + "/assumir", headers=h)
    assert inicio.status_code == 200, inicio.text
    v = inicio.json()["versao"]
    assert api.post(url + "/assumir", headers=h).json()["versao"] == v
    dados = dict(versao=v, texto="# Minuta")

    def enviar(_):
        return api.post(url + "/minutas", headers=h, json=dados)

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(enviar, range(2))
    assert a.status_code == b.status_code == 200, (a.text, b.text)
    assert a.json() == b.json()
    assert situacao(esc, item) == "aguardando"
    assert (
        api.post(url + "/minutas", headers=h, json={**dados, "texto": "Outra"}).status_code == 409
    )
    assert (
        api.post(url + "/minutas", headers=headers(esc, chave="outra"), json=dados).status_code
        == 409
    )
    with db.leitura(esc.banco) as con:
        assert len(trabalho.entregas_de(con, esc.bruno, item, "entrega")) == 1
    doc = a.json()["id"]
    assert conexao.onde_estamos(esc.banco, esc.bruno)["para_conferir"][0]["id"] == doc
    trabalho.conferir(esc.banco, esc.bruno, doc, True)
    assert situacao(esc, item) == "feito"


def test_permissoes(esc, api):
    _, t = tarefa_de(esc, esc.robo.nome)
    url = "/v1/trabalhos/" + t["id"]
    h = headers(esc)
    assert api.post(url + "/assumir").status_code in (401, 403)
    assert api.post(url + "/assumir", headers=headers(esc, "ana")).status_code == 403
    leitura = pessoas.criar_token(esc.banco, esc.robo.pessoa_id, "leitura")
    assert (
        api.post(url + "/assumir", headers={"Authorization": "Bearer " + leitura}).status_code
        == 403
    )
    v = api.post(url + "/assumir", headers=h).json()["versao"]
    dados = dict(versao=v, texto="Minuta")
    assert (
        api.post(url + "/minutas", headers=h, json={**dados, "comprovante": True}).status_code
        == 422
    )
    assert api.post(url + "/minutas", headers=headers(esc, "ana"), json=dados).status_code == 403
    assert api.post(url + "/minutas", headers=h, json={**dados, "versao": v + 1}).status_code == 409
    assert situacao(esc, t["id"]) == "fazendo"


def test_prepara_e_correcao(esc, api):
    _, t = tarefa_de(esc, esc.robo.nome)
    url = "/v1/trabalhos/" + t["id"]
    token = pessoas.criar_token(esc.banco, esc.robo.pessoa_id, "prepara")
    h = {"Authorization": "Bearer " + token}
    v = api.post(url + "/assumir", headers=h).json()["versao"]
    dados = dict(versao=v, link="https://drive.google.com/file/d/minuta")
    assert api.post(url + "/minutas", headers=h, json=dados).status_code == 422
    h["Idempotency-Key"] = "primeira"
    r = api.post(url + "/minutas", headers=h, json=dados)
    assert r.status_code == 200, r.text
    trabalho.conferir(esc.banco, esc.bruno, r.json()["id"], False, "Rever valores")
    assert api.post(url + "/minutas", headers=h, json=dados).json() == r.json()
    dados["versao"] = api.post(url + "/assumir", headers=h).json()["versao"]
    h["Idempotency-Key"] = "corrigida"
    novo = api.post(url + "/minutas", headers=h, json=dados)
    assert novo.status_code == 200 and novo.json()["id"] != r.json()["id"]


def test_isolamento(esc, api, tmp_path):
    from test_trabalho import prazo_de

    _, p = prazo_de(esc, quem=esc.bruno, sigiloso=True)
    url = "/v1/trabalhos/" + p["id"]
    h = headers(esc)
    assert api.post(url + "/assumir", headers=h).status_code == 404
    assert (
        api.post(url + "/minutas", headers=h, json=dict(versao=1, texto="Minuta")).status_code
        == 404
    )
    with TestClient(criar_app(Config(banco=tmp_path / "outro.db"))) as outro:
        assert outro.post(url + "/assumir", headers=h).status_code == 401


def test_duas_ias(esc, api):
    from test_ias import ia

    ia(esc, nome="Pesquisa", responsavel="Bruno", faz="Pesquisar")
    with db.leitura(esc.banco) as con:
        outra = pessoas.resolver(con, "Pesquisa")
    esc.tokens["outra"] = pessoas.criar_token(esc.banco, outra)
    _, t = tarefa_de(esc, esc.robo.nome)
    url = "/v1/trabalhos/" + t["id"] + "/assumir"
    with ThreadPoolExecutor(2) as pool:
        respostas = list(
            pool.map(lambda nome: api.post(url, headers=headers(esc, nome)), ["robo", "outra"])
        )
    assert [r.status_code for r in respostas] == [200, 404]


def test_sem_recibo_nao_grava(esc, api):
    import sqlite3

    _, t = tarefa_de(esc, esc.robo.nome)
    url = "/v1/trabalhos/" + t["id"]
    h = headers(esc)
    v = api.post(url + "/assumir", headers=h).json()["versao"]
    with db.transacao(esc.banco) as con:
        con.execute(
            "CREATE TRIGGER falha BEFORE INSERT ON recibo_minuta "
            "BEGIN SELECT RAISE(ABORT,'falha'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        trabalho.entregar_minuta(esc.banco, esc.robo, t["id"], v, "teste", None, texto="# Minuta")
    with db.leitura(esc.banco) as con:
        assert not trabalho.entregas_de(con, esc.bruno, t["id"], "entrega")
    assert situacao(esc, t["id"]) == "fazendo"


def test_judicial_exige_data_conferida_e_revisor(esc, api):
    from test_trabalho import prazo_de

    _, p = prazo_de(esc)
    url = "/v1/trabalhos/" + p["id"]
    h = headers(esc, "bruno")

    def enviar():
        v = api.post(url + "/assumir", headers=h).json()["versao"]
        return api.post(
            url + "/minutas", headers=h, json=dict(versao=v, texto="# Contestação", revisor="Carla")
        )

    assert enviar().status_code == 409
    trabalho.conferir(esc.banco, esc.bruno, p["id"], True)
    entrega = enviar()
    assert entrega.status_code == 200, entrega.text
    assert situacao(esc, p["id"]) == "minuta_em_revisao"


def test_progresso_concorrente_e_sem_permissao(esc, api):
    _, t = tarefa_de(esc, esc.robo.nome)
    url = f"/v1/trabalhos/{t['id']}"
    dados = {"versao": 1, "feito": "Comparei as datas", "proximo": "Checar a fonte"}

    def salvar():
        return api.post(url + "/progresso", headers=headers(esc), json=dados).status_code

    assert salvar() == 409
    atual = api.post(url + "/assumir", headers=headers(esc)).json()
    dados["versao"] = atual["versao"]
    leitura = pessoas.criar_token(esc.banco, esc.robo.pessoa_id, "leitura")
    assert (
        api.post(
            url + "/progresso", headers={"Authorization": "Bearer " + leitura}, json=dados
        ).status_code
        == 403
    )
    assert (
        api.post(
            url + "/progresso", headers=headers(esc), json={**dados, "feito": "  "}
        ).status_code
        == 422
    )
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: salvar(), range(2))) == [200, 409]
    novo = api.post(url + "/assumir", headers=headers(esc)).json()
    assert novo["versao"] == atual["versao"] + 1
    assert novo["progresso"]["feito"] == dados["feito"]
