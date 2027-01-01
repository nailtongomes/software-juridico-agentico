"""Plantão em dois aparelhos. As duas pessoas podem ler, só uma confirma a versão."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_esteira import prazos, publicar
from test_ias import ia
from test_mcp import servir, texto
from test_permissoes_canais import auth

from prumo import caderno, chegou, db, pessoas, views
from prumo.config import Config
from prumo.main import criar_app


@pytest.fixture
def web(esc):
    with TestClient(criar_app(Config(banco=esc.banco, _env_file=None))) as cliente:
        yield cliente


def fila(web, esc, quem="dora"):
    r = web.get("/v1/triagem", headers=auth(esc.tokens[quem]))
    assert r.status_code == 200
    return r.json()["itens"]


def pedido(versao):
    return {"destino": "prazo", "versao": versao, "campos": {"dias": 15, "descricao": "Réplica"}}


def test_simular_e_disputar_mesma_versao_entre_tela_e_api(esc, web):
    _, _, proc = esc.caso_completo()
    pub = publicar(esc, proc)
    (item,) = fila(web, esc)
    assert item["id"] == pub and "texto" not in item
    dados = pedido(item["versao"])
    rota = f"/v1/triagem/{pub}"
    token = auth(esc.tokens["dora"])
    previa = web.post(rota, json=dados, headers=token)
    assert previa.status_code == 200 and previa.json()["simulacao"]
    assert not prazos(esc) and fila(web, esc) == [item]
    link = views.gerar(esc.banco, esc.ana, "chegou")["url"]
    html = web.get(link).text
    assert 'data-versao="' in html and "Simular sem salvar" in html
    base = link.removesuffix("/chegou")
    barreira = Barrier(2)

    def decidir(tela):
        barreira.wait(timeout=10)
        if tela:
            return web.post(base + "/triar", json={"id": pub, **dados})
        return web.post(rota, json={**dados, "simular": False}, headers=token)

    with ThreadPoolExecutor(2) as pool:
        resultados = list(pool.map(decidir, [True, False]))
    assert sorted(x.status_code for x in resultados) == [200, 409]
    assert not fila(web, esc)
    (prazo,) = prazos(esc)
    atual = web.get("/v1/notas/" + pub, headers=token).json()
    assert prazo["id"] in str(atual["citada_por"])
    for versao in (item["versao"], atual["versao"]):
        assert (
            web.post(rota, json={**pedido(versao), "simular": False}, headers=token).status_code
            == 409
        )
    assert len(prazos(esc)) == 1


def test_sigilo_leitura_e_agente_apenas_sugere(esc, web):
    _, _, proc = esc.caso_completo(sigiloso=True)
    sigilo = chegou.registrar_publicacao(
        esc.banco,
        esc.bruno,
        {"teor": "Vista restrita", "data": str(chegou.hoje()), "processo": proc["id"]},
    )["id"]
    assert not fila(web, esc, "carla")
    assert (
        web.post(
            "/v1/triagem/" + sigilo, json=pedido(1), headers=auth(esc.tokens["carla"])
        ).status_code
        == 404
    )
    ia(esc, triagem=True)
    pub = publicar(esc, None, "Vista dos autos ao autor.")
    (item,) = fila(web, esc, "robo")
    assert item["id"] == pub
    dados = {**pedido(item["versao"]), "simular": False}
    rota = "/v1/triagem/" + pub
    leitura = pessoas.criar_token(esc.banco, esc.ana.pessoa_id, "leitura")
    assert web.post(rota, json=dados, headers=auth(leitura)).status_code == 403
    r = web.post(rota, json=dados, headers=auth(esc.tokens["robo"]))
    assert r.json()["somente_proposta"] and not fila(web, esc, "robo")
    assert not prazos(esc)
    assert caderno.ler(esc.banco, esc.ana, pub)["campos"]["destino"] == "nova"
    assert web.post(rota, json=dados, headers=auth(esc.tokens["ana"])).status_code == 409


async def test_mcp_retomada_e_lote_com_uma_versao_antiga(esc):
    _, _, proc = esc.caso_completo()
    a, b = [publicar(esc, proc, "Só ciência " + x) for x in ("um", "dois")]
    with db.leitura(esc.banco) as con:
        versoes = {x["id"]: x["versao"] for x in chegou.pendentes(con, esc.dora)}
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["dora"]) as cliente:
            lista = texto(await cliente.call_tool("triar", {}))
            assert f"`{a}` v{versoes[a]}" in lista
            dados = {"id": a, "destino": "ciencia", "motivo": "Já conferi", "versao": versoes[a]}
            assert "Simulação" in texto(
                await cliente.call_tool("triar", {**dados, "simular": True})
            )
            await cliente.call_tool("triar", dados)
        async with Client(url, auth=esc.tokens["ana"]) as cliente:
            with pytest.raises(ToolError, match="mudou"):
                await cliente.call_tool("triar", dados)
            lote = texto(
                await cliente.call_tool(
                    "triar", {"id": [a, b], "versoes": versoes, "destino": "ciencia"}
                )
            )
            assert "mudou" in lote
    assert caderno.ler(esc.banco, esc.ana, b)["campos"]["destino"] == "ciencia_sem_providencia"
