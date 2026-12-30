from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_ias import ia
from test_mcp import servir
from test_trabalho import prazo_de

from prumo import assentos, plano_prazo, trabalho
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app


def preparar(esc):
    _, p = prazo_de(esc)
    ia(esc, nome="Pesquisa", responsavel="Bruno", faz="Pesquisar")
    return p["id"], [
        plano_prazo.Entrega(quem="Pesquisa", o_que="Pesquisar", antes_do_fatal=4),
        plano_prazo.Entrega(quem=esc.robo.nome, o_que="Minutar", antes_do_fatal=2, depois_de=1),
    ]


def test_simultaneo(esc: Escritorio):
    prazo, plano = preparar(esc)

    def enviar(codigo):
        return plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano, codigo)

    previa = enviar(None)
    assert not assentos.pegar(esc.banco, esc.bruno)["fila"][0]["ias"]
    with ThreadPoolExecutor(2) as t:
        pedidos = [t.submit(enviar, previa["confirmar"]) for _ in range(2)]
    assert sum(isinstance(p.exception(), Conflito) for p in pedidos) == 1
    assert len(next(p.result() for p in pedidos if not p.exception())["ids"]) == 2
    assert len(assentos.pegar(esc.banco, esc.bruno)["fila"][0]["ias"]) == 2
    assert assentos.pegar(esc.banco, esc.robo)["total"] == 0


def test_plano_mudou(esc: Escritorio):
    prazo, plano = preparar(esc)

    def enviar(codigo=None):
        return plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano, codigo)

    codigo = enviar()["confirmar"]
    plano[1].o_que = "Redigir"
    with pytest.raises(Conflito):
        enviar(codigo)
    codigo = enviar()["confirmar"]
    trabalho.conferir(esc.banco, esc.bruno, prazo, True)
    with pytest.raises(Conflito):
        enviar(codigo)
    plano[1].depois_de = 2
    with pytest.raises(Invalido):
        enviar()
    with pytest.raises(SemPermissao):
        plano_prazo.distribuir(esc.banco, esc.robo, prazo, plano)
    assert not assentos.pegar(esc.banco, esc.bruno)["fila"][0]["ias"]


async def test_previa_mcp_confirma_http(esc: Escritorio):
    prazo, plano = preparar(esc)
    dados = [p.model_dump() for p in plano]
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            r = await c.call_tool("passar", {"item": prazo, "plano": dados})
            codigo = r.structured_content["confirmar"]
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        resposta = api.post(
            f"/v1/prazos/{prazo}/distribuir",
            json={"plano": dados, "confirmar": codigo},
            headers={"Authorization": "Bearer " + esc.tokens["bruno"]},
        )
        assert resposta.status_code == 200, resposta.text
        assert len(resposta.json()["ids"]) == 2


def test_segunda_ia_espera_aprovacao(esc: Escritorio):
    prazo, plano = preparar(esc)
    plano[0].quem, plano[1].quem = plano[1].quem, plano[0].quem
    previa = plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano)
    assert previa["entregas"][0]["responsavel_ia"] == esc.bruno.nome
    resultado = plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano, previa["confirmar"])
    primeira, segunda = resultado["ids"]
    outra = replace(esc.robo, pessoa_id=resultado["entregas"][1]["executor"], nome="Pesquisa")
    assert assentos.pegar(esc.banco, outra)["total"] == 0
    entrega = trabalho.entregar(esc.banco, esc.robo, primeira, texto="# Parecer\n\nResultado.")
    assert assentos.pegar(esc.banco, outra)["total"] == 0
    trabalho.conferir(esc.banco, esc.bruno, entrega["id"], True)
    assert assentos.pegar(esc.banco, outra)["fila"][0]["id"] == segunda
