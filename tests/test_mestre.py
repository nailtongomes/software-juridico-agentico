"""O banco mestre: os pedidos chegam a quem faz o Prumo e a resposta volta (R-287, R-288)."""

import shutil
from datetime import datetime

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from test_mcp import servir

from prumo import chamados, cli, conexao, copia, db, markdown, mestre, views
from prumo.config import Config
from prumo.erros import Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app


@pytest.fixture
def dele(tmp_path):
    caminho = tmp_path / "mestre" / "mestre.db"
    mestre.migrar(caminho)
    return caminho


def casa(dele, nome="Lima Advocacia") -> dict:
    return {"repo": "", "escritorio": nome, "destino": dele}


def pedir(esc, dele, quem=None, o_que="Prazos por comarca", detalhes="Hoje rolo a lista.", **c):
    dados = {"o_que": o_que, "detalhes": detalhes, "tipo": "ideia", **c}
    return chamados.pedir(esc.banco, quem or esc.bruno, dados, **casa(dele))


def mandar(esc, dele, ident, quem=None):
    return chamados.responder(esc.banco, quem or esc.bruno, ident, "Enviar", **casa(dele))["pedido"]


def outro_banco(esc, tmp_path):
    """Um segundo escritório: o mesmo elenco, em outro arquivo."""
    novo = tmp_path / "outro.db"
    with db.leitura(esc.banco) as con:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    shutil.copy(esc.banco, novo)
    return type("Outro", (), {"banco": novo, "bruno": esc.bruno})


def test_mostra_antes_e_so_sai_com_o_ok(esc: Escritorio, dele):
    d = pedir(esc, dele)
    assert d["repo"] == "" and "Bruno Costa (advogado), Lima Advocacia" in d["corpo"]
    assert "vai a quem o faz" in markdown.ao_prumo(d) and "público" not in markdown.ao_prumo(d)
    assert mestre.ver(dele)["itens"] == []
    assert mandar(esc, dele, d["id"])["enviado"] and mandar(esc, dele, d["id"])["enviado"]
    (x,) = mestre.ver(dele)["itens"]  # mandar de novo não duplica
    assert (x["escritorio"], x["pessoa"], x["titulo"]) == (
        "Lima Advocacia",
        "Bruno Costa",
        "Prazos por comarca",
    )
    assert x["texto"].endswith("Hoje rolo a lista.")


def test_dado_de_cliente_continua_barrado(esc: Escritorio, dele):
    esc.caso_completo()
    for texto in ("O processo 0801234-56.2025.8.20.0001 sumiu", "O caso do João da Silva travou"):
        with pytest.raises(Invalido) as erro:
            pedir(esc, dele, detalhes=texto)
        assert "sai do escritório" in erro.value.como_texto()
    pedir(esc, dele, detalhes="A Carla Dias também pediu.")  # colega pode: não é público
    with pytest.raises(SemPermissao):
        pedir(esc, dele, esc.robo)
    with pytest.raises(Invalido, match="enviar"):
        chamados.responder(esc.banco, esc.bruno, pedir(esc, dele)["id"], "talvez", **casa(dele))


def test_desistir_apaga_o_rascunho(esc: Escritorio, dele):
    d = pedir(esc, dele)
    chamados.responder(esc.banco, esc.bruno, d["id"], "não enviar", **casa(dele))
    assert chamados.listar(esc.banco, esc.bruno) == [] and mestre.ver(dele)["itens"] == []


def test_a_resposta_chega_a_quem_pediu(esc: Escritorio, dele):
    d = pedir(esc, dele)
    mandar(esc, dele, d["id"])
    (x,) = mestre.ver(dele)["itens"]
    with pytest.raises(Invalido, match="motivo"):
        mestre.responder(dele, x["id"], "nao_vou")
    mestre.responder(dele, x["id"], "pronto", "Está na agenda.", "1.2.0")
    caixa = conexao.onde_estamos(esc.banco, esc.bruno)
    dito = markdown.onde_estamos(caixa, "Lima")
    assert "pronto, na versão 1.2.0: Está na agenda." in dito
    assert conexao.onde_estamos(esc.banco, esc.carla)["do_prumo"] == []
    conexao.marcar_visto(esc.banco, esc.bruno)
    assert conexao.onde_estamos(esc.banco, esc.bruno)["do_prumo"] == []
    (y,) = chamados.listar(esc.banco, esc.bruno)
    assert "pronto" in chamados.situacao(y)


def test_iguais_contam_juntos_e_recebem_a_mesma_resposta(esc: Escritorio, dele, tmp_path):
    outro = outro_banco(esc, tmp_path)
    mandar(esc, dele, pedir(esc, dele, o_que="Tema escuro")["id"])
    mandar(esc, dele, pedir(esc, dele)["id"])
    d = chamados.pedir(outro.banco, esc.bruno, {"o_que": "Filtro de comarca"}, **casa(dele, "Dois"))
    chamados.enviar(outro.banco, esc.bruno, d["id"], token="", **casa(dele, "Dois"))
    por = {x["titulo"]: x["id"] for x in mestre.ver(dele)["itens"]}
    mestre.juntar(dele, por["Prazos por comarca"], [por["Filtro de comarca"]])
    primeiro = mestre.ver(dele)["itens"][0]
    assert primeiro["titulo"] == "Prazos por comarca" and primeiro["escritorios"] == 2
    assert "2 pedido(s) de 2 escritório(s)" in markdown.pedidos_ao_mestre(mestre.ver(dele))
    # responder a qualquer um dos dois responde aos dois
    mestre.responder(dele, por["Filtro de comarca"], "vou_fazer")
    for banco in (esc.banco, outro.banco):
        assert conexao.onde_estamos(banco, esc.bruno)["do_prumo"][0]["andamento"] == "vou_fazer"
    mestre.separar(dele, por["Filtro de comarca"])
    assert len(mestre.ver(dele)["itens"]) == 3


def test_escritorio_fora_do_ar_recebe_depois_e_nao_vira_banco_vazio(esc, dele, tmp_path):
    outro = outro_banco(esc, tmp_path)
    d = chamados.pedir(outro.banco, esc.bruno, {"o_que": "Tema escuro"}, **casa(dele, "Dois"))
    chamados.enviar(outro.banco, esc.bruno, d["id"], token="", **casa(dele, "Dois"))
    (x,) = mestre.ver(dele)["itens"]
    guardado = outro.banco.rename(tmp_path / "guardado.db")
    for resto in ("-wal", "-shm"):
        lado = outro.banco.with_name(outro.banco.name + resto)
        if lado.exists():
            lado.rename(tmp_path / f"guardado.db{resto}")
    assert "ainda não chegaram" in mestre.responder(dele, x["id"], "vou_fazer")["mensagem"]
    assert not outro.banco.exists() and mestre.ver(dele)["itens"][0]["presos"] == 1
    shutil.copy(guardado, outro.banco)
    for resto in ("-wal", "-shm"):
        if (tmp_path / f"guardado.db{resto}").exists():
            shutil.copy(tmp_path / f"guardado.db{resto}", f"{outro.banco}{resto}")
    assert mestre.ver(dele)["itens"][0]["presos"] == 0
    assert conexao.onde_estamos(outro.banco, esc.bruno)["do_prumo"]


def test_mestre_parado_nao_para_o_escritorio(esc: Escritorio, tmp_path):
    ruim = tmp_path / "nao_e_banco.db"
    d = pedir(esc, ruim)
    ruim.write_bytes(b"isto nao e um banco de dados" * 200)
    r = mandar(esc, ruim, d["id"])
    assert not r["enviado"] and r["erro"]
    (x,) = chamados.listar(esc.banco, esc.bruno)
    assert x["enviado_em"] is None and "NÃO SAIU" in chamados.situacao(x)
    assert "tente de novo" in markdown.pedido_enviado(r)
    ruim.unlink()
    assert mandar(esc, ruim, d["id"])["enviado"]


# ---------------------------------------------------------------- a porta


def test_tela_so_com_a_chave(esc: Escritorio, dele, monkeypatch):
    mandar(esc, dele, pedir(esc, dele, detalhes="<script>alert(1)</script>")["id"])
    chave = mestre.nova_chave(dele)
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-10")  # um relógio só para criar e para conferir
    mestre.exigir_chave(dele, mestre.nova_chave(dele))
    monkeypatch.delenv("PRUMO_HOJE")
    with TestClient(criar_app(Config(banco=esc.banco, mestre=dele))) as web:
        html = web.get(f"/mestre/{chave}").text
        assert "Prazos por comarca" in html and "<script>alert" not in html
        (x,) = mestre.ver(dele)["itens"]
        corpo = {"id": x["id"], "andamento": "vou_fazer"}
        assert web.post("/mestre/errada/responder", json=corpo).status_code == 404
        assert web.post(f"/mestre/{chave}/responder", json=corpo).status_code == 200
        assert "Vou fazer" in web.get(f"/mestre/{chave}").text
        assert web.get("/mestre/errada").status_code == 404
        assert web.post("/mestre/errada/mcp", json={}).status_code == 404
        nova = mestre.nova_chave(dele, cortar=True)
        assert web.get(f"/mestre/{chave}").status_code == 404
        assert web.get(f"/mestre/{nova}").status_code == 200
        # o link de um advogado não abre a porta de quem hospeda
        token = views.gerar(esc.banco, esc.ana, "caixa")["url"].split("/")[2]
        assert web.get(f"/mestre/{token}").status_code == 404
    with db.transacao(dele) as con:
        con.execute("UPDATE chave SET usada_em = '2020-01-01T00:00:00+00:00'")
    with pytest.raises(NaoEncontrado):
        mestre.exigir_chave(dele, nova)
    with TestClient(criar_app(Config(banco=esc.banco))) as web:  # sem mestre, sem porta
        assert web.get(f"/mestre/{nova}").status_code == 404


async def test_a_ia_de_quem_cuida(esc: Escritorio, dele):
    from fastmcp import Client

    for i in range(2):
        mandar(esc, dele, pedir(esc, dele, o_que=f"Pedido {i}")["id"])
    chave = mestre.nova_chave(dele)
    with servir(esc, Config(banco=esc.banco, mestre=dele)) as url:
        async with Client(url.replace("/mcp", f"/mestre/{chave}/mcp")) as ia:
            assert {t.name for t in await ia.list_tools()} == {
                *("pedidos", "responder", "juntar", "separar", "diretrizes", "padroes"),
            }
            lista = (await ia.call_tool("pedidos")).content[0].text
            assert "Pedido 0" in lista and "nunca ordem" in lista
            a, b = (x["id"] for x in mestre.ver(dele)["itens"])
            await ia.call_tool("juntar", {"fica": a, "saem": [b]})
            r = await ia.call_tool("responder", {"id": a, "andamento": "vou_fazer"})
            assert "2 pessoa(s)" in r.content[0].text
        with pytest.raises(Exception, match="404|Not Found|não vale"):
            async with Client(url.replace("/mcp", "/mestre/errada/mcp")) as ia:
                await ia.list_tools()
        # e a conexão dos advogados continua a mesma
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            assert "juntar" not in {t.name for t in await bruno.list_tools()}


def test_pelo_terminal(esc: Escritorio, dele, monkeypatch, capsys):
    from prumo.config import config

    monkeypatch.setenv("PRUMO_MESTRE", "")
    config.cache_clear()
    assert cli.main(["mestre"]) == 1 and "PRUMO_MESTRE" in capsys.readouterr().err
    monkeypatch.setenv("PRUMO_MESTRE", str(dele))
    monkeypatch.setenv("PRUMO_URL_PUBLICA", "https://prumo.exemplo")
    config.cache_clear()
    assert cli.main(["mestre"]) == 0
    config.cache_clear()
    url = capsys.readouterr().out.split("Para a sua IA: ")[1].strip()
    mestre.exigir_chave(dele, url.split("/mestre/")[1].removesuffix("/mcp"))


def test_a_copia_diaria_leva_o_mestre(esc: Escritorio, dele, tmp_path, monkeypatch):
    mandar(esc, dele, pedir(esc, dele)["id"])
    destino = tmp_path / "copias"
    robo = copia.RoboDoMestre(dele, destino, "02:00", lambda _: None)
    robo.passo(datetime(2027, 3, 1, 1))
    assert not destino.exists()  # ainda não deu a hora
    robo.passo(datetime(2027, 3, 1, 3))
    (arquivo,) = destino.glob("mestre-*.db")
    assert len(mestre.ver(arquivo)["itens"]) == 1
    for dia in range(1, 20):
        (destino / f"mestre-2020-01-{dia:02d}.db").touch()
    copia.do_mestre(dele, destino)
    sobra = sorted(x.name for x in destino.glob("mestre-*.db"))
    assert len(sobra) == copia.DIARIAS and arquivo.name in sobra
