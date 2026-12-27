"""Documentos que o cliente ainda não mandou: lista, cobrança e chegada (#65, R-313 a R-315)."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from prumo import (
    caderno,
    cobrancas,
    conexao,
    contexto,
    db,
    documentos,
    markdown,
    noticias,
    trabalho,
)
from prumo.config import Config
from prumo.erros import EstadoProtegido, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje


@pytest.fixture
def web(esc):
    return TestClient(criar_app(Config(banco=esc.banco)))


def pedir(esc, alvo, pedido="", canal="", quem=None):
    return documentos.link_de_envio(esc.banco, quem or esc.bruno, alvo, pedido, canal=canal)


def pendentes(esc, quem=None):
    with db.leitura(esc.banco) as con:
        return {x["arquivo"]: x for x in cobrancas.pendentes(con, quem or esc.bruno)}


def campos(esc, nota_id):
    return caderno.ler(esc.banco, esc.ana, nota_id)["campos"]


def test_o_link_registra_quem_pediu_quando_e_por_onde(esc):
    _, caso, _ = esc.caso_completo()
    r = pedir(esc, caso["id"], "RG; CTPS\nholerites de maio, junho e julho")
    assert [x["documento"] for x in r["pedidos"]] == [
        "RG",
        "CTPS",
        "holerites de maio, junho e julho",  # vírgula faz parte do nome
    ]
    assert "repita com `canal`" in r["registro"]
    # dizer o canal completa a mesma cobrança: ninguém pediu duas vezes
    pedir(esc, caso["id"], canal="WhatsApp")
    x = pendentes(esc)["RG"]
    assert x["vezes"] == 1
    assert x["ultima"] == {"em": hoje().isoformat(), "por": "Bruno Costa", "canal": "WhatsApp"}
    historico = caderno.ler(esc.banco, esc.bruno, caso["id"])["historico"]
    assert historico[0]["acao"] == "pediu documentos ao cliente"


def test_cobrancas_se_somam_com_o_historico(esc, monkeypatch):
    _, caso, _ = esc.caso_completo()
    pedir(esc, caso["id"], "RG", "WhatsApp")
    depois = (hoje() + timedelta(days=4)).isoformat() + "T12:00:00+00:00"
    monkeypatch.setattr(cobrancas, "agora", lambda: depois)
    r = pedir(esc, caso["id"], canal="telefone", quem=esc.eva)
    assert pendentes(esc)["RG"]["vezes"] == 2
    assert "2 vezes" in r["pedidos"][0]["historico"] and "Eva" in r["pedidos"][0]["historico"]
    dito = markdown.nota(caderno.ler(esc.banco, esc.bruno, r["pedidos"][0]["id"]))
    assert "Bruno Costa (WhatsApp)" in dito and "Eva Rocha (telefone)" in dito


def test_a_lista_sem_cobranca_ligada_ao_prazo(esc):
    _, caso, processo = esc.caso_completo()
    prazo = conexao.registrar(
        esc.banco,
        esc.bruno,
        "prazo",
        campos={
            "descricao": "Contestação",
            "processo": processo["id"],
            "data_fatal": "2031-01-20",
        },
    )
    pedir(esc, prazo["id"], "procuração assinada")
    x = pendentes(esc)["procuração assinada"]
    assert x["prazo"]["titulo"].endswith("Contestação") and x["caso_id"] == caso["id"]
    # quem só anota o que falta ainda não cobrou
    conexao.registrar(
        esc.banco,
        esc.bruno,
        "documento",
        campos={"arquivo": "CNH", "caso": caso["id"], "situacao": "falta"},
    )
    assert pendentes(esc)["CNH"]["vezes"] == 0
    # e o cliente não lê a anotação interna
    assert "CNH" not in str(documentos.pagina(esc.banco, esc.bruno, {"caso": caso["id"]}))
    pedir(esc, caso["id"], canal="e-mail")  # sem dizer quais: cobra tudo o que falta
    assert pendentes(esc)["CNH"]["vezes"] == 1


def test_cobranca_nao_se_escreve_a_mao(esc):
    _, caso, _ = esc.caso_completo()
    r = pedir(esc, caso["id"], "RG")
    d = caderno.ler(esc.banco, esc.bruno, r["pedidos"][0]["id"])
    for mudanca in ({"cobrancas": []}, {"situacao": "conferido"}):
        with pytest.raises(EstadoProtegido):
            caderno.atualizar(esc.banco, esc.bruno, d["id"], d["versao"], mudanca)


def test_cliente_marca_o_que_mandou(esc, web):
    _, caso, _ = esc.caso_completo()
    r = pedir(esc, caso["id"], "RG; CTPS")
    rg, ctps = (x["id"] for x in r["pedidos"])
    assert f'value="{rg}"' in web.get(r["caminho"]).text
    e = web.post(r["caminho"], data={"nome": "João", "o_que": "", "veio": [rg]})
    assert e.status_code == 200 and "Ainda falta: CTPS" in e.text
    assert campos(esc, rg)["situacao"] == "recebido" and campos(esc, rg)["enviado_por"] == "João"
    assert set(pendentes(esc)) == {"CTPS"}
    # quem confere sabe o que veio e o que falta
    [tarefa] = caderno.buscar(esc.banco, esc.bruno, tipo="tarefa")["itens"]
    corpo = caderno.ler(esc.banco, esc.bruno, tarefa["id"])["corpo_md"]
    assert rg in corpo and "Ainda falta: CTPS" in corpo
    # veio ilegível: volta para a lista, com a cobrança que já tinha
    trabalho.conferir(esc.banco, esc.bruno, rg, False, "ilegível")
    assert pendentes(esc)["RG"]["voltou"] and pendentes(esc)["RG"]["vezes"] == 1
    assert "mande de novo" in web.get(r["caminho"]).text
    web.post(r["caminho"], data={"veio": [rg]})
    trabalho.conferir(esc.banco, esc.bruno, rg, True)
    assert campos(esc, rg)["situacao"] == "conferido"
    r = trabalho.conferir(esc.banco, esc.bruno, ctps, False, "trouxe a de outra pessoa")
    assert r["situacao"] == campos(esc, ctps)["situacao"] == "falta"  # veio por fora (R-339)


def test_o_id_de_outro_caso_nao_entra_pela_pagina(esc, web):
    _, caso, _ = esc.caso_completo()
    _, outro, _ = esc.caso_completo()
    alheio = pedir(esc, outro["id"], "Laudo")["pedidos"][0]["id"]
    r = pedir(esc, caso["id"], "RG")
    e = web.post(r["caminho"], data={"nome": "João", "o_que": "", "veio": [alheio]})
    assert e.status_code == 422
    assert campos(esc, alheio)["situacao"] == "falta"


def test_nao_precisa_mais(esc):
    _, caso, _ = esc.caso_completo()
    i = pedir(esc, caso["id"], "RG")["pedidos"][0]["id"]
    trabalho.encerrar(esc.banco, esc.bruno, i, "dispensado", "já temos nos autos")
    assert not pendentes(esc)
    trabalho.encerrar(esc.banco, esc.bruno, i, "reaberto")
    assert set(pendentes(esc)) == {"RG"}


def test_lembra_quem_cuida_depois_de_uns_dias(esc, monkeypatch):
    _, caso, _ = esc.caso_completo()
    antes = (hoje() - timedelta(days=6)).isoformat() + "T12:00:00+00:00"
    monkeypatch.setattr(cobrancas, "agora", lambda: antes)
    pedir(esc, caso["id"], "RG", "WhatsApp")
    monkeypatch.undo()
    alertas = conexao.onde_estamos(esc.banco, esc.bruno)["alertas"]
    assert any("RG" in x or "documento" in x for x in alertas), alertas
    assert not any("RG" in x for x in conexao.onde_estamos(esc.banco, esc.carla)["alertas"])


def test_pagina_de_noticias_diz_o_que_falta(esc, web):
    cliente, caso, _ = esc.caso_completo()
    pedir(esc, caso["id"], "RG")
    link = noticias.link_do_cliente(esc.banco, esc.eva, cliente["id"], "http://x")["link"]
    html = web.get(link.removeprefix("http://x")).text
    assert "O que falta você fazer" in html and "<li>RG</li>" in html


def test_caso_sigiloso_nao_vaza(esc):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    pedir(esc, caso["id"], "RG")
    assert not pendentes(esc, esc.dora) and not pendentes(esc, esc.eva)
    with pytest.raises(SemPermissao):
        _, aberto, _ = esc.caso_completo()
        pedir(esc, aberto["id"], "RG", quem=esc.caio)


def test_o_contexto_mostra_os_pendentes(esc):
    _, caso, _ = esc.caso_completo()
    pedir(esc, caso["id"], "RG; CTPS", "WhatsApp")
    dito = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso["id"]))
    assert "Documentos que o cliente ainda não mandou" in dito
    assert "por Bruno Costa (WhatsApp)" in dito
    # para o cliente vai o nome do documento, sem quem cobrou nem quantas vezes
    dito = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso["id"], "cliente"))
    assert "- CTPS" in dito and "WhatsApp" not in dito
