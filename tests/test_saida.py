"""Saída de pessoa: ver tudo, passar de uma vez, encerrar (#64, R-317 a R-319)."""

import pytest
from fastapi.testclient import TestClient

from temis import (
    caderno,
    conexao,
    db,
    escritorio,
    espera,
    ias,
    markdown,
    saida,
    views,
)
from temis.config import Config
from temis.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from temis.main import criar_app


@pytest.fixture(autouse=True)
def sem_contagem(monkeypatch):
    """Aqui se vê o que passa e o que fica; a contagem de 48 horas está em test_cuidado."""
    monkeypatch.setattr(espera, "quem_segura", lambda *_a, **_k: [])


def _reg(esc, ator, tipo_, corpo="", **campos):
    return conexao.registrar(esc.banco, ator, tipo_, campos=campos, corpo_md=corpo)


@pytest.fixture
def cheio(esc):
    """O Bruno com um pouco de tudo, no caso dele e no da Carla."""
    _, caso, processo = esc.caso_completo()
    ze = _reg(esc, esc.carla, "cliente", nome="José Prado", responsavel="Bruno")
    outro = _reg(
        esc, esc.carla, "caso", titulo="Caso da Carla", cliente=ze["id"], responsavel="Carla"
    )
    return {
        "caso": caso,
        "outro": outro,
        "prazo": _reg(
            esc,
            esc.bruno,
            "prazo",
            descricao="Contestação",
            processo=processo["id"],
            data_fatal="2031-01-20",
        ),
        "tarefa": _reg(
            esc, esc.carla, "tarefa", o_que="Revisar cálculo", quem="Bruno", caso=outro["id"]
        ),
        "agenda": _reg(
            esc,
            esc.bruno,
            "compromisso",
            tipo="reuniao",
            quando="2031-02-01T10:00",
            o_que="Reunião com o perito",
        ),
        "pedido": _reg(esc, esc.ana, "pedido", o_que="Mandar o contrato social", para="Bruno"),
    }


def _responsavel(esc, nota_id, campo="responsavel"):
    return caderno.ler(esc.banco, esc.ana, nota_id)["campos"].get(campo)


def test_ve_tudo_de_uma_vez(esc, cheio):
    d = saida.passar_tudo(esc.banco, esc.ana, esc.bruno.pessoa_id)
    assert {x["grupo"] for x in d["itens"]} >= {
        "casos",
        "clientes",
        "prazos",
        "tarefas",
        "compromissos",
        "pedidos recebidos",
    }
    tarefa = next(x for x in d["itens"] if x["grupo"] == "tarefas")
    assert tarefa["caso_de"] == "Carla Dias"
    texto = markdown.saida(d)
    assert "Revisar cálculo" in texto and "(caso de Carla Dias)" in texto


def test_nota_particular_nao_aparece(esc):
    r = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {"o_que": "Dentista", "quem": "Bruno"},
        visibilidade="privado",
    )
    d = saida.ver(esc.banco, esc.ana, esc.bruno.pessoa_id)
    assert r["id"] not in {x.get("id") for x in d["itens"]}


def test_ensaio_nao_grava_e_confirmar_passa(esc, cheio):
    p = (esc.banco, esc.ana, esc.bruno.pessoa_id, "Carla")
    ensaio = saida.passar_tudo(*p)
    assert "Nada foi gravado" in markdown.saida(ensaio)
    assert _responsavel(esc, cheio["caso"]["id"]) == esc.bruno.pessoa_id
    feito = saida.passar_tudo(*p, confirmar=True)
    assert [x["titulo"] for x in feito["foram"]] == [x["titulo"] for x in ensaio["foram"]]
    assert feito["ficaram"] == ensaio["ficaram"] == []
    for nota, campo in (
        ("caso", "responsavel"),
        ("prazo", "responsavel"),
        ("tarefa", "quem"),
        ("agenda", "dono"),
        ("pedido", "para"),
    ):
        assert _responsavel(esc, cheio[nota]["id"], campo) == esc.carla.pessoa_id
    # a autoria e o histórico ficam
    prazo = caderno.ler(esc.banco, esc.ana, cheio["prazo"]["id"])
    assert prazo["dono"] == "Bruno Costa"
    assert prazo["historico"][0]["acao"] == "passou" and prazo["historico"][0]["quem"] == "Ana Lima"
    # um aviso só, com a lista
    lista = caderno.ler(esc.banco, esc.carla, feito["tarefa"])
    assert "Contestação" in lista["corpo_md"]
    assert not saida.ver(esc.banco, esc.ana, esc.bruno.pessoa_id)["itens"]


def test_o_que_nao_deu_vem_com_o_motivo(esc, cheio):
    meu = _reg(esc, esc.carla, "pedido", o_que="Emprestar o Código", para="Bruno")
    dele = _reg(esc, esc.bruno, "pedido", o_que="Assinar a procuração", para="Ana")
    r = saida.passar_tudo(esc.banco, esc.ana, esc.bruno.pessoa_id, "Carla", confirmar=True)
    motivos = {x["id"]: x["motivo"] for x in r["ficaram"]}
    assert set(motivos) == {meu["id"], dele["id"]}
    assert "foi Carla Dias quem pediu" in motivos[meu["id"]]
    assert "Continua com Bruno Costa" in markdown.saida(r)


def test_secretaria_nao_recebe_prazo_nem_caso(esc, cheio):
    r = saida.passar_tudo(esc.banco, esc.ana, esc.bruno.pessoa_id, "Eva", confirmar=True)
    ficou = {x["grupo"] for x in r["ficaram"]}
    assert {"casos", "prazos", "compromissos"} <= ficou
    assert _responsavel(esc, cheio["prazo"]["id"]) == esc.bruno.pessoa_id


def test_ia_e_fluxo_tambem_passam(esc):
    escritorio.montar_equipe(
        esc.banco,
        esc.ana,
        [{"nome": "Minuteira", "papel": "ia", "responsavel": "Bruno", "faz": "minutas"}],
        True,
    )
    r = saida.passar_tudo(esc.banco, esc.ana, esc.bruno.pessoa_id, "Carla", confirmar=True)
    assert "IAs" in {x["grupo"] for x in r["foram"]}
    with db.leitura(esc.banco) as con:
        assert {x["responsavel_id"] for x in ias.listar(con) if x["nome"] == "Minuteira"} == {
            esc.carla.pessoa_id
        }


def test_so_socio_ou_a_propria_pessoa(esc, cheio):
    with pytest.raises(SemPermissao):
        saida.passar_tudo(esc.banco, esc.carla, esc.bruno.pessoa_id)
    assert saida.passar_tudo(esc.banco, esc.bruno, esc.bruno.pessoa_id)["itens"]
    with pytest.raises(Invalido):
        saida.passar_tudo(esc.banco, esc.ana, esc.bruno.pessoa_id, "Bruno")


def test_encerrar_avisa_o_que_falta_e_some_da_equipe(esc, cheio):
    pede = [{"nome": "Bruno Costa", "saiu": True}]
    previa = escritorio.montar_equipe(esc.banco, esc.ana, pede)
    assert "Ainda está com Bruno Costa" in previa["alertas"][0]
    assert "prazo" in markdown.equipe_montada(previa)
    escritorio.montar_equipe(esc.banco, esc.ana, pede, confirmar=True)
    with db.leitura(esc.banco) as con:
        assert "Bruno Costa" not in [x["nome"] for x in saida.pessoas.listar(con)]
        assert (
            con.execute(
                "SELECT count(*) FROM token WHERE pessoa_id = ? AND revogado_em IS NULL",
                (esc.bruno.pessoa_id,),
            ).fetchone()[0]
            == 0
        )
    # o que ficou não some: aparece todo dia para o sócio, até alguém receber
    alertas = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert any("Bruno Costa saiu da equipe" in x and "20/01/2031" in x for x in alertas)
    saida.passar_tudo(esc.banco, esc.ana, esc.bruno.pessoa_id, "Carla", confirmar=True)
    alertas = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert not any("saiu da equipe" in x for x in alertas)


@pytest.mark.parametrize("forma", ["nome", "id"])
def test_quem_saiu_nao_recebe_nada(esc, cheio, forma):
    saida.encerrar(esc.banco, esc.ana, esc.bruno.pessoa_id)
    quem = "Bruno" if forma == "nome" else esc.bruno.pessoa_id
    outro = cheio["outro"]["id"]
    for fazer in (
        lambda: _reg(esc, esc.ana, "tarefa", o_que="Protocolar", quem=quem, caso=outro),
        lambda: _reg(esc, esc.ana, "pedido", o_que="Ligar para o cliente", para=quem),
        lambda: conexao.passar(esc.banco, esc.carla, outro, quem, "a", "b", "c", "d"),
    ):
        with pytest.raises(NaoEncontrado, match="não está mais na equipe"):
            fazer()


def test_nota_de_quem_saiu_ainda_muda(esc, cheio):
    """Sem isto, o prazo de quem saiu travava: nem corrigir, nem cumprir."""
    saida.encerrar(esc.banco, esc.ana, esc.bruno.pessoa_id)
    x = caderno.ler(esc.banco, esc.ana, cheio["caso"]["id"])
    caderno.atualizar(esc.banco, esc.ana, x["id"], x["versao"], {"area": "cível"})
    assert _responsavel(esc, x["id"], "area") == "cível"


def test_volta_com_o_mesmo_cadastro(esc):
    pede = [{"nome": "Bruno Costa", "saiu": True}]
    escritorio.montar_equipe(esc.banco, esc.ana, pede, True)
    pede = [{"nome": "Bruno Costa", "saiu": False}]
    r = escritorio.montar_equipe(esc.banco, esc.ana, pede, True)
    assert r["itens"][0]["situacao"] == "volta"
    assert r["itens"][0]["id"] == esc.bruno.pessoa_id
    _reg(esc, esc.ana, "tarefa", o_que="Protocolar", quem="Bruno")


def test_ninguem_encerra_a_si_nem_o_ultimo_socio(esc):
    with pytest.raises(Invalido, match="própria"):
        escritorio.montar_equipe(esc.banco, esc.ana, [{"nome": "Ana Lima", "saiu": True}], True)
    with pytest.raises(SemPermissao):
        saida.encerrar(esc.banco, esc.bruno, esc.carla.pessoa_id)


def test_nome_vira_pessoa_so_quando_e_uma(esc):
    assert saida.de_quem(esc.banco, esc.ana, "Bruno") == esc.bruno.pessoa_id
    assert saida.de_quem(esc.banco, esc.ana, "bruno costa") == esc.bruno.pessoa_id
    assert saida.de_quem(esc.banco, esc.ana, "Revisional FIES") is None
    assert saida.de_quem(esc.banco, esc.ana, "caso_123") is None


def test_rascunho_de_passagem_cai_junto(esc, cheio):
    r = conexao.passar(esc.banco, esc.bruno, cheio["caso"]["id"], "Carla", "a", "b", "c", "d")
    saida.passar_tudo(esc.banco, esc.ana, esc.bruno.pessoa_id, "Carla", confirmar=True)
    with pytest.raises(Conflito):
        conexao.passar(esc.banco, esc.bruno, confirmar=r["id"])


def test_a_tela_mostra_passa_e_encerra(esc, cheio):
    web = TestClient(criar_app(Config(banco=esc.banco)))
    equipe = views.gerar(esc.banco, esc.ana, "equipe")["caminho"]
    pagina = f"{equipe}/saida/{esc.bruno.pessoa_id}"
    assert pagina in web.get(equipe).text
    html = web.get(pagina).text
    assert "Contestação" in html and "Quem recebe tudo" in html and "Carla Dias" in html
    # sem escolher quem recebe: sai, e a tela Equipe cobra o que ficou
    r = web.post(f"{equipe}/saida", json={"id": esc.bruno.pessoa_id}).json()
    assert "não faz mais parte" in r["mensagem"] and "Ainda no nome" in r["mensagem"]
    assert "Bruno Costa saiu da equipe" in web.get(equipe).text
    corpo = {"id": esc.bruno.pessoa_id, "para": esc.carla.pessoa_id, "so_passar": True}
    r = web.post(f"{equipe}/saida", json=corpo).json()
    assert "Carla Dias recebeu" in r["mensagem"] and not r["ficaram"]
    assert "saiu da equipe" not in web.get(equipe).text


def test_a_tela_e_so_do_socio(esc):
    web = TestClient(criar_app(Config(banco=esc.banco)))
    assert web.post("/equipe/inventado/saida", json={"id": esc.bruno.pessoa_id}).status_code >= 400
