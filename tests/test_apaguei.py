"""Nada se apaga de vez, e a cópia de segurança no computador do escritório (R-385 e R-386)."""

import io
import os
import re
import time
import urllib.error
import zipfile
from dataclasses import replace
from datetime import timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto
from test_receitas import rodar  # noqa: F401

from prumo import (
    acompanhar,
    agentes,
    avisos,
    caderno,
    conexao,
    db,
    escritorio,
    guia,
    levar,
    markdown,
    views,
    voltar,
    wiki,
)
from prumo.config import Config
from prumo.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje


def reg(esc, autor, tipo, /, **campos) -> str:
    return caderno.registrar(esc.banco, autor, tipo, campos)["id"]


@pytest.fixture
def no_ar(esc: Escritorio):
    with servir(esc) as endereco:
        yield endereco


def titulos(esc, quem, tipo) -> set[str]:
    return {x["titulo"] for x in caderno.buscar(esc.banco, quem, tipo=tipo)["itens"]}


def apaguei(esc, quem) -> str:
    return markdown.pagina(wiki.ler(esc.banco, quem, "apaguei"))


# ---------------------------------------------------------------- tirar da vista e trazer de volta


def test_sai_da_vista_e_volta_inteiro(esc: Escritorio):
    c = reg(esc, esc.bruno, "contato", nome="Perito Jonas", papel="perito", telefone="84 9")
    antes = caderno.ler(esc.banco, esc.bruno, c)["campos"]
    r = caderno.tirar(esc.banco, esc.bruno, c)
    assert "Não foi apagado" in r["mensagem"] and c in r["mensagem"]
    assert "Perito Jonas" not in titulos(esc, esc.bruno, "contato")
    assert f"`{c}`" in apaguei(esc, esc.bruno) and "Bruno Costa" in apaguei(esc, esc.ana)
    assert "voltou" in voltar.itens(esc.banco, esc.bruno, [c])["voltam"][0]["mensagem"]
    assert caderno.ler(esc.banco, esc.bruno, c)["campos"] == antes
    assert f"`{c}`" not in apaguei(esc, esc.bruno)
    # de novo na lista, `desfazer` volta a tratar da última mudança
    with pytest.raises(Invalido, match="Não há o que desfazer"):
        voltar.itens(esc.banco, esc.bruno, [c])


def test_o_que_tem_ligacao_nao_sai(esc: Escritorio):
    cliente, caso, processo = esc.caso_completo()
    for n in (cliente, caso):
        with pytest.raises(Conflito, match="depende"):
            caderno.tirar(esc.banco, esc.bruno, n["id"])
    with pytest.raises(Conflito, match="Revisional FIES"):
        caderno.tirar(esc.banco, esc.ana, cliente["id"])
    # de baixo para cima, sai; e só volta de cima para baixo
    for n in (processo, caso, cliente):
        caderno.tirar(esc.banco, esc.bruno, n["id"])
    with pytest.raises(Conflito, match="Antes, traga"):
        voltar.itens(esc.banco, esc.bruno, [processo["id"]])
    for n in (cliente, caso, processo):
        voltar.itens(esc.banco, esc.bruno, [n["id"]])
    assert caderno.ler(esc.banco, esc.bruno, processo["id"])["campos"]["caso"] == caso["id"]


def test_o_registro_do_que_houve_nao_se_tira(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = reg(
        *(esc, esc.dora, "prazo"),
        descricao="Réplica",
        processo=processo["id"],
        responsavel="Bruno Costa",
        data_fatal=(hoje() + timedelta(days=9)).isoformat(),
    )
    with pytest.raises(Invalido, match="não se tira") as erro:
        caderno.tirar(esc.banco, esc.ana, p)
    assert "`encerrar`" in erro.value.como_texto()
    t = reg(esc, esc.bruno, "tarefa", o_que="Ligar para o perito", quem="Bruno Costa")
    conexao.concluir_tarefa(esc.banco, esc.bruno, t)
    with pytest.raises(Conflito, match="já foi feita"):
        caderno.tirar(esc.banco, esc.bruno, t)


def test_quem_tira_e_quem_criou_ou_quem_controla(esc: Escritorio):
    t = reg(esc, esc.bruno, "tarefa", o_que="Pedir a certidão", quem="Carla Dias")
    with pytest.raises(SemPermissao, match="quem criou"):
        caderno.tirar(esc.banco, esc.carla, t)
    with pytest.raises((SemPermissao, NaoEncontrado)):
        caderno.tirar(esc.banco, esc.robo, t)
    prepara = replace(esc.bruno, escopo="prepara")
    with pytest.raises(SemPermissao):
        caderno.tirar(esc.banco, prepara, t)
    conexao.marcar_visto(esc.banco, esc.carla)
    caderno.tirar(esc.banco, esc.dora, t)
    with db.leitura(esc.banco) as con:  # quem ia fazer fica sabendo, e não a vê sumir calada
        [n] = avisos.novos(con, esc.carla)
    assert "tirou da lista" in n["frase"] and n["titulo"] == "Pedir a certidão"
    voltar.itens(esc.banco, esc.dora, [t])
    with db.leitura(esc.banco) as con:
        assert [n["motivo"] for n in avisos.novos(con, esc.carla)] == ["voltou"]


def test_o_sigilo_vale_tambem_para_o_que_saiu(esc: Escritorio):
    _, caso, processo = esc.caso_completo(quem=esc.ana, sigiloso=True)
    caderno.tirar(esc.banco, esc.ana, processo["id"])
    assert f"`{processo['id']}`" not in apaguei(esc, esc.dora)
    with pytest.raises(NaoEncontrado):
        voltar.itens(esc.banco, esc.dora, [processo["id"]])
    assert caso


def test_ia_em_laco_para_em_vinte(esc: Escritorio, monkeypatch):
    monkeypatch.setattr(caderno, "MAX_TIRAR", 3)
    ids = [reg(esc, esc.bruno, "contato", nome=f"Contato {n}", papel="outro") for n in range(4)]
    for i in ids[:3]:
        caderno.tirar(esc.banco, esc.bruno, i)
    with pytest.raises(Conflito, match="pare e confira"):
        caderno.tirar(esc.banco, esc.bruno, ids[3])


def test_texto_que_encolheu_avisa_e_volta(esc: Escritorio):
    longo = "A tese do escritório sobre o FIES. " * 40
    n = caderno.registrar(esc.banco, esc.bruno, "nota", {"titulo": "FIES"}, corpo_md=longo)
    r = caderno.atualizar(esc.banco, esc.bruno, n["id"], 1, corpo_md="Só o trecho novo.")
    assert any("encolheu" in a and "desfazer" in a for a in r["alertas"])
    voltar.itens(esc.banco, esc.bruno, [n["id"]])
    assert caderno.ler(esc.banco, esc.bruno, n["id"])["corpo_md"] == longo


async def test_pela_conversa(esc: Escritorio, no_ar: str):
    n = reg(esc, esc.bruno, "nota", titulo="Engano")
    async with Client(no_ar, auth=esc.tokens["bruno"]) as ia:
        dito = texto(await ia.call_tool("decidir", {"id": n, "decisao": "descartar"}))
        assert "saiu da vista" in dito
        for palavra in ("apaguei", "excluir", "backup"):
            assert n in texto(await ia.call_tool("tipos", {"tipo": palavra}))
        assert "voltou" in texto(await ia.call_tool("decidir", {"id": n, "decisao": "desfazer"}))
    async with Client(no_ar, auth=esc.tokens["ana"]) as ia:
        dito = texto(await ia.call_tool("importar", {"levar": "Cópia de segurança"}))
        assert "/receitas/copia" in dito and "/agente/" in dito and "sigilosos" in dito
    async with Client(no_ar, auth=esc.tokens["bruno"]) as ia:
        with pytest.raises(Exception, match="sócio"):
            await ia.call_tool("importar", {"levar": "backup"})


# ---------------------------------------------------------------- a cópia no computador


@pytest.fixture
def site(esc: Escritorio) -> TestClient:
    return TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1")))


def pedir(esc) -> str:
    return agentes.copiar_para(esc.banco, esc.ana, "Lima", "http://127.0.0.1")["url"]


def pela_rede(site):
    """`urlopen` da receita, que fala com o Prumo de teste."""

    def abrir(pedido, timeout=0):
        url = pedido if isinstance(pedido, str) else pedido.full_url
        if isinstance(pedido, str):
            r = site.get(url)
        else:
            r = site.post(url, content=pedido.data, headers=dict(pedido.header_items()))
        if r.status_code >= 400:
            raise urllib.error.HTTPError(url, r.status_code, r.text, None, None)
        return io.BytesIO(r.content)

    return abrir


def alertas(esc) -> str:
    with db.leitura(esc.banco) as con:
        return " ".join([*acompanhar.alertas(con), *levar.alertas(con, esc.ana)])


def test_a_copia_se_faz_confere_e_guarda_o_que_apagaram(esc, site, rodar, tmp_path):  # noqa: F811
    esc.caso_completo()
    copia, drive = tmp_path / "Copia", tmp_path / "Meu Drive"
    copia.mkdir()
    (drive / "João").mkdir(parents=True)
    (drive / "João" / "peca.docx").write_text("primeira")
    (copia / "endereco.txt").write_text(pedir(esc) + "\n")

    def agora():
        rodar("copia", str(copia), str(drive), abrir=pela_rede(site))

    agora()
    [zip_] = copia.glob("prumo-*.zip")
    assert "prumo.db" in zipfile.ZipFile(zip_).namelist()
    guardada = copia / "documentos" / "Meu Drive" / "João" / "peca.docx"
    assert guardada.read_text() == "primeira"

    # alguém gravou por cima, e depois excluiu: as duas versões continuam lá
    (drive / "João" / "peca.docx").write_text("estragada")
    os.utime(drive / "João" / "peca.docx", (time.time() + 60,) * 2)
    antes = int(time.time())
    while int(time.time()) == antes:  # o nome da cópia tem os segundos
        pass
    agora()
    (drive / "João" / "peca.docx").unlink()
    agora_ = sorted(p.read_text() for p in guardada.parent.iterdir())
    assert agora_ == ["estragada", "primeira"]
    assert len((copia / "copias.csv").read_text().splitlines()) == 2
    with db.leitura(esc.banco) as con:
        [x] = acompanhar.fontes(con)
        assert x["copia"] and "1 clientes" in x["recado"] and not x["parou"]
        copia_ = next(e for e in escritorio.etapas(con, esc.ana) if e["id"] == "copia")
    assert copia_["pronta"] and "a última" in copia_["detalhe"]


def test_a_copia_pela_tela(esc: Escritorio, site):
    v = views.gerar(esc.banco, esc.ana, "importacao", url_publica="http://127.0.0.1")["url"]
    assert "Cópia de segurança no seu computador" in site.get(v).text
    recado = site.post(f"{v}/copia", json={}).json()["recado"]
    url = re.search(r"http\S+/agente/\S+", recado)[0]
    assert site.get(f"{url}/copia").status_code == 200
    assert "Parar a cópia" in site.get(v).text
    with db.leitura(esc.banco) as con:
        [x] = acompanhar.fontes(con)
    parou = site.post(f"{v}/parar", json={"ia": x["ia_id"]}).json()["mensagem"]
    assert "continuam na sua pasta" in parou
    assert site.get(f"{url}/copia").status_code in (404, 410)


def test_a_copia_que_falha_avisa(esc, site, rodar, tmp_path):  # noqa: F811
    (tmp_path / "endereco.txt").write_text(pedir(esc))
    with pytest.raises(SystemExit, match="NÃO TERMINOU"):
        rodar("copia", str(tmp_path), str(tmp_path / "sumiu"), abrir=pela_rede(site))
    assert "falhou" in alertas(esc) and "não achei a pasta" in alertas(esc)


def test_a_copia_dentro_dos_documentos_e_recusada(esc, site, rodar, tmp_path):  # noqa: F811
    dentro = tmp_path / "Drive" / "Copia"
    dentro.mkdir(parents=True)
    (dentro / "endereco.txt").write_text(pedir(esc))
    with pytest.raises(SystemExit, match="dentro da pasta"):
        rodar("copia", str(dentro), str(tmp_path / "Drive"), abrir=pela_rede(site))


def test_a_copia_parada_ou_nunca_feita_aparece(esc: Escritorio, site, monkeypatch):
    url = pedir(esc)
    assert "ligou a cópia de segurança" in alertas(esc)  # os outros sócios ficam sabendo
    assert "ainda não foi feita" not in alertas(esc)
    dia = hoje()
    monkeypatch.setenv("PRUMO_HOJE", (dia + timedelta(days=3)).isoformat())
    assert "ainda não foi feita" in alertas(esc)
    assert site.get(f"{url}/copia").status_code == 200
    assert site.post(f"{url}/visita", json={"situacao": "feita"}).status_code == 200
    assert "ainda não foi feita" not in alertas(esc)
    monkeypatch.setenv("PRUMO_HOJE", (dia + timedelta(days=11)).isoformat())
    assert "não é feita desde" not in alertas(esc)
    monkeypatch.setenv("PRUMO_HOJE", (dia + timedelta(days=15)).isoformat())
    assert "não é feita desde" in alertas(esc)


def test_o_endereco_da_copia_so_faz_a_copia(esc: Escritorio, site):
    url = pedir(esc)
    guia_ = site.get(url).text
    assert "Cópia de segurança" in guia_ and "/copia" in guia_ and "/sql" not in guia_
    for caminho, corpo in (("sql", {"sql": "SELECT 1"}), ("dados", {"sistema": "X"})):
        assert site.post(f"{url}/{caminho}", json=corpo).status_code in (403, 422)
    sem = agentes.ligar(esc.banco, esc.ana, esc.robo.pessoa_id, ["dados"])["url"]
    assert site.get(f"{sem}/copia").status_code == 403
    with pytest.raises(SemPermissao):
        agentes.copiar_para(esc.banco, esc.dora)
    with pytest.raises(Invalido, match="só dela"):
        agentes.ligar(esc.banco, esc.ana, esc.robo.pessoa_id, ["dados", "copia"])
    alvo = {"sistema": "Projuris", "cliente": "cli_x"}  # o que era de um cliente não abre o resto
    de_um = agentes.ligar(esc.banco, esc.ana, esc.robo.pessoa_id, ["copia"], alvo=alvo)["url"]
    assert site.get(f"{de_um}/copia").status_code == 403
    # pedir de novo troca a chave: a de antes não abre mais
    outro = pedir(esc)
    assert site.get(f"{url}/copia").status_code in (404, 410)
    assert site.get(f"{outro}/copia").status_code == 200


def test_baixar_toda_semana_nao_repete_o_alerta(esc: Escritorio, site, monkeypatch):
    url = pedir(esc)
    monkeypatch.setenv("PRUMO_HOJE", (hoje() + timedelta(days=9)).isoformat())
    site.get(f"{url}/copia")
    site.post(f"{url}/visita", json={"situacao": "feita"})
    assert alertas(esc) == ""


def test_passo_da_montagem_e_pagina_levam_a_receita(esc: Escritorio):
    assert "receita-copia" in guia.como("copia") and "receita-copia" in apaguei(esc, esc.ana)
