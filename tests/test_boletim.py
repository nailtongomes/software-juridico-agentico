"""O boletim do dia seguinte: o que entrou e o que saiu, por pessoa (R-397 a R-400)."""

import re
from datetime import date, timedelta
from html import unescape

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from prumo import (
    agenda,
    boletim,
    caderno,
    conexao,
    correio,
    db,
    markdown,
    meu_painel,
    relatorios,
    views,
)
from prumo.config import Config
from prumo.erros import Invalido
from prumo.main import criar_app
from prumo.relogio import hoje, registrando_em

SEXTA, SEGUNDA = date(2027, 1, 22), date(2027, 1, 25)


@pytest.fixture(autouse=True)
def segunda(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", SEGUNDA.isoformat())


@pytest.fixture
def sexta():
    """O que se faz dentro do teste sai com a data de sexta; a leitura é na segunda."""
    with registrando_em(SEXTA):
        yield


def do_dia(esc: Escritorio, quem) -> dict | None:
    with db.leitura(esc.banco) as con:
        return boletim.do_dia(con, quem)


def itens(d: dict | None) -> list[tuple[str, str, str]]:
    eu = (d or {}).get("eu")
    return [(i["movimento"], i["o_que"], i["por"]) for i in eu["itens"]] if eu else []


def marcar(esc, quem, dono, o_que="Reunião com o perito", **mais) -> dict:
    campos = {"o_que": o_que, "quando": "2027-01-28T10:00", "dono": dono.pessoa_id, **mais}
    return caderno.registrar(esc.banco, quem, "compromisso", campos)


def tarefa(esc, quem, faz, o_que="Separar documentos", **mais) -> dict:
    campos = {"o_que": o_que, "quem": faz.pessoa_id, "ate_quando": "2027-01-29", **mais}
    return caderno.registrar(esc.banco, quem, "tarefa", campos)


def test_o_que_a_controladoria_e_a_ia_cadastraram_para_mim(esc, sexta):
    marcar(esc, esc.dora, esc.bruno)
    tarefa(esc, esc.robo, esc.bruno, "Revisar a minuta")
    _, caso, _ = esc.caso_completo(esc.carla, participantes=[esc.bruno.pessoa_id])
    d = do_dia(esc, esc.bruno)
    ditos = itens(d)
    assert any("Reunião com o perito" in o and "Dora Melo" in por for _, o, por in ditos)
    assert any("Revisar a minuta" in o and "Agente do Escritório" in por for _, o, por in ditos)
    assert any(o.startswith("Caso") for _, o, _ in ditos)  # incluído como participante
    papel = next(i["papel"] for i in d["eu"]["itens"] if i["o_que"].startswith("Caso"))
    assert "participa" in papel and {m for m, _, _ in ditos} == {"Entrou"}


def test_sem_atividade_nao_ha_boletim(esc):
    assert do_dia(esc, esc.ana) is None
    assert conexao.onde_estamos(esc.banco, esc.ana)["boletim"] is None
    texto = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.ana), "Lima")
    assert "Boletim" not in texto


def test_na_segunda_vem_de_sexta_ate_domingo(esc):
    with registrando_em(SEXTA):
        marcar(esc, esc.dora, esc.bruno, "De sexta")
    with registrando_em(SEXTA + timedelta(days=2)):
        marcar(esc, esc.dora, esc.bruno, "De domingo", quando="2027-01-28T15:00")
    with registrando_em(SEXTA - timedelta(days=1)):
        marcar(esc, esc.dora, esc.bruno, "De quinta", quando="2027-01-28T17:00")
    ditos = str(itens(do_dia(esc, esc.bruno)))
    assert "De sexta" in ditos and "De domingo" in ditos and "De quinta" not in ditos


def test_quem_passou_ve_sair_e_quem_recebeu_ve_entrar(esc):
    with registrando_em(SEXTA - timedelta(days=7)):
        t = tarefa(esc, esc.bruno, esc.bruno)
    with registrando_em(SEXTA):
        nota = dict.fromkeys(("quadro", "pendencias", "riscos", "proximos_passos"), "Nada.")
        p = conexao.passar(esc.banco, esc.bruno, t["id"], "Carla", **nota)
        conexao.passar(esc.banco, esc.bruno, confirmar=p["id"])
    assert [m for m, _, _ in itens(do_dia(esc, esc.bruno))] == ["Saiu"]
    assert [m for m, _, _ in itens(do_dia(esc, esc.carla))] == ["Entrou"]


def test_data_que_mudou_aparece_com_a_antiga_e_a_nova(esc):
    with registrando_em(SEXTA - timedelta(days=7)):
        c = marcar(esc, esc.bruno, esc.bruno)
    with registrando_em(SEXTA):
        agenda.mover(esc.banco, esc.eva, c["id"], "2027-01-29T11:00")
    [i] = do_dia(esc, esc.bruno)["eu"]["itens"]
    assert i["movimento"] == "Mudou a data" and "28/01/2027" in i["detalhe"]
    assert "29/01/2027" in i["detalhe"] and "Eva Rocha" in i["por"]


def test_feito_e_saida(esc):
    with registrando_em(SEXTA - timedelta(days=7)):
        t = tarefa(esc, esc.bruno, esc.bruno)
    with registrando_em(SEXTA):
        caderno.atualizar(esc.banco, esc.bruno, t["id"], 1, {"situacao": "feito"})
    [i] = do_dia(esc, esc.bruno)["eu"]["itens"]
    assert i["movimento"] == "Saiu" and "feita" in i["detalhe"]


def test_sigiloso_entra_so_como_numero_para_quem_nao_ve(esc, sexta):
    _, caso, _ = esc.caso_completo(esc.bruno, sigiloso=True)
    tarefa(esc, esc.bruno, esc.bruno, "Ouvir a vítima", caso=caso["id"])
    d = do_dia(esc, esc.eva)  # a secretaria não vê o caso
    assert "vítima" not in str(d) and "FIES" not in str(d) and "sigilos" not in str(d).lower()
    bruno = next(p for p in d["equipe"] if p["nome"] == esc.bruno.nome)
    assert bruno["dito"] == "entraram 2"
    r = relatorios.montar(esc.banco, esc.eva, {"tipo": "boletim", "de": SEXTA.isoformat()})
    assert "vítima" not in str(r) and "vítima" not in markdown.relatorio(r, "")
    assert "2 itens que só vê quem é do caso" in markdown.relatorio(r, "")
    assert "vítima".encode() not in relatorios.planilha(r)
    # quem é do caso vê o item
    assert "Ouvir a vítima" in str(itens(do_dia(esc, esc.bruno)))


def test_nota_privada_nao_conta_nem_como_numero(esc, sexta):
    campos = {"o_que": "Consulta médica", "quem": esc.bruno.pessoa_id}
    caderno.registrar(esc.banco, esc.bruno, "tarefa", campos, visibilidade="privado")
    assert do_dia(esc, esc.ana) is None
    assert "Consulta médica" in str(itens(do_dia(esc, esc.bruno)))


def test_ia_que_trabalha_sozinha_nao_recebe(esc, sexta):
    marcar(esc, esc.dora, esc.bruno)
    assert do_dia(esc, esc.robo) is None


def test_periodo_do_relatorio_e_planilha(esc, sexta):
    marcar(esc, esc.dora, esc.bruno)
    r = relatorios.montar(esc.banco, esc.ana, {"tipo": "boletim", "de": SEXTA.isoformat()})
    dito = markdown.relatorio(r, "https://x/rel")
    assert "Bruno Costa" in dito and "registrou: Dora Melo" in dito
    csv = relatorios.planilha(r).decode("utf-8-sig")
    assert "Quem registrou" in csv and "Reunião com o perito" in csv
    longe = (SEXTA - timedelta(days=60)).isoformat()
    with pytest.raises(Invalido, match="31 dias"):
        relatorios.montar(esc.banco, esc.ana, {"tipo": "boletim", "de": longe})


def test_abertura_painel_pagina_e_email(esc, sexta):
    _, caso, _ = esc.caso_completo(esc.bruno)
    marcar(esc, esc.dora, esc.bruno, "Audiência do João da Silva", caso=caso["id"])
    d = conexao.onde_estamos(esc.banco, esc.bruno)
    texto = markdown.onde_estamos(d, "Lima")
    assert "## Boletim de sexta" in texto and "Audiência do João" in texto
    assert "boletim" in [b["chave"] for b in meu_painel.ver(esc.banco, esc.bruno)["blocos"]]
    cfg = Config(banco=esc.banco, escritorio="Lima", _env_file=None)
    with TestClient(criar_app(cfg)) as site:
        caixa = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
        pagina = site.get(caixa).text
        link = re.search(r'href="([^"]*relatorio[^"]*boletim[^"]*)"', pagina)[1]
        assert "Boletim de sexta" in pagina and "Para você: entr" in pagina
        r = site.get(unescape(link))
        assert r.status_code == 200 and "Registrou: Dora Melo" in r.text and "Entrou" in r.text
    # por e-mail não vai nome de cliente nem de caso (R-211)
    with db.leitura(esc.banco) as con:
        _, corpo = correio.escrever_resumo(con, cfg, d, "https://x/caixa/1")
    assert "BOLETIM DE SEXTA" in corpo and "Dora Melo" in corpo
    assert "João" not in corpo and "FIES" not in corpo


def test_muitas_iguais_viram_uma_linha_mas_prazo_nunca(esc, sexta):
    for n in range(14):
        tarefa(esc, esc.dora, esc.bruno, f"Conferir a pasta {n}")
    _, _, processo = esc.caso_completo(esc.bruno)
    for n in range(12):
        campos = {"descricao": f"Prazo {n}", "processo": processo["id"]}
        campos |= {"responsavel": esc.bruno.pessoa_id, "data_fatal": "2027-02-10"}
        caderno.registrar(esc.banco, esc.dora, "prazo", campos)
    meus = do_dia(esc, esc.bruno)["eu"]
    ditos = [i["o_que"] for i in meus["itens"]]
    assert sum(o.startswith("Prazo") for o in ditos) == 12
    assert sum("Conferir a pasta" in o for o in ditos) == 0 and any("14" in o for o in ditos)


def test_hoje_nao_entra_no_boletim_de_hoje(esc):
    marcar(esc, esc.dora, esc.bruno)
    assert hoje() == SEGUNDA and do_dia(esc, esc.bruno) is None
