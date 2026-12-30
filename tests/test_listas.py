"""Listas fechadas (R-517 a R-521): o padrão, o que quem hospeda muda e o que a casa soma."""

from pathlib import Path

import pytest
from conftest import Escritorio
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir

from prumo import arrumacao, caderno, catalogo, db, glossario, listas, mestre, wiki
from prumo.config import Config
from prumo.erros import Conflito, Invalido, NaoEncontrado, SemPermissao


@pytest.fixture
def dele(tmp_path: Path):
    caminho = tmp_path / "mestre.db"
    listas.ligar(caminho)
    yield caminho
    listas.ligar(None)


def caso(esc: Escritorio, area: str, ator=None) -> dict:
    ator = ator or esc.bruno
    c = caderno.registrar(esc.banco, ator, "cliente", {"nome": f"Cliente {area}"})
    campos = {"titulo": f"Caso {area}", "cliente": c["id"], "area": area}
    return caderno.registrar(esc.banco, ator, "caso", campos)


def area_de(esc: Escritorio, nota: str) -> str:
    return caderno.ler(esc.banco, esc.ana, nota)["campos"]["area"]


def test_a_opcao_se_grava_como_esta_na_lista(esc: Escritorio):
    assert area_de(esc, caso(esc, "TRABALHISTA")["id"]) == "Trabalhista"
    assert area_de(esc, caso(esc, "direito do trabalho")["id"]) == "Trabalhista"


def test_fora_da_lista_recusa_com_as_opcoes_e_diz_quem_acrescenta(esc: Escritorio):
    with pytest.raises(Invalido) as erro:
        caso(esc, "Aeronáutico")
    dito = erro.value.como_texto()
    assert "Ambiental" in dito and "sócio" in dito and "grave sem `area`" in dito
    with pytest.raises(Invalido) as erro:
        caso(esc, "Aeronáutico", esc.ana)
    assert '{"termo": "Aeronáutico", "lista": "area"}' in erro.value.como_texto()


def test_o_escritorio_acrescenta_da_outro_nome_e_tira(esc: Escritorio):
    nova = {"termo": "Aeronáutico", "lista": "area"}
    with pytest.raises(SemPermissao):
        caderno.registrar(esc.banco, esc.bruno, "termo", nova)
    with pytest.raises(Invalido):
        caderno.registrar(esc.banco, esc.ana, "termo", nova, visibilidade="privado")
    t = caderno.registrar(esc.banco, esc.ana, "termo", nova)
    c = caso(esc, "aeronautico")
    assert area_de(esc, c["id"]) == "Aeronáutico"
    for repetida in ("AERONAUTICO", "cível"):
        with pytest.raises(Conflito):
            caderno.registrar(esc.banco, esc.ana, "termo", {"termo": repetida, "lista": "area"})
    apelido = {"termo": "JT", "lista": "area", "no_prumo": "trabalhista"}
    caderno.registrar(esc.banco, esc.ana, "termo", apelido)
    assert area_de(esc, caso(esc, "JT")["id"]) == "Trabalhista"
    with pytest.raises(Invalido):
        caderno.registrar(esc.banco, esc.ana, "termo", {**apelido, "termo": "X", "no_prumo": "Y"})
    # sai da lista; o que já foi gravado fica, e mudar outra coisa não esbarra nele
    caderno.tirar(esc.banco, esc.ana, t["id"])
    lido = caderno.ler(esc.banco, esc.ana, c["id"])
    mudou = {"area": "Aeronáutico", "parte_contraria": "Voa S.A."}
    caderno.atualizar(esc.banco, esc.ana, c["id"], lido["versao"], mudou)
    assert area_de(esc, c["id"]) == "Aeronáutico"
    lido = caderno.ler(esc.banco, esc.ana, c["id"])
    with pytest.raises(Invalido):
        caderno.atualizar(esc.banco, esc.ana, c["id"], lido["versao"], {"area": "Espacial"})


def test_carga_de_dados_nao_perde_e_arrumar_mostra(esc: Escritorio):
    with db.transacao(esc.banco) as con:
        cli = caderno.registrar_em(con, esc.ana, "cliente", {"nome": "Sol Ltda"})["id"]
        eu = esc.ana.pessoa_id
        quem = {"responsavel": eu, "controlador": eu}
        campos = {"titulo": "Obra", "cliente": cli, "area": "Dir. Aéreo", **quem}
        c = caderno.registrar_em(con, esc.ana, "caso", campos)["id"]
    d = arrumacao.ver(esc.banco, esc.ana)
    assert d["fora"] == [{"campo": "caso.area", "valores": [("Dir. Aéreo", 1)]}]
    r = arrumacao.propor(esc.banco, esc.ana, trocar={"caso.area": {"Dir. Aéreo": "Bancário"}})
    arrumacao.fazer(esc.banco, esc.ana, r["id"])
    assert area_de(esc, c) == "Bancário" and not arrumacao.ver(esc.banco, esc.ana)["fora"]


def test_quem_hospeda_acrescenta_e_tira_do_padrao(esc: Escritorio, dele: Path):
    mestre.migrar(dele)
    listas.mudar_padrao(dele, "area", "Aeronáutico")
    assert area_de(esc, caso(esc, "aeronáutico")["id"]) == "Aeronáutico"
    antigo = caso(esc, "Digital")
    listas.mudar_padrao(dele, "Áreas do direito", "digital", tirar=True)
    with pytest.raises(Invalido):
        caso(esc, "Digital")
    assert area_de(esc, antigo["id"]) == "Digital"
    assert "Digital" in listas.do_mestre(dele)[0]["tiradas"]
    listas.mudar_padrao(dele, "area", "digital")  # volta como era escrita
    assert "Digital" in listas.padrao("area")
    with pytest.raises(Conflito):
        listas.mudar_padrao(dele, "area", "DIGITAL")
    with pytest.raises(NaoEncontrado):
        listas.mudar_padrao(dele, "area", "Nada", tirar=True)
    with pytest.raises(Invalido, match="depende"):
        listas.mudar_padrao(dele, "compromisso", "audiencia", tirar=True)


def test_o_codigo_so_depende_do_que_ninguem_tira():
    """Todo valor que `APELIDOS` e as regras usam está entre os fixos."""
    for tipo, campos in catalogo.APELIDOS.values():
        for campo, valor in campos.items():
            if lista := listas.DO_CAMPO.get((tipo, campo)):
                assert valor in listas.LISTAS[lista].fixas
    for (tipo, campo), lista in listas.DO_CAMPO.items():
        assert catalogo.tipo(tipo).schema["properties"][campo]["x-lista"] == lista
        x = listas.LISTAS[lista]
        assert set(x.fixas) <= set(x.opcoes)
        assert set(x.outros_nomes.values()) <= set(x.opcoes)
    enum = catalogo.tipo("termo").schema["properties"]["lista"]["enum"]
    assert enum == list(listas.LISTAS)


def test_a_ia_ve_as_opcoes_e_a_abertura_nao_cresce(esc: Escritorio):
    caderno.registrar(esc.banco, esc.ana, "termo", {"termo": "Vistoria", "lista": "compromisso"})
    assert "Vistoria" in wiki.ler(esc.banco, esc.bruno, "compromisso")["opcoes"]["tipo"]
    with db.leitura(esc.banco) as con:
        assert glossario.do_escritorio(con) == []


async def test_pelo_mcp_do_escritorio_e_de_quem_hospeda(esc: Escritorio, dele: Path):
    chave = mestre.nova_chave(dele)
    with servir(esc, Config(banco=esc.banco, mestre=dele)) as url:
        async with Client(url.replace("/mcp", f"/mestre/{chave}/mcp")) as ia:
            r = await ia.call_tool("padroes", {"lista": "area", "acrescentar": "Aeronáutico"})
            assert "vale para todos" in r.content[0].text
            assert "Aeronáutico" in (await ia.call_tool("padroes")).content[0].text
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            campos = (await c.call_tool("tipos", {"tipo": "caso"})).content[0].text
            assert "Aeronáutico" in campos and "Trabalhista" in campos
            quando = {"o_que": "Ver a obra", "quando": "2026-05-04T10:00"}
            dados = {"tipo": "compromisso", "campos": {**quando, "tipo": "Vistoria"}}
            with pytest.raises(ToolError, match="Sustentação oral"):
                await c.call_tool("registrar", dados)


def test_pelas_telas(esc: Escritorio, dele: Path):
    from fastapi.testclient import TestClient

    from prumo import views
    from prumo.main import criar_app

    chave = mestre.nova_chave(dele)
    with TestClient(criar_app(Config(banco=esc.banco, mestre=dele))) as web:
        base = f"/mestre/{chave}"
        assert "Listas de todos os escritórios" in web.get(base).text
        r = web.post(f"{base}/padrao", json={"lista": "area", "item": "Aeronáutico"})
        assert r.status_code == 200 and "Aeronáutico" in web.get(base).text
        errada = web.post("/mestre/errada/padrao", json={"lista": "area", "item": "X"})
        assert errada.status_code in (401, 403, 404)
        t = views.gerar(esc.banco, esc.ana, "arrumar")["caminho"].rsplit("/", 1)[1]
        nova = {"lista": "sistema", "termo": "Themis"}
        r = web.post(f"/arrumar/{t}/acrescentar", json=nova)
        assert r.status_code == 200, r.text
        assert "Themis" in web.get(f"/arrumar/{t}").text
        assert web.post(f"/arrumar/{t}/retirar", json={"id": r.json()["id"]}).status_code == 200
        assert "Themis" not in web.get(f"/arrumar/{t}").text
        b = views.gerar(esc.banco, esc.bruno, "arrumar")["caminho"].rsplit("/", 1)[1]
        assert "data-acrescentar" not in web.get(f"/arrumar/{b}").text
        assert web.post(f"/arrumar/{b}/acrescentar", json=nova).status_code == 403
