from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto
from test_trabalho import prazo_de

from prumo import caderno, db, meu_painel, plano_prazo, revisao, views
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app


def test_preferencia_pessoal_preserva_datas(esc):
    _, p = prazo_de(esc)
    plano = [plano_prazo.Entrega(o_que="Ler"), plano_prazo.Entrega(o_que="Minutar", depois_de=1)]

    def enviar(codigo=None):
        return plano_prazo.distribuir(esc.banco, esc.bruno, p["id"], plano, codigo)

    inicial = enviar()
    meu_painel.mudar(esc.banco, esc.bruno, {"dias_revisao": 4})
    with pytest.raises(Conflito):
        enviar(inicial["confirmar"])
    nova = enviar()
    assert [x["antes_do_fatal"] for x in nova["entregas"]] == [5, 4]
    ids = enviar(nova["confirmar"])["ids"]
    meu_painel.mudar(esc.banco, esc.bruno, {"dias_revisao": "padrao"})
    assert meu_painel.ver(esc.banco, esc.bruno)["dias_revisao"] == 2
    assert caderno.ler(esc.banco, esc.bruno, ids[1])["campos"]["antes_do_fatal"] == 4


def test_ajuste_explicito_e_permissoes(esc):
    _, p = prazo_de(esc)
    for valor in [True, 0, 31, 2.5, "4", None]:
        with pytest.raises(Invalido):
            revisao.guardar(esc.banco, esc.bruno, valor)
    for ator in [
        esc.robo,
        replace(esc.bruno, escopo="prepara"),
        replace(esc.bruno, escopo="leitura"),
    ]:
        with pytest.raises(SemPermissao):
            revisao.guardar(esc.banco, ator, 4)
    revisao.guardar(esc.banco, esc.bruno, 4)
    revisao.guardar(esc.banco, esc.bruno, 4)
    with db.leitura(esc.banco) as con:
        assert revisao.dias(con, esc.ana) == 2
        assert (
            con.execute("SELECT count(*) FROM evento WHERE acao=?", (revisao.ACAO,)).fetchone()[0]
            == 1
        )
    plano = [plano_prazo.Entrega(o_que="Ler", antes_do_fatal=1)]
    assert (
        plano_prazo.distribuir(esc.banco, esc.bruno, p["id"], plano)["entregas"][0][
            "antes_do_fatal"
        ]
        == 1
    )


async def test_mcp_tela_http(esc):
    esc.caso_completo()
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            assert "4 dias úteis" in texto(
                await c.call_tool("painel", {"mudar": {"dias_revisao": 4}})
            )
            assert "4 dias úteis" in texto(await c.call_tool("painel", {}))
    tela = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        assert "4 dias úteis" in api.get(tela).text
        rota = "/v1/eu/revisao"
        h = {"Authorization": "Bearer " + esc.tokens["bruno"]}
        assert api.get(rota, headers=h).json() == {"dias_revisao": 4}
        assert api.put(rota, headers=h, json={"dias_revisao": 1}).json()["dias_revisao"] == 1
        assert "1 dia útil" in api.get(tela).text
        r = api.post(
            tela.removesuffix("/caixa") + "/painel", json={"mudar": {"dias_revisao": "padrao"}}
        )
        assert r.json()["dias_revisao"] == 2
