from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from test_ias import ia
from test_mcp import servir
from test_trabalho import prazo_de

from prumo import caderno, db, ias, modelo, pessoas, views, web
from prumo import central_prazos as central
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje


def test_transferencia_com_previa_e_escopo(tmp_path):
    b = tmp_path / "base.db"
    g = modelo.popular(b)
    a = g["nailton"]

    def troca(codigo=None):
        return central.passar_fila(b, a, "Lívia", "Dot", codigo)

    previa = troca()
    assert len(previa["itens"]) == 1 and "Comparar contratos" in previa["itens"][0]
    with pytest.raises(Invalido):
        central.passar_fila(b, g["francisco"], "Lívia", "Dot")
    with pytest.raises(SemPermissao):
        central.passar_fila(b, replace(a, escopo="prepara"), "Lívia", "Dot")
    with db.leitura(b) as con:
        destinos = {v: k for k, v in pessoas.nomes(con).items()}
        antes = ias.na_fila(con, destinos["Lívia"])
    with pytest.raises(Conflito):
        troca("errado")
    troca(previa["confirmar"])
    with db.leitura(b) as con:
        assert not ias.na_fila(con, destinos["Lívia"])
        assert ias.na_fila(con, destinos["Dot"]) == antes


async def test_pedido_pela_ia(esc):
    caso, _ = prazo_de(esc)
    for nome in ["Lívia", "Dot"]:
        ia(esc, nome=nome, responsavel="Bruno", faz="Pesquisa")

    def criar(acao):
        return caderno.registrar(
            esc.banco,
            esc.bruno,
            "tarefa",
            {"o_que": acao, "caso": caso["id"], "quem": "Lívia", "ate_quando": hoje().isoformat()},
        )

    criar("Pesquisar")
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            dados = {"item": "fila:Lívia", "para": "Dot"}
            r = await c.call_tool("passar", dados)
            codigo = r.structured_content["confirmar"]
            criar("Ler")
            with pytest.raises(Conflito):
                central.passar_fila(esc.banco, esc.bruno, "Lívia", "Dot", codigo)
            r = await c.call_tool("passar", dados)
            ok = await c.call_tool(
                "passar", {**dados, "confirmar": r.structured_content["confirmar"]}
            )
            assert "Dot" in ok.structured_content["mensagem"]


def test_tela_e_prazo_filho(esc):
    caso, p = prazo_de(esc)
    base = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"].removesuffix("/caixa")
    assert len(central.opcoes(esc.banco, esc.bruno, caso=caso["id"])["processos"]) == 1
    with TestClient(criar_app(Config(banco=esc.banco))) as c:
        assert "Criar prazo" in c.get(base + "/painel").text
        assert "Histórico de prazos" in c.get(base + "/lista?tipo=processo").text
        dados = {
            "tipo": "tarefa",
            "descricao": "Inicial",
            "quem": esc.bruno.pessoa_id,
            "data": hoje().isoformat(),
            "caso": caso["id"],
        }
        pai = c.post(base + "/prazos", json=dados).json()["id"]
        dados.update(origem=pai, descricao="Atender cliente")
        assert c.post(base + "/prazos", json=dados).status_code == 200
        assert "Atender cliente" in c.get(base + "/prazos?origem=" + pai).text
        dados.update(origem=p["id"], data=(hoje() + timedelta(days=90)).isoformat())
        assert c.post(base + "/prazos", json=dados).status_code >= 400


def test_texto_longo():
    destaque = "Intime-se para apresentar defesa"
    original = {"texto": "a" * 40000 + destaque + "b" * 900, "trecho": destaque}
    resumo = web._trecho_publico(original)
    assert resumo["longo"] and len(resumo["texto"]) <= 482
    assert destaque in resumo["texto"] and len(original["texto"]) > 40000


def test_publicacao_longa_so_abre_na_integra_quando_pedida(esc):
    cliente, _, proc = esc.caso_completo()
    texto = "Intime-se. " + ("Fundamentação detalhada. " * 1800) + "FIM DA PUBLICAÇÃO."
    pub = caderno.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        {"processo": proc["id"], "data": hoje().isoformat(), "teor": texto},
    )
    base = views.gerar(esc.banco, esc.dora, "caixa")["caminho"].removesuffix("/caixa")
    with TestClient(criar_app(Config(banco=esc.banco))) as c:
        pagina = c.get(base + "/painel?ver=publicacoes").text
        assert pub["id"] in pagina and "FIM DA PUBLICAÇÃO" not in pagina
        assert c.get(base + "/item/" + pub["id"]).json()["teor"] == texto
        resposta = c.post(
            base + "/prazos",
            json={
                "tipo": "prazo",
                "descricao": "Manifestação",
                "data": (hoje() + timedelta(days=12)).isoformat(),
                "quem": esc.bruno.pessoa_id,
                "processo": proc["id"],
                "origem": pub["id"],
            },
        )
        assert resposta.status_code == 200, resposta.text
        prazo = caderno.ler(esc.banco, esc.bruno, resposta.json()["id"])["campos"]
        assert prazo["publicacao"] == pub["id"] and prazo["situacao"] == "cadastrado"
        for k, x in [("processo", proc), ("cliente", cliente)]:
            assert (
                "Manifestação"
                in c.get(base + "/lista?tipo=prazo&situacao=todas&" + k + "=" + x["id"]).text
            )


async def test_retomar_unica_ia_pelo_responsavel(esc):
    tarefa = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        dict(
            o_que="Conferir contrato",
            quem=esc.robo.pessoa_id,
            ate_quando=hoje().isoformat(),
            revisor_padrao=esc.bruno.pessoa_id,
        ),
    )
    base = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"].removesuffix("/caixa")
    pedido = {"de": esc.robo.pessoa_id, "para": "mim"}
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        assert "Eu assumo" in api.get(base + "/prazos").text

        def enviar(perfil, **dados):
            return api.post(
                "/v1/fila/transferir",
                headers={"Authorization": "Bearer " + esc.tokens[perfil]},
                json=pedido | dados,
            )

        assert enviar("ana").status_code != 200
        assert enviar("robo").status_code != 200
        assert enviar("bruno", para=esc.carla.pessoa_id).status_code != 200
        previa = enviar("bruno")
        assert previa.status_code == 200, previa.text
        assert len(previa.json()["itens"]) == 1
        assert enviar("bruno", confirmar="errado").status_code == 409
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            await c.call_tool(
                "passar",
                dict(
                    item="fila:" + esc.robo.pessoa_id,
                    para="mim",
                    confirmar=previa.json()["confirmar"],
                ),
            )
    campos = caderno.ler(esc.banco, esc.bruno, tarefa["id"])["campos"]
    assert campos["quem"] == esc.bruno.pessoa_id
    assert campos["ate_quando"] == hoje().isoformat()
    with db.leitura(esc.banco) as con:
        assert not ias.na_fila(con, esc.robo.pessoa_id)


async def test_progresso_entre_ias(esc):
    from test_mcp import texto

    from prumo import mesa, trabalho

    caso, _ = prazo_de(esc)
    for nome in ["Lívia", "Dot"]:
        ia(esc, nome=nome, responsavel="Bruno", faz="Pesquisa")
    with db.leitura(esc.banco) as con:
        ids = {v: k for k, v in pessoas.nomes(con).items()}
    chave = pessoas.criar_token(esc.banco, ids["Lívia"])
    chave2 = pessoas.criar_token(esc.banco, ids["Dot"])
    item = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {
            "o_que": "Pesquisar",
            "caso": caso["id"],
            "quem": "Lívia",
            "ate_quando": hoje().isoformat(),
        },
    )["id"]
    rota = f"/v1/trabalhos/{item}"
    cab = {"Authorization": "Bearer " + chave}
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        antes = api.post(rota + "/assumir", headers=cab).json()
        previa = central.passar_fila(esc.banco, esc.bruno, "Lívia", "Dot")
        dados = {
            "versao": antes["versao"],
            "feito": "Li o contrato",
            "proximo": "Consultar precedentes",
            "pendencia": "Falta o anexo",
        }
        r = api.post(rota + "/progresso", headers=cab, json=dados)
        assert r.status_code == 200, r.text
        assert api.post(rota + "/progresso", headers=cab, json=dados).status_code == 409
        assert mesa.ao_lado(esc.banco, esc.bruno, item)["progresso"]["feito"] == "Li o contrato"
        with pytest.raises(Conflito):
            central.passar_fila(esc.banco, esc.bruno, "Lívia", "Dot", previa["confirmar"])
        previa = central.passar_fila(esc.banco, esc.bruno, "Lívia", "Dot")
        central.passar_fila(esc.banco, esc.bruno, "Lívia", "Dot", previa["confirmar"])
        assert api.post(rota + "/progresso", headers=cab, json=dados).status_code == 404
        novo = api.post(rota + "/assumir", headers={"Authorization": "Bearer " + chave2}).json()
        assert novo["ate"] == antes["ate"] and novo["progresso"]["autor"] == "Lívia"
    with servir(esc) as url:
        async with Client(url, auth=chave2) as dot:
            resumo = texto(await dot.call_tool("pegar_trabalho", {"id": item}))
            assert "Falta o anexo" in resumo and "Consultar precedentes" in resumo
            parcial = {**dados, "versao": novo["versao"], "feito": "Pesquisa concluída"}
            resposta = await dot.call_tool("pegar_trabalho", {"id": item, "parcial": parcial})
            assert "Progresso salvo" in texto(resposta)
    assert mesa.ao_lado(esc.banco, esc.bruno, item)["progresso"]["autor"] == "Dot"
    trabalho.entregar(
        esc.banco, pessoas.autenticar(esc.banco, chave2, "ia"), item, texto="Resultado da pesquisa."
    )
    assert mesa.ao_lado(esc.banco, esc.bruno, item)["progresso"] is None
