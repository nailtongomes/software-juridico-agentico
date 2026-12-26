"""Risco de perda: sugerir, confirmar, quem vê e a fotografia do mês (R-325 a R-328)."""

import csv
import io
import json
import re
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto

from temis import (
    caderno,
    conexao,
    contexto,
    db,
    markdown,
    provisao,
    relatorios,
    rotinas,
    trabalho,
    views,
)
from temis.config import Config
from temis.erros import Conflito, ErroTemis, Invalido, JaExiste, NaoEncontrado, SemPermissao
from temis.main import criar_app

SEGREDO = "A perícia foi contra o cliente"


@pytest.fixture(autouse=True)
def novembro(monkeypatch):
    monkeypatch.setenv("TEMIS_HOJE", "2026-11-10")


@pytest.fixture
def reu(esc) -> dict:
    """Processo contra a construtora, do Bruno, com a Carla no caso."""
    cliente, caso, processo = esc.caso_completo(
        polo="passivo", participantes=[esc.carla.pessoa_id, esc.caio.pessoa_id]
    )
    pedido = {"o_que": "Avaliar o risco", "quem": esc.robo.pessoa_id, "caso": caso["id"]}
    caderno.registrar(esc.banco, esc.bruno, "tarefa", pedido)  # a IA só vê o caso com tarefa
    return {"cliente": cliente["id"], "caso": caso["id"], "processo": processo["id"]}


def sugerir(esc, quem, reu, chance="provavel", valor=50000, por_que=SEGREDO, **mais) -> str:
    dados = {"processo": reu["processo"], "chance": chance, "valor": valor, "por_que": por_que}
    dados |= mais
    return caderno.registrar(esc.banco, quem, "risco", dados)["id"]


def confirmar(esc, id_, quem=None, certo=True, motivo=""):
    return trabalho.conferir(esc.banco, quem or esc.bruno, id_, certo, motivo)


def rel(esc, quem, mes="2026-11", **p) -> dict:
    return relatorios.montar(esc.banco, quem, {"tipo": "risco", "de": mes, **p})


def parte(r, titulo) -> list:
    return next((p["linhas"] for p in r["partes"] if p["titulo"] == titulo), [])


def total(r, qual="Total") -> tuple:
    return next(x for x in parte(r, "Resumo") if x[0].startswith(qual))


def outro_processo(esc, reu, numero="0801235-60.2025.8.20.0001", **mais) -> dict:
    dados = {"numero": numero, "caso": reu["caso"], **mais}
    return {**reu, "processo": caderno.registrar(esc.banco, esc.bruno, "processo", dados)["id"]}


# ---------------------------------------------------------------- sugerir e confirmar


def test_ia_sugere_e_so_o_advogado_do_caso_confirma(esc, reu):
    r = sugerir(esc, esc.robo, reu)
    assert [x["id"] for x in conexao.onde_estamos(esc.banco, esc.bruno)["para_conferir"]] == [r]
    assert not conexao.onde_estamos(esc.banco, esc.ana)[
        "para_conferir"
    ]  # a sócia pode, e não é dela
    for quem, erro in (
        (esc.dora, SemPermissao),  # vê, e não decide
        (esc.robo, SemPermissao),
        (esc.carla, NaoEncontrado),
    ):
        with pytest.raises(erro):
            confirmar(esc, r, quem)
    with pytest.raises(ErroTemis):  # nem por fora de `conferir`
        caderno.atualizar(esc.banco, esc.bruno, r, 1, {"situacao": "confirmado"})
    dito = confirmar(esc, r)["mensagem"]
    assert "perda provável, R$ 50.000,00" in dito
    c = caderno.ler(esc.banco, esc.ana, r)["campos"]
    assert (c["situacao"], c["confirmado_por"]) == ("confirmado", esc.bruno.pessoa_id)
    with pytest.raises(Conflito):
        confirmar(esc, r)


def test_avaliacao_nova_guarda_a_anterior(esc, reu):
    a = sugerir(esc, esc.bruno, reu)
    with pytest.raises(JaExiste, match="espera do ok"):
        sugerir(esc, esc.bruno, reu, "remota")
    confirmar(esc, a)
    v = caderno.ler(esc.banco, esc.bruno, a)["versao"]
    with pytest.raises(Conflito, match="confirmada não muda"):
        caderno.atualizar(esc.banco, esc.bruno, a, v, {"valor": 1})
    b = sugerir(esc, esc.bruno, reu, "possivel", 30000, "Acórdão favorável")
    assert "Antes: perda provável, R$ 50.000,00" in confirmar(esc, b, esc.ana)["mensagem"]
    assert caderno.ler(esc.banco, esc.bruno, a)["campos"]["situacao"] == "anterior"


def test_recusada_volta_corrigida(esc, reu):
    r = sugerir(esc, esc.robo, reu)
    with pytest.raises(Invalido):
        confirmar(esc, r, certo=False)
    confirmar(esc, r, certo=False, motivo="A perícia ainda não saiu")
    n = caderno.ler(esc.banco, esc.robo, r)
    assert n["campos"]["motivo"] == "A perícia ainda não saiu"
    caderno.atualizar(esc.banco, esc.robo, r, n["versao"], {"chance": "possivel"})
    c = caderno.ler(esc.banco, esc.bruno, r)["campos"]
    assert c["situacao"] == "sugerido" and "motivo" not in c


def test_ninguem_mais_ve_o_risco_em_lugar_nenhum(esc, reu):
    a = sugerir(esc, esc.bruno, reu)
    confirmar(esc, a)
    sugerir(esc, esc.bruno, reu, "possivel", 777000, SEGREDO + " e do perito")
    pistas = ("perícia", "50.000", "50000", "777", "Risco de perda")

    def achadas(dito: str) -> list[str]:
        # o código é sorteado e às vezes traz “777” por acaso: só o do risco conta
        sem_codigos = re.sub(r"\b[a-z]+_[0-9a-f]{8}\b", "", dito)
        return [x for x in pistas if x in sem_codigos] + [a] * (a in dito)

    def lidos(quem) -> str:
        dados = [
            conexao.onde_estamos(esc.banco, quem),
            contexto.contexto(esc.banco, quem, reu["caso"]),
            caderno.buscar(esc.banco, quem, texto="perícia"),
            caderno.buscar(esc.banco, quem, tipo="risco"),
            caderno.ler(esc.banco, quem, reu["processo"]),
            caderno.ler(esc.banco, quem, reu["caso"]),
            contexto.linha_do_tempo(esc.banco, quem, reu["caso"]),
        ]
        return json.dumps(dados, ensure_ascii=False, default=str)

    for quem in (esc.carla, esc.eva, esc.caio):
        assert not achadas(lidos(quem)), quem.nome
        with pytest.raises(NaoEncontrado):
            caderno.ler(esc.banco, quem, a)
    for quem in (esc.bruno, esc.ana, esc.dora):
        assert "50.000,00" in lidos(quem)
    para_ele = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, reu["caso"], "cliente"))
    assert not achadas(para_ele)
    with pytest.raises(Invalido):
        dados = {"processo": reu["processo"], "chance": "remota", "valor": 1, "por_que": "x"}
        caderno.registrar(esc.banco, esc.bruno, "risco", dados, visibilidade="privado")


# ---------------------------------------------------------------- a fotografia e o relatório


def test_mes_fechado_nao_muda_mais(esc, reu, monkeypatch):
    outro = outro_processo(esc, reu, valor_da_causa=80000)
    outro_processo(esc, reu, "0801236-45.2025.8.20.0001", processo_pai=reu["processo"])
    confirmar(esc, sugerir(esc, esc.bruno, reu))
    assert provisao.fechar_meses(esc.banco) == []  # novembro ainda corre
    aberto = rel(esc, esc.ana)
    assert "Mês ainda aberto" in aberto["nota"] and total(aberto)[1] == 2  # sem o recurso
    assert total(aberto, "Sem avaliação")[1] == 1

    monkeypatch.setenv("TEMIS_HOJE", "2026-12-01")
    assert "ainda não foi tirada" in rel(esc, esc.ana)["nota"]
    ditas = []
    rotinas.DosFluxos(esc.banco, ditas.append).passo(datetime(2026, 12, 1, 9))
    assert "risco: fotografia de 2026-11" in ditas
    assert provisao.fechar_meses(esc.banco) == []  # uma vez só
    antes = rel(esc, esc.ana)
    assert "não muda mais" in antes["nota"]

    # dezembro: sobe um risco, avalia o que faltava e encerra o primeiro
    monkeypatch.setenv("TEMIS_HOJE", "2026-12-20")
    confirmar(esc, sugerir(esc, esc.bruno, reu, "remota", 10000, "Sentença favorável"))
    confirmar(esc, sugerir(esc, esc.bruno, outro, "possivel", 20000, "Falta prova"))
    dez = rel(esc, esc.ana, "2026-12")
    linhas = {x[0].split(" · ")[0]: x for x in parte(dez, "Processo por processo")}
    assert "no mês anterior, provável, menos 40.000,00" in linhas["0801234-56.2025.8.20.0001"]
    assert "no mês anterior, sem avaliação, mais 20.000,00" in linhas["0801235-60.2025.8.20.0001"]
    assert total(dez)[2:5] == ("30.000,00", "50.000,00", "menos 20.000,00")
    v = caderno.ler(esc.banco, esc.bruno, reu["processo"])["versao"]
    caderno.atualizar(esc.banco, esc.bruno, reu["processo"], v, {"situacao": "encerrado"})
    assert parte(rel(esc, esc.ana, "2026-12"), "Saíram da conta")[0][3] == "processo encerrado"
    assert rel(esc, esc.ana)["partes"][0] == antes["partes"][0]

    # o servidor ficou desligado dois meses: fecha os que faltaram
    monkeypatch.setenv("TEMIS_HOJE", "2027-02-03")
    assert provisao.fechar_meses(esc.banco) == ["2026-12", "2027-01"]
    assert total(rel(esc, esc.ana, "2027-01"))[2] == "20.000,00"
    with pytest.raises(Invalido, match="Não há fotografia de 10/2026"):
        rel(esc, esc.ana, "2026-10")


def test_risco_confirmado_depois_nao_entra_no_mes_passado(esc, reu, monkeypatch):
    confirmar(esc, sugerir(esc, esc.bruno, reu))
    monkeypatch.setenv("TEMIS_HOJE", "2026-12-02")  # a madrugada do dia 1 não rodou
    confirmar(esc, sugerir(esc, esc.bruno, reu, "remota", 1, "Mudou"))
    provisao.fechar_meses(esc.banco)
    assert total(rel(esc, esc.ana))[2] == "50.000,00"
    assert total(rel(esc, esc.ana, "2026-12"))[2] == "1,00"


def test_como_terminou_perda_consolidada_e_perda_evitada(esc, reu, monkeypatch):
    """O que a defesa evitou aparece no mês em que se confirmou, mesmo com o processo encerrado, e
    soma no ano; do risco, ele sai (R-329)."""
    outro = outro_processo(esc, reu)
    terceiro = outro_processo(esc, reu, "0801236-45.2025.8.20.0001")
    for p, valor in ((reu, 50000), (outro, 80000), (terceiro, 10000)):
        confirmar(esc, sugerir(esc, esc.bruno, p, valor=valor))
    monkeypatch.setenv("TEMIS_HOJE", "2026-12-05")
    provisao.fechar_meses(esc.banco)
    with pytest.raises(Invalido, match="acompanha só"):
        sugerir(esc, esc.bruno, outro, "evitada", 80000, evitado=10)
    dito = confirmar(
        esc, sugerir(esc, esc.robo, reu, "consolidada", 20000, "Trânsito", evitado=30000)
    )
    assert "perda consolidada, R$ 20.000,00, R$ 30.000,00 evitados" in dito["mensagem"]
    assert "a pagar é um `valor`" in dito["mensagem"]
    dito = confirmar(esc, sugerir(esc, esc.bruno, outro, "evitada", 80000, "Improcedente"))
    assert "Antes: perda provável" in dito["mensagem"] and "a pagar" not in dito["mensagem"]
    for p in (outro, terceiro):
        v = caderno.ler(esc.banco, esc.bruno, p["processo"])["versao"]
        caderno.atualizar(esc.banco, esc.bruno, p["processo"], v, {"situacao": "encerrado"})

    dez = rel(esc, esc.ana, "2026-12")
    assert total(dez)[1:4] == (0, "", "140.000,00")
    assert parte(dez, "Como terminaram") == [
        ("Perda consolidada", "20.000,00", 1, "20.000,00", 1),
        ("Perda evitada pela defesa", "110.000,00", 2, "110.000,00", 2),
    ]
    linhas = {x[1]: x for x in parte(dez, "Terminaram neste mês")}
    assert linhas["perda consolidada"][2:5] == ("20.000,00", "30.000,00", "provável, 50.000,00")
    assert linhas["perda evitada"][2:4] == ("", "80.000,00")
    saiu = parte(dez, "Saíram da conta")  # o terceiro encerrou, e ninguém disse como
    assert len(saiu) == 1 and "1 processo saiu sem dizer como terminou" in dez["nota"]
    assert "vira conta a pagar" in dez["nota"]

    # no ano seguinte recomeça; corrigido no mesmo ano, vale o último
    monkeypatch.setenv("TEMIS_HOJE", "2027-01-10")
    provisao.fechar_meses(esc.banco)
    jan = rel(esc, esc.ana, "2027-01")
    assert not parte(jan, "Como terminaram") and not parte(jan, "Saíram da conta")
    confirmar(esc, sugerir(esc, esc.bruno, outro, "evitada", 90000, "Improcedente"))
    monkeypatch.setenv("TEMIS_HOJE", "2027-02-10")
    provisao.fechar_meses(esc.banco)
    confirmar(esc, sugerir(esc, esc.bruno, outro, "evitada", 85000, "Improcedente"))
    fev = parte(rel(esc, esc.ana, "2027-02"), "Como terminaram")
    assert fev[1] == ("Perda evitada pela defesa", "85.000,00", 1, "85.000,00", 1)
    assert parte(rel(esc, esc.ana, "2026-12"), "Como terminaram")[1][1] == "110.000,00"


def test_mudou_duas_vezes_no_mesmo_mes(esc, reu, monkeypatch):
    """Avaliado e reavaliado em novembro: o relatório não pode dizer só "sem avaliação" (R-340)."""
    confirmar(esc, sugerir(esc, esc.bruno, reu, "possivel", 90000, "Falta o laudo"))
    dito = confirmar(esc, sugerir(esc, esc.bruno, reu, "provavel", 180000, "Laudo contra"))
    assert "encerrar" not in dito["mensagem"]
    [x] = parte(rel(esc, esc.ana), "Processo por processo")
    assert "em 10/11 era possível, 90.000,00" in x[3]
    dito = confirmar(esc, sugerir(esc, esc.bruno, reu, "evitada", 180000, "Improcedente"))
    assert "O processo segue ativo no Têmis. Pergunte se já pode encerrar" in dito["mensagem"]
    assert reu["processo"] in dito["mensagem"]
    [x] = parte(rel(esc, esc.ana), "Terminaram neste mês")
    assert x[4] == "provável, 180.000,00"
    monkeypatch.setenv("TEMIS_HOJE", "2026-12-05")
    provisao.fechar_meses(esc.banco)
    [x] = parte(rel(esc, esc.ana), "Terminaram neste mês")  # fechado, diz o mesmo
    assert x[4] == "provável, 180.000,00"
    v = caderno.ler(esc.banco, esc.bruno, reu["processo"])["versao"]
    caderno.atualizar(esc.banco, esc.bruno, reu["processo"], v, {"situacao": "encerrado"})
    dito = confirmar(esc, sugerir(esc, esc.bruno, reu, "evitada", 170000, "Correção"))
    assert "Pergunte se já pode encerrar" not in dito["mensagem"]


def test_escritorio_sem_reu_nao_fotografa_nada(esc, monkeypatch):
    esc.caso_completo(polo="ativo")
    monkeypatch.setenv("TEMIS_HOJE", "2027-01-05")
    assert provisao.fechar_meses(esc.banco) == []
    r = rel(esc, esc.ana, "2027-01")
    assert total(r)[1] == 0 and "sem dizer se o cliente" not in r["nota"]


def test_cada_um_recebe_o_que_pode_ver(esc, reu):
    confirmar(esc, sugerir(esc, esc.bruno, reu))
    assert total(rel(esc, esc.bruno))[2] == "50.000,00"
    assert total(rel(esc, esc.dora))[2] == "50.000,00"
    assert total(rel(esc, esc.carla))[1] == 0  # participa, e não responde pelo caso
    for quem in (esc.eva, esc.caio, esc.robo):
        with pytest.raises(SemPermissao):
            rel(esc, quem)
        assert "risco" not in relatorios.disponiveis(quem)
    n = caderno.ler(esc.banco, esc.bruno, reu["caso"])
    caderno.atualizar(esc.banco, esc.bruno, reu["caso"], n["versao"], {"sigiloso": True})
    assert total(rel(esc, esc.dora))[1] == 0 and total(rel(esc, esc.ana))[1] == 1


def test_o_que_o_cliente_pagou_e_o_caso_sem_lado(esc, reu):
    base = {"descricao": "Acordo da obra", "natureza": "acordo", "processo": reu["processo"]}
    dados = base | {"valor": 9000, "vezes": 3, "data_prevista": "2026-10-20"}
    v = caderno.registrar(esc.banco, esc.bruno, "valor", dados)
    caderno.atualizar(esc.banco, esc.bruno, v["id"], v["versao"], {"pagou": 1})
    esc.caso_completo(esc.carla)
    r = rel(esc, esc.ana)
    pagos = parte(r, "O que o cliente pagou ou tem a pagar")
    assert [(x[2], x[4]) for x in pagos] == [("3.000,00", "pago"), ("3.000,00", "devido")]
    assert "1 caso em curso sem dizer se o cliente" in r["nota"]
    assert parte(rel(esc, esc.ana, cliente=reu["cliente"], caso=reu["caso"]), "Resumo")


def test_tela_planilha_e_confirmacao(esc, reu, tmp_path):
    r = sugerir(esc, esc.robo, reu)
    cfg = Config(banco=esc.banco, _env_file=None)
    link = views.gerar(esc.banco, esc.bruno, "caixa", None, 24, None, "")["url"]
    with TestClient(criar_app(cfg)) as c:
        base = "/v/" + link.split("/v/")[1].removesuffix("/caixa")
        caixa = c.get(f"{base}/caixa").text
        assert "Perda provável, R$ 50.000,00" in caixa and "O cliente não vê" in caixa
        confirmar(esc, r)
        tela = c.get(f"{base}/relatorio?tipo=risco&de=2026-11").text
        assert "Provável (provisão)" in tela and SEGREDO in tela and "CPC 25" in tela
        assert "tipo=risco" in c.get(f"{base}/relatorio?tipo=carteira").text
        folha = c.get(f"{base}/relatorio.csv?tipo=risco&de=2026-11")
    assert folha.status_code == 200
    linhas = list(csv.reader(io.StringIO(folha.content.decode("utf-8-sig")), delimiter=";"))
    assert ["Resumo"] in linhas and any("Chance de perda" in x for x in linhas)


async def test_pela_ia(esc, reu):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as ia:
            assert "não é o valor da causa" in texto(await ia.call_tool("tipos", {"tipo": "réu"}))
            dados = {"processo": reu["processo"], "chance": "provável", "valor": "R$ 50.000,00"}
            r = await ia.call_tool(
                "registrar", {"tipo": "risco", "campos": dados | {"por_que": "x"}}
            )
            assert "sugerido por" in texto(await ia.call_tool("onde_estamos"))
            await ia.call_tool("conferir", {"id": r.structured_content["id"], "certo": True})
            dito = texto(await ia.call_tool("painel", {"relatorio": {"tipo": "risco"}}))
            assert "Provável (provisão)" in dito and "valor em risco 50.000,00" in dito
    with db.leitura(esc.banco) as con:
        assert not con.execute("SELECT 1 FROM fotografia").fetchone()
