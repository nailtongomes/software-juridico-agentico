"""Autor e réu: a ação antes do processo e os números como cada um escreve (R-320 a R-322)."""

import io
from datetime import date

import pytest
from fastmcp import Client
from test_mcp import servir, texto

from prumo import (
    agenda,
    caderno,
    calendario,
    catalogo,
    conexao,
    contexto,
    importacao,
    markdown,
    trabalho,
    wiki,
)
from prumo.erros import Invalido
from prumo.planilha import Planilha

HOJE = "2026-11-10"  # terça
LINK = "https://drive.google.com/file/d/abc"
CONTA = "2 anos do fim do contrato, em 01/12/2024 (CF, art. 7º, XXIX)"


@pytest.fixture(autouse=True)
def novembro(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", HOJE)


def reg(esc, quem, tipo, /, **campos):
    return caderno.registrar(esc.banco, quem, tipo, campos)


def mudar(esc, quem, id_, /, **campos):
    n = caderno.ler(esc.banco, quem, id_)
    return caderno.atualizar(esc.banco, quem, id_, n["versao"], campos)


def campos(esc, id_) -> dict:
    return caderno.ler(esc.banco, esc.ana, id_)["campos"]


def alertas(esc, quem) -> str:
    return "\n".join(conexao.onde_estamos(esc.banco, quem)["alertas"])


def dossie(esc, quem, caso, para="equipe") -> str:
    return markdown.contexto(contexto.contexto(esc.banco, quem, caso, para))


@pytest.fixture
def novo(esc) -> dict:
    """Um caso do Bruno em que a ação ainda não foi proposta."""
    c = reg(esc, esc.bruno, "cliente", nome="Célia Prado")
    return reg(
        *(esc, esc.bruno, "caso"),
        titulo="Verbas da Célia",
        cliente=c["id"],
        polo="ativo",
        responsavel="Bruno",
        controlador="Dora",
    )


# ---------------------------------------------------------------- antes do processo


def test_data_para_propor_so_com_a_conta(esc, novo):
    with pytest.raises(Invalido, match="como a data limite foi contada") as e:
        mudar(esc, esc.bruno, novo["id"], propor_ate="2026-12-01")
    assert e.value.regra == "R-320"
    mudar(esc, esc.bruno, novo["id"], propor_ate="2026-12-01", propor_porque=CONTA)
    with pytest.raises(Invalido):  # mudou o dia, e a conta ficou a mesma
        mudar(esc, esc.bruno, novo["id"], propor_ate="2027-12-01")
    mudar(esc, esc.bruno, novo["id"], area="trabalhista")  # outro campo não pede nada


def test_data_para_propor_na_agenda_no_celular_e_no_lembrete(esc, novo, monkeypatch):
    mudar(esc, esc.bruno, novo["id"], propor_ate="2026-12-01", propor_porque=CONTA)
    for quem in (esc.bruno, esc.dora, esc.ana):  # quem responde, quem controla e, perto, o sócio
        assert "Data limite para propor a ação" in alertas(esc, quem)
    assert "propor" not in alertas(esc, esc.carla)
    dia = markdown.agenda(agenda.listar(esc.banco, esc.bruno, "eu", "2026-12-01", 1))
    assert "DATA LIMITE PARA PROPOR A AÇÃO" in dia and "Verbas da Célia" in dia
    assert "Verbas" not in markdown.agenda(
        agenda.listar(esc.banco, esc.carla, "eu", "2026-12-01", 1)
    )
    feed = calendario.feed(esc.banco, esc.bruno)
    assert "ÚLTIMO DIA PARA PROPOR: Verbas da Célia" in feed.replace("\r\n ", "")
    # longe: só às segundas. Passou: continua, e diz que passou
    monkeypatch.setenv("PRUMO_HOJE", "2026-08-04")
    assert "propor" not in alertas(esc, esc.bruno)
    monkeypatch.setenv("PRUMO_HOJE", "2026-08-03")
    assert "propor" in alertas(esc, esc.bruno) and "propor" not in alertas(esc, esc.ana)
    monkeypatch.setenv("PRUMO_HOJE", "2026-12-05")
    assert "Passou" in alertas(esc, esc.bruno)
    mudar(esc, esc.bruno, novo["id"], situacao="encerrado")
    assert "propor" not in alertas(esc, esc.bruno)


def test_sigiloso_no_celular_nao_conta_o_nome(esc, novo):
    mudar(esc, esc.bruno, novo["id"], propor_ate="2026-12-01", propor_porque=CONTA)
    mudar(esc, esc.bruno, novo["id"], sigiloso=True)
    feed = calendario.feed(esc.banco, esc.bruno).replace("\r\n ", "")
    assert "ÚLTIMO DIA PARA PROPOR: sigiloso" in feed and "Célia" not in feed


def test_distribuir_tira_a_data_e_diz_que_tirou(esc, novo):
    mudar(esc, esc.bruno, novo["id"], propor_ate="2026-12-01", propor_porque=CONTA)
    r = reg(esc, esc.bruno, "processo", numero="123/2026", caso=novo["id"])  # administrativo
    assert "continua na agenda" in str(r["alertas"])
    assert campos(esc, novo["id"])["propor_ate"] == "2026-12-01"
    r = reg(
        *(esc, esc.bruno, "processo"),
        numero="0801234-75.2025.8.20.0001",
        caso=novo["id"],
        ajuizado_em="2026-12-02",
    )
    assert "depois da data limite" in r["alertas"][0] and "saiu da agenda" in str(r["alertas"])
    c = campos(esc, novo["id"])
    assert "propor_ate" not in c and c["propor_porque"] == CONTA
    assert "propor a ação" not in alertas(esc, esc.bruno)


def test_comprovante_sem_processo_pede_o_numero(esc, novo):
    t = reg(esc, esc.bruno, "tarefa", o_que="Inicial", quem="Bruno", caso=novo["id"])
    r = trabalho.entregar(
        esc.banco,
        esc.bruno,
        t["id"],
        comprovante=True,
        texto="Nº 0801234-75.2025.8.20.0001",
        link=LINK,
    )
    assert "`registrar` o processo 0801234-75.2025.8.20.0001" in str(r["alertas"])


def test_contexto_diz_o_que_falta_antes_de_propor(esc, novo):
    dito = dossie(esc, esc.bruno, novo["id"])
    assert "Ainda sem processo" in dito and "Procuração: não consta" in dito
    assert "não anotada" in dito and "(autor)" in dito
    c = campos(esc, novo["id"])["cliente"]
    reg(esc, esc.bruno, "documento", arquivo="Procuração assinada", cliente=c, situacao="falta")
    mudar(esc, esc.bruno, novo["id"], propor_ate="2026-12-01", propor_porque=CONTA)
    dito = dossie(esc, esc.bruno, novo["id"])
    assert "o cliente ainda não mandou" in dito and "faltam: 1" in dito and "01/12/2026" in dito
    para_ele = dossie(esc, esc.bruno, novo["id"], "cliente")
    assert "propor" not in para_ele and CONTA not in para_ele
    reg(esc, esc.bruno, "processo", numero="0801234-75.2025.8.20.0001", caso=novo["id"])
    assert "Ainda sem processo" not in dossie(esc, esc.bruno, novo["id"])


# ---------------------------------------------------------------- como os dados chegam


def test_dinheiro_escrito_do_jeito_de_cada_um():
    for dito, vale in (
        ("R$ 1.234,56", 1234.56),
        ("1234.56", 1234.56),
        ("1.234", 1234.0),
        ("r$ 1.234.567,8", 1234567.8),
        ("50000", 50000.0),
        ("10,5", 10.5),
        ("a combinar", None),
        ("", None),
    ):
        assert catalogo.valor_em_reais(dito) == vale, dito


def test_planilha_traz_valor_da_causa_e_o_polo(esc):
    csv = (
        "Número do processo;Cliente;Réu;Valor da causa;Responsável\n"
        "0801234-75.2025.8.20.0001;Célia Prado;Banco Alfa;R$ 50.000,00;Bruno Costa\n"
        "0801235-60.2025.8.20.0001;Construtora Mar;Construtora Mar;1.200,50;Bruno Costa\n"
    )
    d = importacao.trazer(
        esc.banco, esc.ana, "Outro", Planilha("casos.csv", io.BytesIO(csv.encode("cp1252")))
    )
    importacao.gravar(esc.banco, esc.ana, d["id"])
    por_numero = {
        x["titulo"][:7]: campos(esc, x["id"])
        for x in caderno.buscar(esc.banco, esc.ana, tipo="processo")["itens"]
    }
    assert {c["valor_da_causa"] for c in por_numero.values()} == {50000, 1200.5}
    assert {campos(esc, c["caso"]).get("polo") for c in por_numero.values()} == {"ativo", "passivo"}


async def test_pela_ia_do_inicio_ao_fim(esc, novo):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as ia:
            dito = texto(await ia.call_tool("tipos", {"tipo": "prescrição"}))
            assert "Prumo não calcula prescrição" in dito
            assert "Do que tratar" in dito or "propor_ate" in dito
            dados = {"o_que": "Levantar o alvará", "caso": novo["id"], "ate_quando": "2026-11-10"}
            await ia.call_tool("registrar", {"tipo": "alvará", "campos": dados})
            assert "Levantar o alvará" in texto(await ia.call_tool("onde_estamos"))


def test_paginas_novas_e_quem_leva_a_elas(esc):
    for palavra, pagina in (("prescrição", "autor"), ("alvarás", "autor"), ("defesa", "reu")):
        assert wiki.ler(esc.banco, esc.bruno, palavra)["pagina"] == pagina
    lido = wiki.ler(esc.banco, esc.bruno, "provisão")
    assert (lido["tipo"], lido["assunto"]) == ("risco", "reu")
    assert date.fromisoformat(HOJE).weekday() == 1
