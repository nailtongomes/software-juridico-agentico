from datetime import date, timedelta

from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_dia import tela
from test_ias import ia
from test_mcp import servir, texto
from test_trabalho import prazo_de, situacao

from prumo import assentos, caderno, conexao, markdown, trabalho
from prumo.config import Config
from prumo.main import criar_app


def test_fila_sem_iniciar(esc: Escritorio):
    caso, p = prazo_de(esc)
    c = caderno.ler(esc.banco, esc.bruno, p["id"])["campos"]
    dia = (date.fromisoformat(c["data_interna"]) + timedelta(days=1)).isoformat()
    t = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {"caso": caso["id"], "o_que": "Ler", "quem": "Bruno", "ate_quando": dia},
    )
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        assert api.get("/v1/fila").status_code == 401
        resposta = api.get("/v1/fila", headers={"Authorization": "Bearer " + esc.tokens["bruno"]})
        assert resposta.status_code == 200
        assert resposta.json() == assentos.pegar(esc.banco, esc.bruno)
    prazo, tarefa = resposta.json()["fila"]
    assert prazo["id"] == p["id"] and tarefa["id"] == t["id"]
    assert prazo["ate"] == prazo["data_fatal"] == c["data_fatal"]
    assert prazo["data_interna"] == c["data_interna"]
    assert prazo["a_conferir"] and prazo["acao"] == "conferir data"
    assert tarefa["ate"] == dia and "data_fatal" not in tarefa
    texto = markdown.trabalho(resposta.json())
    assert "interna " in texto and "fatal " in texto and "data a conferir" in texto
    assert situacao(esc, p["id"]) == "cadastrado"
    trabalho.conferir(esc.banco, esc.bruno, p["id"], True)
    assert assentos.pegar(esc.banco, esc.bruno)["fila"][0]["acao"] == "começar"
    trabalho.pegar(esc.banco, esc.bruno, p["id"])
    assert assentos.pegar(esc.banco, esc.bruno)["fila"][0]["acao"] == "retomar"


def test_prazo_com_duas_ias(esc: Escritorio):
    caso, p = prazo_de(esc)
    ia(esc, nome="Pesquisadora", responsavel="Bruno", faz="Pesquisa")
    for nome, acao in [
        (esc.robo.nome, "Minutar"),
        ("Pesquisadora", "Pesquisar"),
        ("Pesquisadora", "Comparar"),
    ]:
        caderno.registrar(
            esc.banco,
            esc.bruno,
            "tarefa",
            {
                "caso": caso["id"],
                "quem": nome,
                "origem": p["id"],
                "o_que": acao,
                "antes_do_fatal": 2,
            },
        )
    fila = assentos.pegar(esc.banco, esc.bruno)
    grupos = fila["fila"][0]["ias"]
    assert {g["nome"]: len(g["tarefas"]) for g in grupos} == {esc.robo.nome: 1, "Pesquisadora": 2}
    assert "Pesquisadora" in markdown.trabalho(fila)
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        assert "Pesquisadora" in tela(esc, api, esc.bruno)
    assert conexao.onde_estamos(esc.banco, esc.bruno)["meus_prazos"][0]["ias"] == grupos
    assert assentos.pegar(esc.banco, esc.dora)["fila"] == []
    propria = assentos.pegar(esc.banco, esc.robo)
    assert propria["total"] == 1 and "Pesquisar" not in markdown.trabalho(propria)
    assert (
        caderno.ler(esc.banco, esc.bruno, p["id"])["campos"]["responsavel"] == esc.bruno.pessoa_id
    )


def test_retomar_versao_visivel_e_correcao(esc: Escritorio):
    _, p = prazo_de(esc)
    trabalho.conferir(esc.banco, esc.bruno, p["id"], True)
    v = trabalho.entregar(
        esc.banco, esc.bruno, p["id"], texto="# Peça\n\nVersão inicial.", revisor="Ana"
    )
    assert assentos.pegar(esc.banco, esc.bruno)["fila"][0]["acao"] == "aguardar revisão"
    trabalho.conferir(esc.banco, esc.ana, v["id"], False, "Rever o pedido.")
    retomada = assentos.pegar(esc.banco, esc.bruno, p["id"])
    assert retomada["acao"] == "corrigir"
    assert retomada["ultima_entrega"] == v["id"]
    texto = markdown.trabalho(retomada)
    assert v["id"] in texto and "Rever o pedido." in texto


def test_solo_nao_simula_segunda_pessoa(esc: Escritorio):
    prazo_de(esc, quem=esc.bruno)
    assert (
        assentos.pegar(esc.banco, esc.bruno)["fila"][0]["acao"]
        == "pedir conferência a outra pessoa"
    )


async def test_ia_entrega_uma_vez_e_retorna_para_corrigir(esc: Escritorio):
    caso, p = prazo_de(esc)
    t = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {
            "caso": caso["id"],
            "origem": p["id"],
            "quem": esc.robo.nome,
            "o_que": "Pesquisar",
            "antes_do_fatal": 3,
        },
    )
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["robo"]) as robo:
            assert t["id"] in texto(await robo.call_tool("pegar_trabalho", {}))
            await robo.call_tool("pegar_trabalho", {"id": t["id"]})
            entrega = await robo.call_tool(
                "entregar", {"id": t["id"], "texto": "# Pesquisa\n\nResultado."}
            )
            assert t["id"] not in texto(await robo.call_tool("pegar_trabalho", {}))
        trabalho.conferir(
            esc.banco, esc.bruno, entrega.structured_content["id"], False, "Conferir a fonte."
        )
        async with Client(url, auth=esc.tokens["robo"]) as nova:
            assert "corrigir" in texto(await nova.call_tool("pegar_trabalho", {}))
            assert "Conferir a fonte" in texto(
                await nova.call_tool("pegar_trabalho", {"id": t["id"]})
            )
    assert situacao(esc, p["id"]) == "cadastrado"


def test_entrega_interna_na_fila_da_ia(esc: Escritorio, monkeypatch):
    caso, p = prazo_de(esc)
    t = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {
            "caso": caso["id"],
            "quem": esc.robo.nome,
            "origem": p["id"],
            "o_que": "Pesquisar",
            "antes_do_fatal": 2,
        },
    )

    def etapa():
        return assentos.pegar(esc.banco, esc.bruno)["fila"][0]["ias"][0]["tarefas"][0]

    assert not etapa()["aviso"]
    dia = date.fromisoformat(etapa()["ate"])
    monkeypatch.setattr(trabalho, "hoje", lambda: dia)
    assert etapa()["aviso"] == "Entrega interna para hoje"
    dia += timedelta(days=1)
    assert "Entrega interna atrasada" in markdown.trabalho(assentos.pegar(esc.banco, esc.bruno))
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        html = tela(esc, api, esc.bruno)
        assert "Entrega interna atrasada" in html and f"prazo interno {t['id']}" in html
    trabalho.entregar(esc.banco, esc.robo, t["id"], texto="Pesquisa pronta", revisor="Bruno")
    assert not etapa()["aviso"]
