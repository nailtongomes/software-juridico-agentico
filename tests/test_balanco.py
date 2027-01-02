"""Fechamento da equipe, declaração curta e limites de acesso."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from test_esteira import publicar
from test_mcp import servir, texto
from test_permissoes_canais import auth
from test_trabalho import prazo_de

from prumo import balanco, caderno, db, estacao, fechamento, trabalho
from prumo.config import Config
from prumo.erros import SemPermissao
from prumo.main import criar_app


def test_cumprir_com_uma_frase_e_corrigir(esc):
    _, p = prazo_de(esc)
    id = p["id"]
    dados = {"versao": 1, "mensagem": "Protocolei no PJe."}
    with TestClient(criar_app(Config(banco=esc.banco, _env_file=None))) as api:
        rota = "/v1/prazos/" + id + "/cumprir"
        for quem in ("carla", "robo"):
            assert api.post(rota, json=dados, headers=auth(esc.tokens[quem])).status_code in (
                403,
                404,
            )
        api.headers.update(auth(esc.tokens["bruno"]))
        assert api.post(rota, json={**dados, "versao": 99}).status_code == 409
        assert not api.post(rota, json={**dados, "mensagem": "   "}).is_success
        r = api.post(rota, json=dados).json()
        assert r["situacao"] == "cumprido" and "abrir" not in r
        assert api.post(rota, json=dados).json()["id"] == r["id"]
        assert api.get("/v1/fechamento").status_code == 403
        api.headers.update(auth(esc.tokens["ana"]))
        assert api.get("/v1/fechamento").json()["grupos"]["sem_evidencia"]["total"] == 0
    (d,) = trabalho.ficha(esc.banco, esc.bruno, id)["entregas"]
    assert d["mensagem"] == dados["mensagem"] and not d["word"] and not d["link"]
    trabalho.conferir(esc.banco, esc.dora, d["id"], False, "Erro")
    assert caderno.ler(esc.banco, esc.bruno, id)["campos"]["situacao"] != "cumprido"
    assert (
        fechamento.responder(esc.banco, esc.bruno, id, "feito", "Protocolei.")["situacao"]
        == "cumprido"
    )


async def test_balanco_respeita_sigilo_e_mostra_estoque(esc):
    _, _, proc = esc.caso_completo()
    pub = publicar(esc, proc)
    _, p = prazo_de(esc, dias=0)
    _, privado = prazo_de(esc, dias=0, sigiloso=True, quem=esc.bruno)
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ativo=0 WHERE id=?", (esc.bruno.pessoa_id,))
    b = balanco.consultar(esc.banco, esc.dora)
    assert privado["id"] not in str(b)
    assert b["grupos"]["vencendo"]["total"] == 1
    assert b["grupos"]["sem_responsavel"]["itens"][0]["id"] == p["id"]
    assert b == estacao.ler(esc.banco, esc.dora)["supervisao"]["balanco"]
    with pytest.raises(SemPermissao):
        balanco.consultar(esc.banco, esc.robo)
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["dora"]) as mcp:
            r = texto(await mcp.call_tool("agenda", {"pessoa": "fechamento"}))
            assert pub in r and p["id"] in r and privado["id"] not in r


def test_sem_caixas_nativas():
    raiz = Path(__file__).parents[1] / "src" / "prumo"
    for arq in [*raiz.glob("estatico/*.js"), *raiz.glob("telas/*.html")]:
        assert not re.search(r"\b(?:alert|confirm|prompt)\s*\(", arq.read_text()), arq.name


async def test_mcp_exige_intencao_e_mostra_evidencia_faltante(esc):
    _, p = prazo_de(esc)
    id = p["id"]
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as mcp:
            dados = {"id": id, "texto": "Protocolei no PJe."}
            await mcp.call_tool("entregar", dados)
            assert caderno.ler(esc.banco, esc.ana, id)["campos"]["situacao"] != "cumprido"
            await mcp.call_tool("entregar", {**dados, "comprovante": True})
    assert caderno.ler(esc.banco, esc.ana, id)["campos"]["situacao"] == "cumprido"
    (doc,) = trabalho.ficha(esc.banco, esc.ana, id)["entregas"]
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET arquivada=1 WHERE id=?", (doc["id"],))
    grupo = balanco.consultar(esc.banco, esc.ana)["grupos"]["sem_evidencia"]
    assert grupo["total"] == 1 and grupo["itens"][0]["id"] == id


def test_fechamento_separa_recibo_declaracao_e_perda(esc):
    _, a = prazo_de(esc)
    _, b = prazo_de(esc)
    _, c = prazo_de(esc)
    trabalho.entregar(esc.banco, esc.bruno, a["id"], comprovante=True, texto="Protocolei.")
    recibo = {"link": "https://example.com/recibo"}
    trabalho.entregar(esc.banco, esc.bruno, b["id"], comprovante=True, **recibo)
    dito = trabalho.encerrar_prazo(esc.banco, esc.bruno, c["id"], "perdido", "")["mensagem"]
    assert "foram avisados" in dito
    grupos = balanco.consultar(esc.banco, esc.ana)["grupos"]
    ids = {k: [x["id"] for x in g["itens"]] for k, g in grupos.items()}
    assert ids["declarados"] == [a["id"]] and ids["com_recibo"] == [b["id"]]
    assert ids["perdidos"] == [c["id"]] and not ids["sem_evidencia"] and not ids["vencendo"]


def test_quem_trabalha_so_nao_ouve_que_outros_foram_avisados(tmp_path):
    from prumo import modelo

    banco = tmp_path / "solo.db"
    eu = modelo.popular(banco, solo=True)["nailton"]
    prazo = next(x["id"] for x in estacao.ler(banco, eu)["itens"] if x["tipo"] == "prazo")
    dito = trabalho.encerrar_prazo(banco, eu, prazo, "perdido", "")["mensagem"]
    assert "avisados" not in dito and "fechamento de hoje" in dito
