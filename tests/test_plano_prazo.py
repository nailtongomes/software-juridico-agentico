from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_ias import ia
from test_mcp import servir
from test_trabalho import prazo_de

from prumo import assentos, plano_prazo, trabalho, views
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


def test_plano_simples_sem_ia(esc: Escritorio):
    _, p = prazo_de(esc)
    lista = [plano_prazo.Entrega(o_que="Ler"), plano_prazo.Entrega(o_que="Responder", depois_de=1)]
    r = plano_prazo.distribuir(esc.banco, esc.bruno, p["id"], lista)
    assert [x["antes_do_fatal"] for x in r["entregas"]] == [3, 2]
    assert all(x["executor"] == esc.bruno.pessoa_id for x in r["entregas"])
    assert not assentos.pegar(esc.banco, esc.bruno)["fila"][0]["ias"]
    lista[1].antes_do_fatal = 0
    ajustado = plano_prazo.distribuir(esc.banco, esc.bruno, p["id"], lista)
    assert "sem margem" in ajustado["para_revisar"][1]


def test_grupo_equilibra_e_respeita_escolha(esc: Escritorio):
    prazo, plano = preparar(esc)
    grupo = [esc.robo.nome, "Pesquisa"]
    for e in plano:
        e.quem = grupo
    r = plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano)
    assert [x["quem"] for x in r["entregas"]] == grupo
    plano[1].quem = esc.robo.nome
    with pytest.raises(Conflito):
        plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano, r["confirmar"])
    plano[0].quem = ["Bruno", esc.robo.nome]
    with pytest.raises(Invalido):
        plano_prazo.distribuir(esc.banco, esc.bruno, prazo, plano)


def test_planejar_pelo_celular(esc: Escritorio):
    _, p = prazo_de(esc)
    tela = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        assert "Organizar meu prazo" in api.get(tela).text
        url = f"{tela.removesuffix('/caixa')}/trabalho/{p['id']}/planejar"
        dados = {"etapas": ["Ler autos", "Minutar"]}
        previa = api.post(url, json=dados).json()
        assert previa.get("situacao") == "previa", previa
        dados["confirmar"] = previa["confirmar"]
        assert api.post(url, json={**dados, "etapas": ["Outro"]}).status_code == 409
        r = api.post(url, json=dados)
        assert r.status_code == 200, r.text
        assert len(r.json()["ids"]) == 2
        assert api.post(url, json=dados).status_code == 409
