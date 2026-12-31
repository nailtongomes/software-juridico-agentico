"""Mesma autorização para planejar na tela, na conversa e pela API."""

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_ias import ia
from test_mcp import servir
from test_plano_prazo import preparar
from test_trabalho import prazo_de

from prumo import caderno, central_prazos, pessoas, plano_prazo, views
from prumo.config import Config
from prumo.erros import Conflito, SemPermissao
from prumo.main import criar_app


def auth(token):
    return {"Authorization": "Bearer " + token}


async def test_outra_ia_tambem_no_grupo(esc):
    prazo, plano = preparar(esc)
    ia(esc, nome="Revisora", responsavel="Ana", faz="Revisar")
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as cliente:
            for quem in ("Revisora", ["Pesquisa", "Revisora"]):
                pedido = {"item": prazo, "plano": [{"o_que": "Ler", "quem": quem}]}
                with pytest.raises(ToolError, match="sob sua responsabilidade"):
                    await cliente.call_tool("passar", pedido)
    r = plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano)
    ia(esc, nome="Pesquisa", responsavel="Ana", faz="Pesquisar")
    with pytest.raises(SemPermissao):
        plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano, r["confirmar"])


def test_previa_web_e_api(esc):
    caso, p = prazo_de(esc)
    base = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"].removesuffix("/caixa")
    web = f"{base}/trabalho/{p['id']}/planejar"
    rota = f"/v1/prazos/{p['id']}/distribuir"
    etapa = {"quem": esc.bruno.pessoa_id, "o_que": "Pesquisar"}
    with TestClient(criar_app(Config(banco=esc.banco))) as api:

        def previa():
            return api.post(web, json={"etapas": ["Pesquisar"]}).json()["confirmar"]

        def confirmar(codigo, token):
            return api.post(rota, json={"plano": [etapa], "confirmar": codigo}, headers=auth(token))

        codigo = previa()
        for nivel in ("prepara", "leitura"):
            token = pessoas.criar_token(esc.banco, esc.bruno.pessoa_id, nivel)
            assert confirmar(codigo, token).status_code == 403
        assert confirmar(codigo, esc.tokens["ana"]).status_code == 409
        caderno.atualizar(
            esc.banco, esc.bruno, caso["id"], caso["versao"], {"participantes": ["Carla Dias"]}
        )
        assert confirmar(codigo, esc.tokens["bruno"]).status_code == 409
        assert confirmar(previa(), esc.tokens["bruno"]).status_code == 200


def test_fila_muda_com_o_assunto(esc):
    caso, _ = prazo_de(esc)
    ia(esc, nome="Pesquisa", responsavel="Bruno", faz="Pesquisar")
    t = caderno.registrar(
        esc.banco, esc.bruno, "tarefa", dict(caso=caso["id"], o_que="Pesquisar", quem=esc.robo.nome)
    )

    def passar(codigo=None):
        return central_prazos.passar_fila(esc.banco, esc.bruno, esc.robo.nome, "Pesquisa", codigo)

    codigo = passar()["confirmar"]
    caderno.atualizar(
        esc.banco, esc.bruno, caso["id"], caso["versao"], {"participantes": ["Carla Dias"]}
    )
    with pytest.raises(Conflito):
        passar(codigo)
    assert caderno.ler(esc.banco, esc.bruno, t["id"])["campos"]["quem"] == esc.robo.pessoa_id
    passar(passar()["confirmar"])


async def test_ia_nao_antecipa_etapa_por_id(esc):
    prazo, plano = preparar(esc)

    def distribuir(codigo=None):
        return plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano, codigo)

    _, item = distribuir(distribuir()["confirmar"])["ids"]
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["robo"]) as cliente:
            with pytest.raises(ToolError):
                await cliente.call_tool("pegar_trabalho", {"id": item})
            with pytest.raises(ToolError):
                await cliente.call_tool("entregar", {"id": item, "texto": "# Minuta"})
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        assert (
            api.post(f"/v1/trabalhos/{item}/assumir", headers=auth(esc.tokens["robo"])).status_code
            == 404
        )
    assert caderno.ler(esc.banco, esc.bruno, item)["campos"]["situacao"] == "a_fazer"


async def test_advogado_sem_responsabilidade_no_prazo_existente(esc):
    _, p = prazo_de(esc)
    base = views.gerar(esc.banco, esc.carla, "caixa")["caminho"].removesuffix("/caixa")
    etapa = dict(
        descricao="Pesquisar",
        quem=esc.carla.pessoa_id,
        data=caderno.ler(esc.banco, esc.bruno, p["id"])["campos"]["data_fatal"],
    )
    dados = dict(etapa, origem=p["id"], etapas=[dict(etapa, descricao="Ler")])
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        h = {**auth(esc.tokens["carla"]), "Idempotency-Key": "extra"}
        assert api.post(base + "/prazos", json=dict(dados, tipo="tarefa")).status_code == 403
        assert api.post("/v1/prazos", headers=h, json=dict(dados, tipo="tarefa")).status_code == 403
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["carla"]) as cliente:
            with pytest.raises(ToolError, match="responsável pelo prazo"):
                await cliente.call_tool(
                    "registrar", dict(tipo="tarefa", campos=dict(dados, tentativa="extra"))
                )
