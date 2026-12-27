"""O que dá para pedir: uma ideia por semana, a lista na tela e na wiki (R-363 a R-365)."""

from datetime import date

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from temis import caderno, conexao, copia, db, ideias, limites, markdown, painel, views, wiki
from temis.acesso import Ator
from temis.config import Config
from temis.main import criar_app

SEGUNDA, TERCA = date(2026, 3, 9), date(2026, 3, 10)


def no_dia(monkeypatch, dia: date) -> None:
    monkeypatch.setattr(ideias, "hoje", lambda: dia)


def da_semana(esc: Escritorio, quem: Ator):
    with db.leitura(esc.banco) as con:
        return ideias.da_semana(con, quem)


def test_toda_ideia_tem_pagina_e_e_uma_frase_so():
    assert len({x.id for x in ideias.IDEIAS}) == len(ideias.IDEIAS)
    for x in ideias.IDEIAS:
        assert x.pagina in {*wiki.ASSUNTOS, *wiki.receitas()} and set(x.papeis) <= set(ideias.TODOS)
        assert len(x.frase) < 80 and len(x.ganho) < 100 and x.ganho.endswith(".")
        assert '"' not in x.frase
    for papel in ideias.TODOS:
        assert len(ideias.do_papel(papel)) >= 4


def test_muda_toda_semana_e_nao_sugere_o_que_ja_se_faz(esc: Escritorio, monkeypatch):
    esc.caso_completo()
    vistas = []
    for semana in range(20):
        no_dia(monkeypatch, date.fromordinal(SEGUNDA.toordinal() + 7 * semana))
        vistas.append(da_semana(esc, esc.ana)["id"])
    assert all(a != b for a, b in zip(vistas, vistas[1:], strict=False))
    assert {"outro-sistema", "modelo", "radar", "noticia"} <= set(vistas)
    no_dia(monkeypatch, SEGUNDA)
    assert da_semana(esc, esc.ana) == da_semana(esc, esc.ana)

    # guardou um modelo: a sugestão some
    campos = {"titulo": "Contestação", "categoria": "modelo"}
    caderno.registrar(esc.banco, esc.ana, "conhecimento", campos, corpo_md="Texto.")
    for semana in range(20):
        no_dia(monkeypatch, date.fromordinal(SEGUNDA.toordinal() + 7 * semana))
        assert da_semana(esc, esc.ana)["id"] != "modelo"


@pytest.mark.parametrize("quem", ["ana", "bruno", "dora", "eva", "caio"])
def test_cada_papel_tem_a_sua_mesmo_no_escritorio_vazio(esc: Escritorio, quem, monkeypatch):
    no_dia(monkeypatch, SEGUNDA)
    ator = getattr(esc, quem)
    x = da_semana(esc, ator)
    assert x and ator.papel in x["papeis"]


def test_na_conversa_so_em_dois_dias_e_nunca_durante_a_montagem(esc: Escritorio, monkeypatch):
    def conversa(quem: Ator) -> str:
        return markdown.onde_estamos(conexao.onde_estamos(esc.banco, quem), "Lima")

    no_dia(monkeypatch, SEGUNDA)
    assert "Uma ideia para oferecer" not in conversa(esc.ana)  # ainda montando o escritório
    conexao.registrar(esc.banco, esc.bruno, "ferramenta", campos={"nome": "Drive"})
    assert "Uma ideia para oferecer" in conversa(esc.bruno)
    no_dia(monkeypatch, TERCA)
    assert "Uma ideia para oferecer" not in conversa(esc.bruno)
    assert conexao.onde_estamos(esc.banco, esc.robo)["ideia"] is None


def test_a_tela_e_a_wiki_dizem_o_mesmo(esc: Escritorio):
    web = TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1")))
    for quem in (esc.ana, esc.bruno, esc.eva):
        caixa = views.gerar(esc.banco, quem, "caixa")["caminho"]
        tela = web.get(caixa.replace("/caixa", "/ideias")).text
        pagina = markdown.pagina(wiki.ler(esc.banco, quem, "ajuda"))
        for x in ideias.IDEIAS:
            assert (x.frase in tela) == (x.frase in pagina) == (quem.papel in x.papeis)
        assert "{ideias}" not in pagina
    conexao.registrar(esc.banco, esc.bruno, "ferramenta", campos={"nome": "Drive"})
    caixa = web.get(views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]).text
    assert "Você pode pedir à sua IA" in caixa and "/ideias" in caixa


def test_falha_do_servidor_nao_vira_tarefa_do_advogado(esc: Escritorio, monkeypatch):
    """Quem usa um Têmis hospedado por outra pessoa não tem o que fazer com ela (R-365)."""
    monkeypatch.setattr(copia, "alertas", lambda con: ["Avise quem cuida do servidor."])
    monkeypatch.setattr(copia, "alerta_fora", lambda con: ["só neste servidor"])

    def ditos() -> list[str]:
        with db.leitura(esc.banco) as con:
            return painel.alertas(con, esc.ana)

    with db.transacao(esc.banco) as con:
        con.execute(
            "INSERT INTO aviso_fora (chave, erro, avisado_em) "
            "VALUES ('_canal', 'recusou', '2026-03-02')"
        )
    assert "TEMIS_AVISO_URL" in " ".join(ditos())
    assert {"Avise quem cuida do servidor.", "só neste servidor"} <= set(ditos())
    limites.definir(esc.banco, "teste")
    dito = " ".join(ditos())
    assert "TEMIS_" not in dito
    assert "já vê este aviso" in dito and "Avise quem" not in dito and "só neste" not in dito
