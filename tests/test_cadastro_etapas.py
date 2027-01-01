from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir

from prumo import caderno, db, pessoas
from prumo.config import Config
from prumo.main import criar_app
from prumo.relogio import hoje


@pytest.fixture
def api(esc):
    with TestClient(criar_app(Config(banco=esc.banco))) as c:
        yield c


def cabecalho(esc, chave="conjunto-1"):
    return {"Authorization": "Bearer " + esc.tokens["bruno"], "Idempotency-Key": chave}


def pedido(esc):
    _, _, proc = esc.caso_completo()
    dia = (hoje() + timedelta(days=5)).isoformat()
    return dict(
        tipo="prazo",
        descricao="Contestação",
        quem=esc.bruno.pessoa_id,
        data=dia,
        processo=proc["id"],
        etapas=[
            dict(
                descricao="Pesquisar",
                quem=esc.robo.pessoa_id,
                data=dia,
                revisor=esc.bruno.pessoa_id,
                duracao_min=45,
            ),
            dict(descricao="Revisar", quem=esc.bruno.pessoa_id, data=dia),
        ],
    )


async def test_mcp_e_reenvio_api(esc):
    dados = pedido(esc)
    tipo = dados.pop("tipo")
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            with pytest.raises(ToolError):
                await c.call_tool("registrar", dict(tipo=tipo, campos=dados))
            r = await c.call_tool(
                "registrar", dict(tipo=tipo, campos=dict(dados, tentativa="conjunto-1"))
            )
            ids = r.structured_content
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        resposta = api.post("/v1/prazos", headers=cabecalho(esc), json=dict(dados, tipo=tipo))
        assert resposta.status_code == 200, resposta.text
        assert resposta.json() == dict(id=ids["id"], etapas=ids["etapas"])
    assert len(set(ids["etapas"])) == 2
    for i, etapa in zip(ids["etapas"], dados["etapas"], strict=True):
        campos = caderno.ler(esc.banco, esc.bruno, i)["campos"]
        assert campos["origem"] == ids["id"]
        assert campos["quem"] == etapa["quem"]


def test_ultima_etapa_invalida(esc, api):
    dados = pedido(esc)

    def total():
        with db.leitura(esc.banco) as con:
            return tuple(
                con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("nota", "evento", "recibo_prazo")
            )

    antes = total()
    dados["etapas"][-1]["data"] = "2099-12-31"
    r = api.post("/v1/prazos", headers=cabecalho(esc), json=dados)
    assert r.status_code == 422, r.text
    assert antes == total()
    dados["etapas"][-1]["data"] = dados["data"]
    assert api.post("/v1/prazos", headers=cabecalho(esc), json=dados).status_code == 200


def test_corrida(esc, api):
    dados = pedido(esc)
    dados["tipo"] = "tarefa"

    def enviar(_):
        return api.post("/v1/prazos", json=dados, headers=cabecalho(esc))

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(enviar, range(2))
    assert a.status_code == b.status_code == 200, (a.text, b.text)
    assert a.json()["etapas"] == b.json()["etapas"]
    assert a.json()["id"] == b.json()["id"]
    dados["etapas"][0]["descricao"] = "Outra etapa"
    assert enviar(0).status_code == 409
    assert api.post("/v1/prazos", json=dados, headers=cabecalho(esc, "outra")).status_code == 409


def test_permissoes(esc, api):
    dados = pedido(esc)
    for token in [
        esc.tokens["robo"],
        pessoas.criar_token(esc.banco, esc.bruno.pessoa_id, "prepara"),
    ]:
        h = {**cabecalho(esc), "Authorization": "Bearer " + token}
        assert api.post("/v1/prazos", json=dados, headers=h).status_code == 403
    dados["quem"] = esc.robo.pessoa_id
    assert api.post("/v1/prazos", json=dados, headers=cabecalho(esc)).status_code == 422


def test_publicacao_so_triada_com_todas_as_etapas(esc, api):
    dados = pedido(esc)
    pub = caderno.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        dict(processo=dados["processo"], data=hoje().isoformat(), teor="Intime-se para contestar."),
    )
    dados["origem"] = pub["id"]

    def ler():
        return caderno.ler(esc.banco, esc.bruno, pub["id"])["campos"]

    antes = ler()
    dados["etapas"][-1]["revisor"] = esc.bruno.pessoa_id
    r = api.post("/v1/prazos", headers=cabecalho(esc), json=dados)
    assert r.status_code == 422, r.text
    assert ler() == antes
    dados["etapas"][-1].pop("revisor")
    r = api.post("/v1/prazos", headers=cabecalho(esc), json=dados)
    assert r.status_code == 200, r.text
    assert ler() != antes
    assert api.post("/v1/prazos", headers=cabecalho(esc), json=dados).json()["id"] == r.json()["id"]


def test_chave_e_limites(esc, api):
    dados = pedido(esc)
    h = cabecalho(esc)
    for chave in ("", "invalida com espaco", "x" * 129):
        assert api.post("/v1/prazos", headers=cabecalho(esc, chave), json=dados).status_code == 422
    for etapas in ([], dados["etapas"] * 6, [dict(dados["etapas"][0], extra=True)]):
        assert api.post("/v1/prazos", headers=h, json=dict(dados, etapas=etapas)).status_code == 422


def test_recibo_respeita_perda_de_acesso(esc, api):
    dados = pedido(esc)
    dados["etapas"] = dados["etapas"][1:]
    h = {**cabecalho(esc), "Authorization": "Bearer " + esc.tokens["carla"]}
    r = api.post("/v1/prazos", headers=h, json=dados)
    assert r.status_code == 200, r.text
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo=0 WHERE id=?", (esc.carla.pessoa_id,))
    assert api.post("/v1/prazos", headers=h, json=dados).status_code == 404


async def test_cadastro_parcial_entre_canais(esc):
    dados = dict(assunto="processo", descricao="Oficina, número começa por 0812")
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            r = await c.call_tool(
                "registrar", dict(tipo="cadastro", campos=dict(dados, tentativa="conjunto-1"))
            )
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        resposta = api.post(
            "/v1/prazos", headers=cabecalho(esc), json=dict(tipo="cadastro", **dados)
        )
    assert resposta.json() == dict(id=r.structured_content["id"], etapas=[])
    nota = caderno.ler(esc.banco, esc.bruno, resposta.json()["id"])
    assert nota["tipo"] == "tarefa" and dados["descricao"] in nota["titulo"]
    assert nota["campos"]["quem"] == esc.bruno.pessoa_id
    assert nota["campos"]["ate_quando"] == hoje().isoformat()


def test_cadastro_parcial_com_revisao(esc, api):
    dados = dict(
        tipo="cadastro", assunto="cliente", descricao="Identificar Oficina", quem=esc.robo.pessoa_id
    )

    def criar(**extra):
        return api.post("/v1/prazos", headers=cabecalho(esc), json=dados | extra)

    assert criar(descricao="  ").status_code == 422
    assert criar(numero="12").status_code == 422
    r = criar()
    assert r.status_code == 200, r.text
    tarefa = caderno.ler(esc.banco, esc.bruno, r.json()["id"])
    assert tarefa["campos"]["revisor_padrao"] == esc.bruno.pessoa_id
    assert caderno.ler(esc.banco, esc.robo, r.json()["id"])["tipo"] == "tarefa"
    assert criar(descricao="Outra empresa").status_code == 409
