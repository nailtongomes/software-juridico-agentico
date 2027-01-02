"""Relatórios: o que foi feito, a carteira, a equipe e as planilhas (R-297 a R-299)."""

import csv
import io
from datetime import timedelta

import pytest
from conftest import trazer
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto

from prumo import conexao, consultas, db, markdown, relatorios, trabalho, views
from prumo.config import Config
from prumo.erros import Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje


def dia(n: int) -> str:
    return (hoje() + timedelta(days=n)).isoformat()


def br(n: int) -> str:
    return (hoje() + timedelta(days=n)).strftime("%d/%m/%Y")


def reg(esc, quem, tipo, /, **campos):
    return trazer(esc.banco, quem, tipo, campos)


def rel(esc, quem, tipo="andamento", /, **p) -> dict:
    p = {"de": dia(-30 if tipo == "boletim" else -60), "ate": dia(0)} | p
    return relatorios.montar(esc.banco, quem, {"tipo": tipo, **p})


def parte(r: dict, titulo: str) -> list:
    return next(p["linhas"] for p in r["partes"] if p["titulo"] == titulo)


def linha(r: dict, nome: str, titulo: str = "") -> dict:
    achada = next(x for x in parte(r, titulo) if x[0] == nome)
    return dict(zip(r["colunas"][1:], achada[1:], strict=True))


@pytest.fixture
def mes(esc):
    """Um caso do Bruno com um pouco de tudo, e um da Carla, de outro cliente."""
    cliente, caso, processo = esc.caso_completo(area="cível")
    bruno, p = esc.bruno, processo["id"]
    prazo = reg(esc, bruno, "prazo", descricao="Contestação", processo=p, data_fatal=dia(3))
    trabalho.entregar(
        esc.banco,
        bruno,
        prazo["id"],
        comprovante=True,
        link="https://drive.google.com/file/d/abc",
        texto="Protocolo 123, 0801234-56.2025.8.20.0001",
        protocolado_em=dia(-1),
    )
    feito(esc, bruno, o_que="Juntar extratos", caso=caso["id"], ate_quando=dia(5))
    reg(esc, bruno, "prazo", descricao="Réplica", processo=p, data_fatal=dia(9))
    reg(esc, bruno, "compromisso", o_que="Audiência", quando=f"{dia(-3)}T09:00", caso=caso["id"])
    reg(esc, bruno, "compromisso", o_que="Perícia", quando=f"{dia(8)}T14:00", caso=caso["id"])
    reg(esc, esc.dora, "publicacao", data=dia(-5), teor="Intime-se a parte.", processo=p)
    outro = reg(esc, esc.carla, "cliente", nome="Célia Prado")
    dela = reg(
        *(esc, esc.carla, "caso"),
        titulo="Inventário",
        cliente=outro["id"],
        area="Família",
        responsavel=esc.carla.pessoa_id,
    )
    feito(esc, esc.carla, o_que="Pedir certidão", caso=dela["id"])
    return {"cliente": cliente, "caso": caso, "dela": dela}


def feito(esc, quem, **campos) -> dict:
    t = reg(esc, quem, "tarefa", quem=quem.pessoa_id, **campos)
    conexao.concluir_tarefa(esc.banco, quem, t["id"])
    return t


# ---------------------------------------------------------------- o que foi feito


def test_o_que_foi_feito_para_um_cliente(esc, mes):
    r = rel(esc, esc.ana, cliente="João")
    assert r["sobre"] == "João da Silva"
    ((quando, o_que, cliente, caso, processo, quem, detalhe),) = parte(r, "Prazos cumpridos")
    assert (quando, o_que, cliente) == (dia(-1), "Contestação", "João da Silva")
    assert (caso, processo) == ("Revisional FIES", "0801234-56.2025.8.20.0001")
    assert quem == "Bruno Costa" and detalhe == f"protocolado; vencia em {br(3)}"
    assert [x[1] for x in parte(r, "Prazos internos feitos")] == ["Juntar extratos"]
    assert [x[1] for x in parte(r, "Audiências, reuniões e atendimentos")] == ["Audiência"]
    assert [x[1] for x in parte(r, "Publicações")] == ["Intime-se a parte."]
    assert [x[1] for x in parte(r, "Daqui para a frente")] == ["Perícia", "Réplica"]
    assert "Pedir certidão" not in str(r)  # é de outro cliente


def test_vale_o_dia_do_protocolo_e_nao_o_de_quem_anotou(esc, mes):
    assert not parte(rel(esc, esc.ana, de=dia(0)), "Prazos cumpridos")
    assert parte(rel(esc, esc.ana, ate=dia(-1)), "Prazos cumpridos")


def test_por_caso_e_por_pessoa(esc, mes):
    r = rel(esc, esc.ana, caso="Inventário")
    assert [x[1] for x in parte(r, "Prazos internos feitos")] == ["Pedir certidão"]
    r = rel(esc, esc.ana, quem="Bruno")
    assert [x[1] for x in parte(r, "Prazos internos feitos")] == ["Juntar extratos"]
    assert r["sobre"] == "Bruno Costa"


def test_noticia_mandada_entra_e_rascunho_nao(esc, mes):
    n = reg(esc, esc.bruno, "noticia", cliente="João da Silva", texto="A perícia foi marcada.")
    assert not parte(rel(esc, esc.ana), "Notícias ao cliente")
    trabalho.conferir(esc.banco, esc.bruno, n["id"], True)
    (x,) = parte(rel(esc, esc.ana), "Notícias ao cliente")
    assert x[1] == "A perícia foi marcada." and x[2] == "João da Silva"


def test_reaberta_deixa_de_contar(esc, mes):
    t = feito(esc, esc.bruno, o_que="Ligar", caso=mes["caso"]["id"])
    assert len(parte(rel(esc, esc.ana), "Prazos internos feitos")) == 3
    conexao.concluir_tarefa(esc.banco, esc.bruno, t["id"], False)
    assert len(parte(rel(esc, esc.ana), "Prazos internos feitos")) == 2


def test_registrada_ja_feita_conta_e_a_da_planilha_antiga_nao(esc, mes):
    for o_que in ("Liguei para o banco", "De 2019"):
        t = reg(esc, esc.bruno, "tarefa", o_que=o_que, quem=esc.bruno.pessoa_id, situacao="feito")
    with db.transacao(esc.banco) as con:
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute(
            "INSERT INTO importacao (id, sistema, rotulo, arquivo, assunto, colunas, mapa, "
            "criada_por, criada_em) VALUES ('i', 's', 's', 'a', 'tarefas', '[]', '{}', ?, ?)",
            (esc.ana.pessoa_id, dia(0)),
        )
        con.execute(
            "INSERT INTO importacao_item (importacao_id, nota_id, criou, versao) "
            "VALUES ('i', ?, 1, 1)",
            (t["id"],),
        )
    feitas = [x[1] for x in parte(rel(esc, esc.ana), "Prazos internos feitos")]
    assert "Liguei para o banco" in feitas and "De 2019" not in feitas


# ---------------------------------------------------------------- a carteira


def test_carteira(esc, mes):
    reg(esc, esc.bruno, "caso", titulo="Outro", cliente="João da Silva", area="Cível",
        responsavel=esc.bruno.pessoa_id)  # fmt: skip
    r = rel(esc, esc.ana, "carteira")
    assert linha(r, "Todos os casos", "Total")["Ativos"] == 3
    civel = linha(r, "Cível", "Por área")  # "cível" e "Cível" são a mesma
    assert civel["Ativos"] == civel["Novos no período"] == 2
    assert (civel["Processos"], civel["Prazos em aberto"]) == (1, 1)
    assert linha(r, "Carla Dias", "Por responsável")["Ativos"] == 1
    assert linha(r, "Célia Prado", "Por cliente")["Ativos"] == 1
    assert not civel["Ativos parados há 30 dias"]
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET atualizada_em = '2020-01-01T00:00:00+00:00'")
    r = rel(esc, esc.ana, "carteira")
    assert linha(r, "Todos os casos", "Total")["Ativos parados há 30 dias"] == 3


# ---------------------------------------------------------------- a equipe


def test_equipe(esc, mes):
    r = rel(esc, esc.dora, "equipe")
    bruno = linha(r, "Bruno Costa", "Por pessoa")
    assert (bruno["Prazos cumpridos"], bruno["No último dia"], bruno["Internos feitos"]) == (
        1,
        0,
        1,
    )
    assert (bruno["Compromissos"], bruno["Prazos em aberto"], bruno["Vencidos"]) == (1, 1, 0)
    assert "não para comparar pessoas" in r["nota"]
    nomes = [x[0] for x in parte(r, "Por pessoa")]
    assert nomes == sorted(nomes)  # ordem alfabética: não é ranking


def test_numeros_de_colega_sao_do_socio_e_da_controladoria(esc, mes):
    r = rel(esc, esc.bruno, "equipe")
    assert [x[0] for x in parte(r, "Por pessoa")] == ["Bruno Costa"]
    with pytest.raises(SemPermissao):
        rel(esc, esc.bruno, "equipe", quem="Carla")
    with pytest.raises(SemPermissao):
        rel(esc, esc.robo)


def test_atraso_e_ultimo_dia(esc, mes):
    feito(esc, esc.carla, o_que="Tarde", ate_quando=dia(-2), caso=mes["dela"]["id"])
    p = reg(esc, esc.carla, "tarefa", o_que="Vencida", quem="Carla", ate_quando=dia(-1),
            caso=mes["dela"]["id"])  # fmt: skip
    carla = linha(rel(esc, esc.ana, "equipe"), "Carla Dias", "Por pessoa")
    assert (carla["Internos feitos"], carla["Feitos com atraso"], carla["Atrasados"]) == (2, 1, 1)
    with db.transacao(esc.banco) as con:  # quem saiu não some da conta
        con.execute("UPDATE pessoa SET ativo = 0 WHERE id = ?", (esc.carla.pessoa_id,))
    assert (
        p
        and linha(rel(esc, esc.ana, "equipe"), "Sem ninguém da equipe", "Por pessoa")["Atrasados"]
        == 1
    )


# ---------------------------------------------------------------- quem vê


def test_so_conta_o_que_a_pessoa_pode_ver(esc, mes):
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo = 0")
        con.execute(
            "UPDATE nota SET sigiloso = 1 WHERE id = ?",
            (mes["dela"]["id"],),
        )
    for quem in (esc.bruno, esc.dora, esc.caio):
        for tipo in relatorios.disponiveis(quem):
            r = rel(esc, quem, tipo)
            assert not any(x in str(r) for x in ("Inventário", "Pedir certidão", "Família"))
            assert b"Invent" not in relatorios.planilha(r)
        assert "Entra só o que você pode ver" in r["nota"]
        assert "Inventário".encode() not in relatorios.planilha_da_lista(
            esc.banco, quem, {"tipo": "caso"}
        )
        with pytest.raises(NaoEncontrado):
            rel(esc, quem, caso=mes["dela"]["id"])
    assert parte(rel(esc, esc.ana, caso="Inventário"), "Prazos internos feitos")


# ---------------------------------------------------------------- o pedido


@pytest.mark.parametrize(
    ("pedido", "de", "ate"),
    [
        ({}, "2026-03-01", "2026-03-10"),
        ({"de": "2026-02"}, "2026-02-01", "2026-02-28"),
        ({"de": "2026-01", "ate": "2026-02"}, "2026-01-01", "2026-02-28"),
        ({"de": "2026-03-04"}, "2026-03-04", "2026-03-10"),
        ({"ate": "2026-02-15"}, "2026-02-01", "2026-02-15"),
    ],
)
def test_periodo(esc, monkeypatch, pedido, de, ate):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-10")
    r = relatorios.montar(esc.banco, esc.ana, pedido)
    assert (r["pedido"]["de"], r["pedido"]["ate"]) == (de, ate)


@pytest.mark.parametrize(
    "pedido",
    [
        {"tipo": "lucro"},
        {"periodo": "novembro"},
        {"de": "novembro"},
        {"de": "2026-13"},
        {"de": "2026-03", "ate": "2026-01"},
        {"de": "2020-01", "ate": "2026-01"},
    ],
)
def test_pedido_errado_diz_como_e(esc, pedido):
    with pytest.raises(Invalido) as erro:
        relatorios.montar(esc.banco, esc.ana, pedido)
    assert erro.value.proximo_passo


# ---------------------------------------------------------------- planilha, tela e ferramenta


def ler(dados: bytes) -> list[dict]:
    assert dados.startswith(b"\xef\xbb\xbf")  # o Excel lê os acentos
    return list(csv.DictReader(io.StringIO(dados.decode("utf-8-sig")), delimiter=";"))


def test_planilha_traz_tudo_e_nao_executa_formula(esc, mes):
    for i in range(30):
        feito(esc, esc.bruno, o_que=f"=HYPERLINK({i})", caso=mes["caso"]["id"])
    r = rel(esc, esc.ana)
    linhas = ler(relatorios.planilha(r))
    feitas = [x for x in linhas if x["Parte"] == "Prazos internos feitos"]
    assert len(feitas) == 32 and feitas[0]["Data"] == br(0)
    assert sum(x["O quê"].startswith("'=") for x in feitas) == 30
    na_conversa = markdown.relatorio(r, "https://x")
    assert "e mais 7: na página e na planilha" in na_conversa


def test_lista_em_planilha_sem_paginas_e_por_cliente(esc, mes):
    for i in range(25):
        reg(esc, esc.bruno, "tarefa", o_que=f"Tarefa {i}", caso=mes["caso"]["id"])
    filtro = {"tipo": "tarefa", "cliente": "João"}
    linhas = ler(relatorios.planilha_da_lista(esc.banco, esc.ana, filtro))
    assert len(linhas) == 25 and {x["Cliente"] for x in linhas} == {"João da Silva"}
    (x,) = ler(relatorios.planilha_da_lista(esc.banco, esc.ana, {"tipo": "prazo"}))
    assert (x["Data"], x["Processo"]) == (br(9), "0801234-56.2025.8.20.0001")
    with db.leitura(esc.banco) as con:
        f = consultas.conferir(con, esc.ana, filtro)
        assert consultas.dizer(con, esc.ana, f) == "do cliente João da Silva"
        f["cliente"] = "cli_naoexiste"
        assert consultas.dizer(con, esc.ana, f) == "de um cliente que você não vê"


def test_primeiro_dia_do_mes_exige_periodo_para_ver_ontem(esc, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2027-01-01")
    r = relatorios.montar(esc.banco, esc.ana, {})
    assert (r["pedido"]["de"], r["pedido"]["ate"]) == ("2027-01-01", "2027-01-01")
    anterior = relatorios.montar(esc.banco, esc.ana, {"de": dia(-1)})
    assert anterior["pedido"]["de"] == "2026-12-31"


def test_na_tela(esc, mes):
    with TestClient(criar_app(Config(banco=esc.banco, escritorio="Teste"))) as site:
        caixa = views.gerar(esc.banco, esc.ana, "caixa")["caminho"]
        base = caixa.removesuffix("/caixa")
        assert f"{base}/relatorio" in site.get(f"{base}/mais").text
        html = site.get(
            f"{base}/relatorio", params={"cliente": mes["cliente"]["id"], "de": dia(-1)}
        ).text
        assert "João da Silva" in html and "Contestação" in html and "Imprimir" in html
        assert "João da Silva · " not in html  # já está no título
        so_com_numero = site.get(f"{base}/relatorio", params={"tipo": "carteira"}).text
        assert "Prazos em aberto" in so_com_numero and "Suspensos" not in so_com_numero
        for tipo in ("carteira", "equipe"):
            html = site.get(f"{base}/relatorio", params={"tipo": tipo}).text
            assert "<table>" in html and "Bruno Costa" in html
        r = site.get(f"{base}/relatorio.csv", params={"tipo": "carteira"})
        assert r.headers["content-type"].startswith("text/csv")
        assert "João" not in r.headers["content-disposition"] and "Família" in r.text
        assert "Réplica" in site.get(f"{base}/lista.csv", params={"tipo": "prazo"}).text
        assert "lista.csv?tipo=prazo" in site.get(f"{base}/lista").text
        ruim = site.get(f"{base}/relatorio", params={"de": "ontem"})
        assert ruim.status_code == 422 and "Não entendi" in ruim.text
        assert site.get(f"{base[:-3]}abc/relatorio.csv").status_code == 404


async def test_pela_ia(esc, mes):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as ana:
            dito = texto(
                await ana.call_tool("painel", {"relatorio": {"cliente": "João", "de": dia(-1)}})
            )
            assert "Contestação" in dito and "/relatorio?tipo=andamento" in dito
            assert "não mande isto" in dito
            caminho = "/v/" + dito.split("/v/")[1].splitlines()[0]
            with TestClient(criar_app(Config(banco=esc.banco))) as site:  # o link abre mesmo
                assert "Contestação" in site.get(caminho).text
            r = {"relatorio": {"tipo": "carteira"}}
            assert "Família e sucessões: ativos 1" in texto(await ana.call_tool("painel", r))
            assert '"tipo": "andamento"' in texto(await ana.call_tool("tipos", {"tipo": "painel"}))
            assert "relatorio" in texto(await ana.call_tool("tipos", {"tipo": "relatório"}))
