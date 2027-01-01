"""Piloto do escritório: uma entrada por ato e evidências de cada caminho."""

import pytest
from fastapi.testclient import TestClient
from test_diario import HOJE, NOSSO, item, oab
from test_radar import NOME, REU, cliente

from prumo import caderno, captura, chegou, coletor, db, diario, estacao, markdown
from prumo.config import Config
from prumo.main import criar_app


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", HOJE.isoformat())


def test_seis_ocorrencias_tres_atos_e_reenvio(esc):
    oab(esc, esc.bruno, "RN 2002")
    oab(esc, esc.carla, "RN 3003")
    cliente(esc)
    a = item(100, "Primeira publicação para a defesa.", destinatarios=REU)
    b = item(
        101,
        "Publicação encontrada pelo nome.",
        destinatarioadvogados=[{"advogado": {"nome": "CÁRLA   DIAS"}}],
    )
    c = item(102, "Ato posterior do mesmo processo.", data_disponibilizacao="2026-03-12")
    with db.leitura(esc.banco) as con:
        filtro = coletor.Peneira(captura.procura(con, "TJRN"))
        assert filtro.serve(b)
        assert filtro.serve(item(99, "Vista a Bruno Costa.", oabs=[]))
        assert not filtro.serve(item(98, "Vista a Bruno Costas.", oabs=[]))
        assert diario.consultar_cobertura(con, esc.ana, "TJRN")["nomes_nos_cadernos"] == [
            "Bruno Costa",
            "Carla Dias",
        ]
    for _ in range(2):
        for numero, itens in [("RN 2002", [a, c]), ("RN 3003", [a])]:
            captura.receber(
                esc.banco, esc.dora, numero, "2026-03-10", "2026-03-12", itens, len(itens)
            )
        captura.receber(
            esc.banco, esc.dora, de="2026-03-10", ate="2026-03-12", nome=NOME, itens=[a], total=1
        )
        captura.receber_caderno(esc.banco, esc.dora, "TJRN", "2026-03-11", [a, b], tribunais="TJRN")
        tela = estacao.ler(esc.banco, esc.ana, "TJRN")
        pubs = [n for n in tela["itens"] if n["tipo"] == "publicacao"]
        assert len(pubs) == 3
        assert sum(len(n["origens_djen"]) for n in pubs) == 6
    primeira = next(n for n in pubs if len(n["origens_djen"]) == 4)
    nota = caderno.ler(esc.banco, esc.ana, primeira["id"])
    assert nota["origens_djen"] == primeira["origens_djen"]
    assert {o["via"] for o in nota["origens_djen"]} == {
        "OAB RN 2002",
        "OAB RN 3003",
        "Radar de cliente",
        "Caderno TJRN · OAB RN 2002",
    }
    assert "DJEN 100 · Radar de cliente" in markdown.nota(nota)
    with TestClient(criar_app(Config(banco=esc.banco, _env_file=None))) as client:
        r = client.get(
            "/v1/notas/" + nota["id"], headers={"Authorization": "Bearer " + esc.tokens["ana"]}
        )
        assert r.json()["origens_djen"] == nota["origens_djen"]


def test_alteracao_do_mesmo_codigo_pede_conferencia_uma_vez(esc):
    r = {"novas": 0, "repetidas": 0}
    for texto in (
        "Manifestação em quinze dias.",
        "Manifestação em cinco dias.",
        "Manifestação em cinco dias.",
    ):
        diario.guardar(esc.banco, esc.dora, [(item(44, texto), "OAB RN 2002")], r)
    assert (r["novas"], r["conferir"], r["repetidas"]) == (1, 1, 1)
    with db.leitura(esc.banco) as con:
        pendentes = chegou.pendentes(con, esc.dora)
    assert len(pendentes) == 2
    assert any("DJEN 44 mudou" in x["texto"] and "cinco" in x["texto"] for x in pendentes)
    assert any("quinze" in x["texto"] for x in pendentes)


def test_radar_traz_publicacao_da_carteira_e_preserva_sigilo(esc):
    cliente(esc)
    esc.caso_completo(sigiloso=True)
    a = item(77, numero=NOSSO, destinatarios=REU, oabs=[])
    r = captura.receber(
        esc.banco, esc.ana, de="2026-03-10", ate="2026-03-12", nome=NOME, itens=[a], total=1
    )
    assert r["novas"] == 1
    assert any(n.get("origens_djen") for n in estacao.ler(esc.banco, esc.ana)["itens"])
    assert not any(n.get("origens_djen") for n in estacao.ler(esc.banco, esc.carla)["itens"])


def test_caderno_pelo_servidor_so_nome_e_alerta_sem_caderno(esc):
    from test_diario import Falso, zipado

    oab(esc, esc.bruno, "RN 2002")
    a = item(10, "Intime-se BRÚNO COSTA.", oabs=[])
    falso = Falso(cadernos={("TJRN", "2026-03-11"): zipado([a])})
    r = diario.coletar(esc.banco, falso.cnj(), tribunais="TJRN")
    assert r["novas"] == 1
    d = estacao.ler(esc.banco, esc.ana, "nenhum")
    assert d["supervisao"]["cobertura"]["nomes_nos_cadernos"] == []
    pub = next(n for n in d["itens"] if n["tipo"] == "publicacao")
    assert pub["origens_djen"][0]["via"] == "Caderno TJRN · nome no texto · Bruno Costa"
