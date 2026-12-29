"""O que se lê da produção: números, e nada de ninguém (R-471 a R-473)."""

import json
import re

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_esteira import prazos, publicar
from test_mcp import servir

from prumo import chegou, cli, conferencia, db, falhas, medidas, mestre, producao, trabalho
from prumo.config import Config
from prumo.main import criar_app


@pytest.fixture
def cfg(esc: Escritorio, tmp_path, monkeypatch) -> Config:
    monkeypatch.setattr(medidas, "_onde_guardar", [])
    return Config(banco=esc.banco, mestre=tmp_path / "mestre.db", _env_file=None)


def movimento(esc: Escritorio) -> None:
    """Uma publicação cadastrada e validada, e outra desfeita."""
    _, _, processo = esc.caso_completo(polo="ativo")
    pubs = [publicar(esc, processo), publicar(esc, processo, "SENTENÇA. Julgo procedente.")]
    chegou.validar(esc.banco, esc.dora, pubs, "prazo")
    um, outro = prazos(esc)
    trabalho.conferir(esc.banco, esc.ana, um["id"], certo=True)
    trabalho.conferir(esc.banco, esc.ana, outro["id"], certo=False, motivo="O prazo é da parte.")
    publicar(esc, None, "Processo 0800999-10.2026.8.20.5001\nIntime-se João das Neves.")


def test_nada_de_ninguem_sai_nos_numeros(esc: Escritorio, cfg):
    movimento(esc)
    d = producao.de_todos(cfg)
    dito = producao.como_texto(d)
    with db.leitura(esc.banco) as con:
        for x in con.execute("SELECT nome, email, oab, id FROM pessoa"):
            assert not [v for v in x if v and v in dito]
            assert x["nome"].split()[0] not in dito
        for x in con.execute("SELECT id, titulo FROM nota WHERE tipo IN ('caso', 'cliente')"):
            assert x["id"] not in dito and x["titulo"] not in dito
    assert not re.search(r"\d{7}-\d{2}|OAB|Neves|da parte\.", dito)
    [e] = d["escritorios"]
    assert e["n"] == 1 and e["medidas"]["monte"] == {"com_voce": 1, "duvida": 1}
    assert e["medidas"]["dúvida"] == {"sentença ou acórdão": 1}
    assert e["medidas"]["destino"] == {"prazo, pela IA": 2}
    assert set(e["medidas"]["minutos até"]) == {"validar a data", "tirar o prazo da agenda"}
    assert e["publicacoes"]["sem_destino"]["todas"] == 2  # a desfeita e a que ninguém tratou
    assert e["primeira_vez_em_minutos"]["pos_prazo_na_agenda"] == 0
    assert e["primeira_vez_em_minutos"]["ligou_a_ia"] is None


def test_o_motivo_da_duvida_so_sai_por_um_nome_nosso():
    assert medidas.duvida("voltou para cá: a cliente Maria é a outra parte") == (
        "voltou: a data não servia"
    )
    assert medidas.duvida("Cláusula do João: veja se pede algo de nós") == "não sei se pede algo"
    assert medidas.duvida("segredo da Maria") == "outro motivo"


def test_so_a_chave_das_medidas_abre_e_ela_nao_abre_o_resto(esc: Escritorio, cfg, capsys):
    app = TestClient(criar_app(cfg))
    assert app.get("/medidas").status_code == 404
    do_mestre = mestre.nova_chave(cfg.mestre)
    chave = mestre.nova_chave(cfg.mestre, True, mestre.DAS_MEDIDAS)

    def ler(k):
        return app.get("/medidas?dias=7", headers={"Authorization": f"Bearer {k}"})

    assert ler(chave).json()["dias"] == 7 and ler(chave).headers["cache-control"] == "no-store"
    assert ler(do_mestre).status_code == 404 and app.get(f"/mestre/{chave}").status_code == 404
    nova = mestre.nova_chave(cfg.mestre, True, mestre.DAS_MEDIDAS)
    assert ler(chave).status_code == 404 and ler(nova).status_code == 200
    mestre.cortar_chaves(cfg.mestre, mestre.DAS_MEDIDAS)
    assert ler(nova).status_code == 404 and app.get(f"/mestre/{do_mestre}").status_code == 200


def test_instalacao_propria_nao_tem_o_endereco(esc: Escritorio):
    app = TestClient(criar_app(Config(banco=esc.banco, _env_file=None)))
    assert app.get("/medidas", headers={"Authorization": "Bearer x"}).status_code == 404


def test_defeito_guarda_o_lugar_e_nunca_a_mensagem(esc: Escritorio, cfg):
    mestre.migrar(cfg.mestre)
    medidas.guardar_defeitos_em(cfg.mestre)
    for _ in range(2):
        try:
            conferencia.dos_escritorios(None)
        except AttributeError as erro:
            falhas.explicar(erro, "GET /api/notas/caso_12ab34cd")
    falhas.explicar(ValueError("o CPF 111.444.777-35 da Maria"), "mcp triar")
    um, outro = producao.de_todos(cfg)["defeitos"]
    assert um["vezes"] == 2 and um["lugar"].startswith("escritorios.py:")
    assert um["pedido"] == "GET /api/notas/…" and len(um["codigo"]) == 6
    assert outro["tipo"] == "ValueError" and "Maria" not in json.dumps([um, outro])


def test_banco_com_defeito_nao_esconde_os_outros(tmp_path, cfg):
    quebrado = tmp_path / "ruim.db"
    quebrado.write_text("isto não é um banco")
    d = producao.de_todos(cfg.model_copy(update={"banco": quebrado}))
    assert "nao_abriu" in d["escritorios"][0]


async def test_o_tempo_de_cada_ferramenta(esc: Escritorio, cfg):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as ia:
            await ia.call_tool("onde_estamos", {})
    tempo = producao.de_todos(cfg)["escritorios"][0]["medidas"]["milissegundos"]["onde_estamos"]
    assert tempo["vezes"] == 1 and 0 < tempo["em_media"] <= tempo["pior"]


def test_comandos(esc: Escritorio, cfg, monkeypatch, capsys):
    monkeypatch.setattr(cli, "config", lambda: cfg)
    assert cli.main(["medidas"]) == 0
    chave = capsys.readouterr().out.split("\n\n")[1]
    mestre.exigir_chave(cfg.mestre, chave, mestre.DAS_MEDIDAS)
    assert cli.main(["medidas", "--ver"]) == 0 and '"escritorios"' in capsys.readouterr().out
    assert cli.main(["medidas", "--cortar"]) == 0 and "Cortadas" in capsys.readouterr().out
