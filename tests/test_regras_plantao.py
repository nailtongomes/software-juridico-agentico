"""Regras de distribuição são independentes das respostas pontuais."""

import pytest
from fastapi.testclient import TestClient
from test_esteira import publicar
from test_permissoes_canais import auth
from test_plantao import designar
from test_trabalho import campos, prazo_de

from prumo import caderno, chegou, db, markdown, trabalho
from prumo.config import Config
from prumo.main import criar_app
from prumo.relogio import hoje


@pytest.fixture
def api(esc):
    with TestClient(criar_app(Config(banco=esc.banco, _env_file=None))) as cliente:
        cliente.headers.update(auth(esc.tokens["dora"]))
        yield cliente


def item(api):
    return api.get("/v1/triagem").json()["itens"][0]


def mudar(api, alvo, escolha, **extra):
    x = item(api)
    pedido = {
        "alvo": alvo,
        "escolha": escolha,
        "versoes": x["distribuicao"]["versoes"],
        "simular": False,
        **extra,
    }
    return api.post("/v1/triagem/" + x["id"] + "/regra", json=pedido)


def test_conflito_pontual_revogar(esc, api):
    _, _, proc = esc.caso_completo()
    pub = publicar(esc, proc)
    bruno, carla = esc.bruno.pessoa_id, esc.carla.pessoa_id
    inicial = item(api)["distribuicao"]
    assert mudar(api, "cliente", carla, simular=True).json()["distribuicao"]["quem"] == carla
    assert item(api)["distribuicao"] == inicial
    assert mudar(api, "cliente", carla).is_success
    assert mudar(api, "processo", bruno, versoes=inicial["versoes"]).status_code == 409
    assert mudar(api, "processo", bruno).json()["distribuicao"]["duvida"]
    pedido = {
        "destino": "prazo",
        "versao": item(api)["versao"],
        "simular": False,
        "campos": {"dias": 10, "descricao": "Réplica"},
    }
    assert not api.post("/v1/triagem/" + pub, json=pedido).is_success
    pedido["campos"]["responsavel"] = bruno
    assert api.post("/v1/triagem/" + pub, json=pedido).is_success
    outra = publicar(esc, proc, "Intime-se para manifestação em 5 dias.")
    assert item(api)["distribuicao"]["duvida"]
    assert mudar(api, "processo", "").json()["distribuicao"]["quem"] == carla
    r = chegou.triar(esc.banco, esc.dora, outra, "prazo", {"descricao": "Manifestar", "dias": 5})
    assert campos(esc, r["id"])["responsavel"] == carla
    with db.leitura(esc.banco) as con:
        assert con.execute("SELECT count(*) FROM decisao_plantao").fetchone()[0] == 2


def test_historico_e_ausencia(esc, api):
    _, prazo = prazo_de(esc)
    proc = campos(esc, prazo["id"])["processo"]
    publicar(esc, {"id": proc})
    assert mudar(api, "processo", "historico").json()["distribuicao"]["duvida"]
    trabalho.entregar(
        esc.banco,
        esc.bruno,
        prazo["id"],
        comprovante=True,
        link="https://tribunal.example/recibo/1",
    )
    r = item(api)["distribuicao"]
    assert r["quem"] == esc.bruno.pessoa_id and r["anterior"] == prazo["id"]
    assert "Último cumprimento" in markdown.ver_esteira(chegou.ver_esteira(esc.banco, esc.dora))
    caderno.registrar(
        esc.banco,
        esc.ana,
        "ausencia",
        {"pessoa": esc.bruno.pessoa_id, "inicio": str(hoje()), "fim": str(hoje())},
    )
    assert item(api)["distribuicao"]["duvida"]


def test_so_plantao_com_acesso(esc, api):
    _, _, proc = esc.caso_completo()
    pub = publicar(esc, proc)
    rota = "/v1/triagem/" + pub + "/regra"
    dados = {
        "alvo": "cliente",
        "escolha": esc.bruno.pessoa_id,
        "versoes": item(api)["distribuicao"]["versoes"],
    }
    for quem in ("bruno", "robo"):
        assert api.post(rota, json=dados, headers=auth(esc.tokens[quem])).status_code == (
            403 if quem == "bruno" else 404
        )
    designar(esc, esc.bruno)
    assert api.post(rota, json=dados, headers=auth(esc.tokens["bruno"])).is_success
    _, _, privado = esc.caso_completo(quem=esc.ana, sigiloso=True)
    sigilo = chegou.registrar_publicacao(
        esc.banco,
        esc.ana,
        {"teor": "Vista restrita", "data": str(hoje()), "processo": privado["id"]},
    )["id"]
    assert (
        api.post(
            "/v1/triagem/" + sigilo + "/regra", json=dados, headers=auth(esc.tokens["bruno"])
        ).status_code
        == 404
    )


async def test_plantao_sem_regra_pergunta_e_mcp_explica(esc, api):
    from fastmcp import Client
    from test_mcp import servir, texto

    _, _, proc = esc.caso_completo()
    publicar(esc, proc)
    designar(esc, esc.bruno)
    assert item(api)["monte"] == "duvida"
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as mcp:
            assert "Sem regra" in texto(await mcp.call_tool("triar", {}))
            assert mudar(api, "processo", esc.carla.pessoa_id).is_success
            assert "Regra do processo → Carla" in texto(await mcp.call_tool("triar", {}))
