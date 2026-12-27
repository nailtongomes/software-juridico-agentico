"""O caso numa chamada só (#66, R-316) e os defeitos do teste de 25/12 (#69)."""

import sqlite3

import pytest
from fastmcp import Client
from test_mcp import servir

from prumo import (
    agenda,
    caderno,
    conexao,
    contexto,
    db,
    documentos,
    markdown,
    noticias,
    pedidos,
    trabalho,
)
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import data_hora


def _reg(esc, ator, tipo_, corpo="", **campos):
    return conexao.registrar(esc.banco, ator, tipo_, campos=campos, corpo_md=corpo)


def _dito(esc, ator, nota_id, para="equipe"):
    return markdown.contexto(contexto.contexto(esc.banco, ator, nota_id, para))


@pytest.fixture
def url(esc):
    with servir(esc) as endereco:
        yield endereco


@pytest.fixture
def parado(esc):
    """Um caso que alguém largou no meio, com um pouco de cada coisa."""
    _, caso, processo = esc.caso_completo()
    p = {"processo": processo["id"]}
    prazo = _reg(esc, esc.bruno, "prazo", descricao="Contestação", data_fatal="2031-01-20", **p)
    feito = _reg(esc, esc.bruno, "prazo", descricao="Réplica", data_fatal="2031-01-10", **p)
    trabalho.encerrar(esc.banco, esc.ana, feito["id"], "dispensado", "acordo na audiência")
    tarefa = _reg(esc, esc.bruno, "tarefa", o_que="Ligar para o perito", caso=caso["id"])
    caderno.atualizar(
        esc.banco, esc.bruno, tarefa["id"], tarefa["versao"], {"travou": "o perito não atende"}
    )
    texto = "O juiz sinalizou que quer conciliação. " * 20
    _reg(esc, esc.ana, "comentario", corpo=texto, sobre=caso["id"])
    documentos.link_de_envio(esc.banco, esc.bruno, prazo["id"], "RG", canal="WhatsApp")
    n = _reg(esc, esc.bruno, "noticia", texto="A perícia foi marcada.", caso=caso["id"])
    trabalho.conferir(esc.banco, esc.bruno, n["id"], True)
    return {"caso": caso["id"], "noticia": n["id"], "tarefa": tarefa["id"]}


async def test_uma_ia_nova_entende_o_caso_numa_chamada(esc, url, parado):
    """Era de 6 a 8 chamadas. Aqui, só o texto que ela recebe."""
    async with Client(url, auth=esc.tokens["bruno"]) as ia:
        r = await ia.call_tool("contexto_do_caso", {"id": "Revisional FIES"})
    t = r.content[0].text
    comeco = t[: t.index("### Processos")]  # o que muda o próximo passo vem primeiro
    assert "Última ação de Bruno Costa" in comeco
    assert "**Travado desde" in comeco and "o perito não atende" in comeco
    assert "RG: pedido uma vez" in comeco and "(WhatsApp)" in comeco and "Contestação" in comeco
    assert "Réplica, dispensado (acordo na audiência)" in t
    assert "Ana Lima" in t and "O juiz sinalizou que quer conciliação." in t
    assert "“A perícia foi marcada.”" in t and "não consta que foi mandada" in t
    assert len(t) < 6_000


def test_noticia_enviada_deixa_de_cobrar(esc, parado):
    noticias.mandei(esc.banco, esc.bruno, parado["noticia"])
    dito = _dito(esc, esc.bruno, parado["caso"])
    assert "Enviada em" in dito and "não consta" not in dito


def test_o_interno_nao_vai_ao_cliente(esc, parado):
    dito = _dito(esc, esc.bruno, parado["caso"], "cliente")
    for segredo in ("Travado", "o perito não atende", "conciliação", "Onde parou", "WhatsApp"):
        assert segredo not in dito


def test_nota_particular_de_colega_nao_aparece_no_caso(esc, parado):
    caderno.registrar(
        esc.banco,
        esc.ana,
        "comentario",
        {"sobre": parado["caso"]},
        corpo_md="Acho que vamos perder.",
        visibilidade="privado",
    )
    assert "vamos perder" not in _dito(esc, esc.bruno, parado["caso"])


def test_caso_cheio_cabe_no_limite(esc, parado):
    for i in range(30):
        _reg(esc, esc.bruno, "comentario", corpo=f"{i} " + "palavra " * 200, sobre=parado["caso"])
        _reg(esc, esc.bruno, "tarefa", o_que=f"Tarefa número {i}", caso=parado["caso"])
    dito = _dito(esc, esc.bruno, parado["caso"])
    assert len(dito) < 12_000 and "… e mais" in dito


# ---------------------------------------------------------------- issue 69


@pytest.mark.parametrize(
    "dito",
    ["2031-03-10 15:00", "2031-03-10T15:00:00", "2031-03-10T15:00:00-03:00", "2031-03-10T18:00Z"],
)
def test_hora_do_jeito_que_vier_nao_derruba_a_agenda(esc, dito):
    r = _reg(esc, esc.bruno, "compromisso", o_que="Reunião", quando=dito)
    assert caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]["quando"] == "2031-03-10T15:00"
    d = agenda.listar(esc.banco, esc.bruno, inicio="2031-03-10", dias=1)
    assert d["dias"][0]["compromissos"][0]["hora"] == "15:00"


def test_hora_que_nao_se_entende_e_recusada(esc):
    with pytest.raises(Invalido):
        _reg(esc, esc.bruno, "compromisso", o_que="Reunião", quando="quinta às 15h")
    assert data_hora("2031-03-10") == "2031-03-10"


def test_publicacao_igual_de_outro_dia_e_outra(esc):
    _, _, processo = esc.caso_completo()
    teor = "Fica a parte autora intimada para se manifestar em 15 dias sobre a contestação."
    p = {"teor": teor, "processo": processo["id"]}
    um = _reg(esc, esc.bruno, "publicacao", disponibilizada_em="2026-12-21", **p)
    dois = _reg(esc, esc.bruno, "publicacao", disponibilizada_em="2026-12-22", **p)
    assert um["id"] != dois["id"]
    assert any("não junte as duas" in x and "21/12" in x for x in dois["alertas"])
    assert not any("não junte" in x for x in um.get("alertas", []))


def test_pedido_que_voltou_errado_volta_ao_mesmo_pedido(esc):
    r = _reg(esc, esc.bruno, "pedido", o_que="Minuta da réplica", para="Caio")
    with pytest.raises(Conflito):  # ainda não há o que conferir
        trabalho.conferir(esc.banco, esc.bruno, r["id"], False, "falta o índice")
    pedidos.responder(esc.banco, esc.caio, r["id"], "atendido", "Pronta")
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.carla, r["id"], False, "falta o índice")
    trabalho.conferir(esc.banco, esc.bruno, r["id"], False, "use outro índice")
    caixa = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.caio), "Escritório")
    assert "use outro índice" in caixa
    pedidos.responder(esc.banco, esc.caio, r["id"], "atendido", "Corrigida")
    assert "devolvido" not in caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]


def test_sqlite_antigo_e_recusado_antes_de_mexer_no_banco(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 45, 1))
    with pytest.raises(Invalido, match=r"3\.46"):
        db.migrar(tmp_path / "novo.db")
    assert not (tmp_path / "novo.db").exists()


# ---------------------------------------------------------------- pela IA


async def test_saida_e_documentos_pela_ia(esc, url, parado):
    async with Client(url, auth=esc.tokens["ana"]) as ana:

        async def usar(nome, **p):
            return (await ana.call_tool(nome, p)).content[0].text

        assert "Tudo o que está com Bruno Costa" in await usar("passar", item="Bruno")
        assert "Nada foi gravado" in await usar("passar", item="Bruno", para="Carla")
        assert "Mudança grande" in await usar("passar", confirmar="Bruno", para="Carla")
        fora = [{"nome": "Bruno Costa", "saiu": True}]
        assert "sai" in await usar("montar_escritorio", equipe=fora)
        assert "não recebe trabalho" in await usar("montar_escritorio", equipe=fora, confirmar=True)
        assert "Bruno" not in await usar("equipe")
        r = await usar("link_para_cliente", id="Revisional FIES", canal="telefone")
        assert "por telefone" in r
