"""Autor e réu: a ação antes do processo, o acordo em parcelas e o repasse (R-320 a R-324)."""

import io
from datetime import date

import pytest
from fastmcp import Client
from test_mcp import servir, texto

from temis import (
    agenda,
    caderno,
    calendario,
    catalogo,
    conexao,
    contexto,
    dinheiro,
    importacao,
    markdown,
    trabalho,
    wiki,
)
from temis.erros import Conflito, Invalido
from temis.planilha import Planilha

HOJE = "2026-11-10"  # terça
LINK = "https://drive.google.com/file/d/abc"
CONTA = "2 anos do fim do contrato, em 01/12/2024 (CF, art. 7º, XXIX)"


@pytest.fixture(autouse=True)
def novembro(monkeypatch):
    monkeypatch.setenv("TEMIS_HOJE", HOJE)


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
    monkeypatch.setenv("TEMIS_HOJE", "2026-08-04")
    assert "propor" not in alertas(esc, esc.bruno)
    monkeypatch.setenv("TEMIS_HOJE", "2026-08-03")
    assert "propor" in alertas(esc, esc.bruno) and "propor" not in alertas(esc, esc.ana)
    monkeypatch.setenv("TEMIS_HOJE", "2026-12-05")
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


# ---------------------------------------------------------------- acordo em parcelas


def acordo(esc, processo, **mais) -> dict:
    base = {"descricao": "Acordo com o banco", "natureza": "acordo", "processo": processo}
    return reg(esc, esc.bruno, "valor", **{**base, "valor": 1000, **mais})


def test_parcelas_somam_o_total_no_centavo():
    p = dinheiro.dividir(1000, 3, "2026-01-31")
    assert [x["valor"] for x in p] == [333.33, 333.33, 333.34]
    assert [x["vence"] for x in p] == ["2026-01-31", "2026-02-28", "2026-03-31"]
    for total, vezes in ((0.29, 2), (4999.99, 7), (100000.01, 120)):
        assert round(sum(x["valor"] for x in dinheiro.dividir(total, vezes, "2026-01-05")), 2) == (
            total
        )
    for ruim in ((1000, 1, HOJE), (1000, True, HOJE), (None, 3, HOJE), (1000, 3, None)):
        with pytest.raises(Invalido):
            dinheiro.dividir(*ruim)


def test_acordo_do_registro_ao_ultimo_repasse(esc, monkeypatch):
    _, caso, processo = esc.caso_completo(polo="ativo")
    v = acordo(esc, processo["id"], vezes=2, data_prevista="2026-11-05", repassar=350)
    c = campos(esc, v["id"])
    assert (c["paga"], c["recebe"], c["situacao"]) == ("parte_contraria", "cliente", "devido")
    assert "vezes" not in c and [x["valor"] for x in c["parcelas"]] == [500, 500]
    assert "não consta pago" in alertas(esc, esc.bruno) and "05/11" in dossie(
        esc, esc.bruno, caso["id"]
    )
    assert "Acordo com o banco" not in alertas(esc, esc.ana)  # 5 dias: ainda é só do Bruno
    monkeypatch.setenv("TEMIS_HOJE", "2026-11-20")
    assert "com Bruno" in alertas(esc, esc.ana)

    mudar(esc, esc.bruno, v["id"], pagou=1, pago_em="2026-11-19")
    c = campos(esc, v["id"])
    assert c["parcelas"][0]["pago_em"] == "2026-11-19" and "pagou" not in c and "pago_em" not in c
    assert (c["situacao"], c["data_prevista"]) == ("devido", "2026-12-05")
    dito = alertas(esc, esc.bruno)
    assert "Falta repassar R$ 350,00 a João da Silva" in dito and "não consta pago" not in dito
    with pytest.raises(Conflito, match="já constava paga"):
        mudar(esc, esc.bruno, v["id"], pagou=1)
    mudar(esc, esc.bruno, v["id"], repassou="2026-11-20")
    assert "repassar" not in alertas(esc, esc.bruno)
    with pytest.raises(Conflito, match="Não há o que repassar"):
        mudar(esc, esc.bruno, v["id"], repassou="2026-11-20")

    monkeypatch.setenv("TEMIS_HOJE", "2026-12-05")
    dia = markdown.agenda(agenda.listar(esc.banco, esc.bruno, "eu", "2026-12-05", 1))
    assert "a receber" in dia and "(2 de 2): R$ 500,00" in dia
    mudar(esc, esc.bruno, v["id"], pagou=2, repassou="2026-12-05")
    c = campos(esc, v["id"])
    assert (c["situacao"], c["pago_em"]) == ("pago", "2026-12-05") and "data_prevista" not in c
    assert "Acordo" not in alertas(esc, esc.bruno)
    mudar(esc, esc.bruno, v["id"], descricao="Acordo quitado")  # mexer depois de pago não reabre
    assert campos(esc, v["id"])["situacao"] == "pago"


def test_do_lado_do_reu_lembra_tres_dias_antes(esc, monkeypatch):
    _, caso, processo = esc.caso_completo(polo="passivo")
    v = acordo(esc, processo["id"], vezes=2, data_prevista="2026-11-14")
    assert campos(esc, v["id"])["paga"] == "cliente"
    assert "Acordo" not in alertas(esc, esc.bruno)
    monkeypatch.setenv("TEMIS_HOJE", "2026-11-11")
    assert "Lembrar quem paga?" in alertas(esc, esc.bruno)
    mudar(esc, esc.bruno, v["id"], pagou=1)
    assert "Acordo" not in alertas(esc, esc.bruno)  # sem repasse: o dinheiro não passou aqui
    assert "a pagar" in markdown.agenda(agenda.listar(esc.banco, esc.bruno, "eu", "2026-12-14", 1))
    r = mudar(esc, esc.bruno, caso["id"], situacao="encerrado")
    assert "dinheiro em aberto: Acordo com o banco" in str(r["alertas"])


def test_alvara_que_entrou_pergunta_quanto_e_do_cliente(esc):
    _, caso, _ = esc.caso_completo(polo="ativo")
    v = reg(
        *(esc, esc.bruno, "valor"),
        **{"descricao": "Alvará do depósito", "natureza": "alvara", "caso": caso["id"]},
        valor="R$ 12.345,60",
        situacao="pago",
    )
    c = campos(esc, v["id"])
    assert c["valor"] == 12345.6 and c["pago_em"] == HOJE
    assert "Quanto é do cliente" in alertas(esc, esc.bruno)
    with pytest.raises(Invalido, match="mais do que entra"):
        mudar(esc, esc.bruno, v["id"], repassar=20000)
    mudar(esc, esc.bruno, v["id"], repassar=8641.92)
    assert "Falta repassar R$ 8.641,92" in alertas(esc, esc.bruno)
    mudar(esc, esc.bruno, v["id"], repassar=0)  # foi direto a ele
    assert "Alvará" not in alertas(esc, esc.bruno)
    mudar(esc, esc.bruno, v["id"], situacao="devido")  # não tinha entrado
    assert "pago_em" not in campos(esc, v["id"])


def test_honorario_nao_pede_repasse(esc):
    _, caso, _ = esc.caso_completo()
    reg(
        *(esc, esc.bruno, "valor"),
        **{"descricao": "Êxito", "natureza": "honorario_exito", "caso": caso["id"]},
        **{"valor": 900, "situacao": "pago", "recebe": "escritorio"},
    )
    assert "Êxito" not in alertas(esc, esc.bruno)


def test_parcelas_recusam_o_que_confunde(esc):
    _, caso, processo = esc.caso_completo(polo="ativo")
    with pytest.raises(Invalido, match="De qual caso"):
        reg(esc, esc.bruno, "valor", descricao="Solto", natureza="acordo", valor=10)
    with pytest.raises(Invalido, match="faltam o total"):
        acordo(esc, processo["id"], vezes=3)
    v = acordo(esc, processo["id"], vezes=4, data_prevista="2026-10-10")
    for ruim, diz in (
        ({"pagou": 5}, "de 1 a 4"),
        ({"pagou": 1, "pago_em": "2026-11-11"}, "futuro"),
        ({"situacao": "pago"}, "Qual parcela"),
        ({"valor": 900}, "somam"),
        ({"data_prevista": "2026-12-25"}, "de cada parcela"),
    ):
        with pytest.raises(Invalido, match=diz):
            mudar(esc, esc.bruno, v["id"], **ruim)
    mudar(esc, esc.bruno, v["id"], pagou=1, repassar=0)
    with pytest.raises(Conflito, match="apagaria o pagamento"):
        mudar(esc, esc.bruno, v["id"], vezes=2)
    # renegociou: a lista inteira, e o total sai dela
    antes = campos(esc, v["id"])["parcelas"]
    mudar(esc, esc.bruno, v["id"], parcelas=[antes[0], {"vence": "2027-01-10", "valor": 600}])
    c = campos(esc, v["id"])
    assert c["valor"] == 850 and c["data_prevista"] == "2027-01-10"
    mudar(esc, esc.bruno, v["id"], situacao="perdido")
    assert "Acordo" not in alertas(esc, esc.bruno)


def test_valor_de_caso_alheio_nao_aparece(esc):
    _, _, processo = esc.caso_completo(sigiloso=True, polo="ativo")
    acordo(esc, processo["id"], data_prevista="2026-11-01")
    for quem in (esc.carla, esc.eva, esc.caio, esc.robo):
        assert "Acordo" not in alertas(esc, quem)
        for dono in ("eu", "escritorio"):
            assert "Acordo" not in str(agenda.listar(esc.banco, quem, dono, "2026-11-01", 5))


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
            assert "Têmis não calcula prescrição" in dito
            assert "Do que tratar" in dito or "propor_ate" in dito
            assert "parcelas" in texto(await ia.call_tool("tipos", {"tipo": "acordo"}))
            dados = {"descricao": "Acordo", "natureza": "acordo", "caso": novo["id"], "vezes": 10}
            dados |= {"valor": 5000, "data_prevista": "2026-11-01", "repassar": 350}
            r = await ia.call_tool("registrar", {"tipo": "valor", "campos": dados})
            lida = texto(await ia.call_tool("ler", {"id": r.structured_content["id"]}))
            assert "1) 01/11/2026, R$ 500,00" in lida
            assert "não consta pago" in texto(await ia.call_tool("onde_estamos"))
            visto = texto(await ia.call_tool("contexto_do_caso", {"id": novo["id"]}))
            assert "0 de 10 pagas, a próxima em 01/11/2026" in visto


def test_paginas_novas_e_quem_leva_a_elas(esc):
    for palavra, pagina in (("prescrição", "autor"), ("repasse", "autor"), ("defesa", "reu")):
        assert wiki.ler(esc.banco, esc.bruno, palavra)["pagina"] == pagina
    assert wiki.ler(esc.banco, esc.bruno, "provisão") == {"tipo": "risco", "assunto": "reu"}
    assert date.fromisoformat(HOJE).weekday() == 1
