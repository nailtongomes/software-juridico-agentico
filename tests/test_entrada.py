"""Entrar sem pedir link todo dia (R-282) e o que a IA errava por falta de aviso (R-283)."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto

from prumo import caderno, convites, db, views
from prumo.config import Config
from prumo.main import criar_app


@pytest.fixture
def site(esc: Escritorio) -> TestClient:
    return TestClient(criar_app(Config(banco=esc.banco, url_publica="http://localhost")))


def link(esc: Escritorio, quem=None) -> str:
    return views.gerar(esc.banco, quem or esc.bruno, "caixa")["caminho"]


def manter(site: TestClient, caminho: str) -> str:
    r = site.post(caminho.replace("/caixa", "/manter"))
    assert r.status_code == 200, r.text
    return r.json()["ir"]


def expira(esc: Escritorio, caminho: str) -> datetime:
    return datetime.fromisoformat(views.expira_em(esc.banco, caminho.split("/")[2]))


def test_o_aparelho_entra_pelo_endereco_e_o_link_da_conversa_vence_no_dia(esc, site):
    antigo = link(esc)
    assert "Manter aberto neste aparelho" in site.get(antigo.replace("/caixa", "/mais")).text
    novo = manter(site, antigo)
    assert novo != antigo
    r = site.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == novo
    assert "Este aparelho entra direto" in site.get(novo.replace("/caixa", "/mais")).text
    assert expira(esc, antigo) < datetime.now(UTC) + timedelta(hours=25)
    assert expira(esc, novo) > datetime.now(UTC) + timedelta(days=29)
    # outro aparelho, sem o cookie, vê a página comum
    assert "Para ver o seu dia" in TestClient(site.app).get("/").text


def test_o_cookie_nao_abre_nada_sozinho_e_nao_se_le_na_pagina(esc, site):
    r = site.post(link(esc).replace("/caixa", "/manter"))
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert site.get("/v/qualquer/caixa").status_code == 404


def test_https_so_manda_o_cookie_por_https(esc):
    app = criar_app(Config(banco=esc.banco, url_publica="https://prumo.exemplo"))
    r = TestClient(app).post(link(esc).replace("/caixa", "/manter"))
    assert "secure" in r.headers["set-cookie"].lower()


@pytest.mark.parametrize("como", ["cancelar", "sair", "acesso"])
def test_cortar_a_entrada(esc, site, como):
    novo = manter(site, link(esc))
    if como == "cancelar":
        views.cancelar(esc.banco, esc.bruno)
    elif como == "sair":
        assert site.post(novo.replace("/caixa", "/sair")).status_code == 200
    else:
        convites.tirar_acesso(esc.banco, esc.ana, "Bruno")
    assert "Para ver o seu dia" in site.get("/").text
    assert site.get(novo).status_code == 404


def test_renova_com_o_uso_ate_noventa_dias(esc, site):
    novo = manter(site, link(esc))
    comeco = datetime.now(UTC) - timedelta(days=80)
    with db.transacao(esc.banco) as con:
        con.execute(
            "UPDATE link SET criado_em = ? WHERE json_extract(parametros, '$.fixa')",
            (comeco.isoformat(timespec="seconds"),),
        )
    site.get("/")
    assert abs(expira(esc, novo) - (comeco + timedelta(days=90))) < timedelta(minutes=1)
    # o link comum não se renova sozinho
    comum = link(esc)
    antes = expira(esc, comum)
    site.get(comum)
    assert expira(esc, comum) == antes


def test_a_entrada_leva_o_nivel_do_link(esc, site):
    """Link de uma IA que só prepara não vira acesso inteiro no aparelho (R-271)."""
    preso = replace(esc.bruno, escopo="prepara")
    novo = manter(site, link(esc, preso))
    with db.leitura(esc.banco) as con:
        x = con.execute("SELECT escopo FROM link WHERE prefixo = ?", (novo.split("/")[2][:8],))
        assert x.fetchone()["escopo"] == "prepara"


# ---------------------------------------------------------------- o que a IA errava


async def test_recusas_dizem_o_limite_e_a_forma(esc: Escritorio):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as ia:
            assert "Agenda" in texto(await ia.call_tool("agenda", {"dias": 45}))
            with pytest.raises(ToolError, match="`dias` vai até 92"):
                await ia.call_tool("agenda", {"dias": 120})
            with pytest.raises(ToolError, match="`dias` é no mínimo 1"):
                await ia.call_tool("agenda", {"dias": 0})
            with pytest.raises(ToolError, match="`dias` é um número inteiro"):
                await ia.call_tool("agenda", {"dias": "muitos"})


async def test_os_tipos_de_todo_dia_se_gravam_sem_perguntar_os_campos(esc: Escritorio):
    """Só com o que a descrição de `registrar` marca com *: é a chamada que se economiza."""
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as ia:

            async def gravar(tipo: str, **campos) -> str:
                r = await ia.call_tool("registrar", {"tipo": tipo, "campos": campos})
                return json.loads(texto(r))["id"]

            cliente = await gravar("cliente", nome="Maria de Teste")
            caso = await gravar("caso", titulo="Revisional", cliente=cliente)
            proc = await gravar("processo", numero="0801234-56.2025.8.20.0001", caso=caso)
            await gravar("tarefa", o_que="Pedir o contrato")
            await gravar("compromisso", o_que="Reunião", quando="2027-03-10T14:00")
            await gravar("prazo", descricao="Réplica", processo=proc, data_fatal="2027-03-10")
            conta = {"dias": 15, "a_partir_de": "2027-03-10"}
            await gravar("prazo", descricao="Contestação", processo=proc, **conta)


def test_numero_com_digito_trocado_entra_com_aviso(esc: Escritorio):
    _, caso, _ = esc.caso_completo()

    def registrar(numero: str) -> dict:
        campos = {"numero": numero, "caso": caso["id"]}
        return caderno.registrar(esc.banco, esc.bruno, "processo", campos)

    r = registrar("0801235-56.2025.8.20.0001")
    assert any("dígito trocado" in a for a in r["alertas"])
    certo = registrar("08012356020258200001")
    assert not any("dígito" in a for a in certo.get("alertas", []))
    c = caderno.ler(esc.banco, esc.bruno, certo["id"])["campos"]
    assert c["numero"] == "0801235-60.2025.8.20.0001"
    assert not registrar("PA 123/2025").get("alertas")
    novo = {"numero": "0801235-42.2025.8.20.0001"}
    r = caderno.atualizar(esc.banco, esc.bruno, certo["id"], None, novo)
    assert any("dígito trocado" in a for a in r["alertas"])
