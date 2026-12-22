"""Contratos (R-175 a R-178): as datas, quem confere, o último dia para avisar e o reajuste."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from pauta import caderno, conexao, contagem, contexto, contratos, db, painel, trabalho, views
from pauta.config import Config
from pauta.erros import Conflito, EstadoProtegido, Invalido, NaoEncontrado, SemPermissao
from pauta.main import criar_app
from pauta.relogio import hoje

DRIVE = "https://example.com/drive/"


def novo(esc, quem=None, **campos):
    campos = {"o_que": "Locação da loja", "renovacao": "automatica", "aviso": "0 dias", **campos}
    campos = {k: v for k, v in campos.items() if v is not None}
    return caderno.registrar(esc.banco, quem or esc.bruno, "contrato", campos)


def daqui(dias):
    return (hoje() + timedelta(days=dias)).isoformat()


def meus(esc, quem=None):
    itens = conexao.onde_estamos(esc.banco, quem or esc.bruno)["contratos"]
    return [x["passo"] for x in itens]


def campos_de(esc, i):
    return caderno.ler(esc.banco, esc.ana, i)["campos"]


def mudar(esc, quem, i, **campos):
    versao = caderno.ler(esc.banco, quem, i)["versao"]
    return caderno.atualizar(esc.banco, quem, i, versao, campos=campos)


def agir(esc, i, acao, quem=None, **mais):
    return contratos.agir(esc.banco, quem or esc.bruno, i, acao, **mais)


def conferido(esc, **campos):
    i = novo(esc, **campos)["id"]
    trabalho.conferir(esc.banco, esc.bruno, i, True)
    return i


@pytest.mark.parametrize(
    ("fim", "aviso", "ultimo"),
    [
        ("2026-12-31", "3 meses", "2026-09-30"),  # três meses, não noventa dias
        ("2026-12-31", "90 dias", "2026-10-02"),
        ("2027-05-31", "3 meses", "2027-02-26"),  # não há 31/02; 28/02 é domingo
        ("2026-11-04", "0 dias", "2026-11-04"),
        ("2026-11-02", "0 dias", "2026-10-30"),  # Finados é segunda: antecipa
        ("2026-11-04", "2 dias uteis", "2026-10-30"),  # pula Finados e o fim de semana
        ("2027-01-15", "1 meses", "2026-12-15"),
    ],
)
def test_ultimo_dia_para_avisar(banco, fim, aviso, ultimo):
    with db.leitura(banco) as con:
        c = {"fim": fim, "aviso": aviso}
        assert contagem.ultimo_dia(con, c) == date.fromisoformat(ultimo)


def test_feriado_do_escritorio_tambem_antecipa(esc):
    caderno.registrar(esc.banco, esc.eva, "feriado", {"data": "2026-09-30", "nome": "Municipal"})
    with db.leitura(esc.banco) as con:
        c = {"fim": "2026-12-31", "aviso": "3 meses"}
        assert contagem.ultimo_dia(con, c) == date(2026, 9, 29)


@pytest.mark.parametrize(
    ("de", "meses", "para"),
    [
        ("2026-12-15", 1, "2027-01-15"),
        ("2026-11-30", 1, "2026-12-30"),
        ("2024-02-29", 12, "2025-02-28"),
        ("2026-01-31", -2, "2025-11-30"),
        ("2026-03-31", -1, "2026-02-28"),
        ("2026-06-10", -6, "2025-12-10"),
    ],
)
def test_somar_meses(de, meses, para):
    assert contagem.somar_meses(date.fromisoformat(de), meses) == date.fromisoformat(para)


def test_registro_diz_o_que_entendeu(esc):
    r = novo(esc, fim="2030-12-31", aviso="3 meses")
    assert any("30/09/2030" in a for a in r["alertas"])
    r = novo(esc, o_que="Sem datas", renovacao=None, aviso=None)
    assert any("não tem o que lembrar" in a for a in r["alertas"])
    with pytest.raises(Invalido, match="antecedência"):  # sem isto, renovaria calado
        novo(esc, o_que="Outro", fim=daqui(200), aviso=None)
    with pytest.raises(Invalido):
        novo(esc, o_que="Outro", fim=daqui(200), aviso="uns meses")
    with pytest.raises(Invalido):
        novo(esc, o_que="Outro", inicio=daqui(10), fim=daqui(1))
    with pytest.raises(Invalido):
        novo(esc, o_que="Outro", link="javascript:alert(1)")


def test_quem_acompanha(esc):
    cliente = caderno.registrar(
        esc.banco, esc.eva, "cliente", {"nome": "Padaria", "responsavel": esc.carla.pessoa_id}
    )
    assert campos_de(esc, novo(esc, cliente="Padaria")["id"])["responsavel"] == esc.carla.pessoa_id
    assert campos_de(esc, novo(esc)["id"])["responsavel"] == esc.bruno.pessoa_id
    # a secretaria registra um do escritório: sem ninguém definido, cabe à sócia
    i = novo(esc, esc.eva, o_que="Internet")["id"]
    assert "responsavel" not in campos_de(esc, i)
    assert meus(esc, esc.ana) == ["conferir"]
    ctx = contexto.contexto(esc.banco, esc.bruno, cliente["id"])
    assert ctx["contratos"]["itens"][0]["o_que"] == "Locação da loja"


def test_pessoa_confere_as_datas_da_ia(esc):
    i = novo(esc, fim=daqui(300))["id"]
    assert meus(esc) == ["conferir"]
    with pytest.raises(EstadoProtegido):
        mudar(esc, esc.bruno, i, situacao="conferido")
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.eva, i, True)
    trabalho.conferir(esc.banco, esc.ana, i, False, "O aviso é de 60 dias")
    assert any(
        x["motivo"] == "devolvida" for x in conexao.onde_estamos(esc.banco, esc.bruno)["novidades"]
    )
    with pytest.raises(Conflito, match="60 dias"):  # não se confere por cima do erro
        trabalho.conferir(esc.banco, esc.bruno, i, True)
    mudar(esc, esc.bruno, i, aviso="60 dias")
    trabalho.conferir(esc.banco, esc.bruno, i, True)
    assert meus(esc) == [] and "motivo" not in campos_de(esc, i)
    mudar(esc, esc.bruno, i, fim=daqui(400))  # data nova, conferência nova
    assert meus(esc) == ["conferir"]


def test_nao_renovar_so_termina_com_o_aviso(esc):
    i = conferido(esc, fim=daqui(100), aviso="80 dias")
    assert meus(esc) == ["decidir"]
    agir(esc, i, "nao_renovar")
    assert meus(esc) == ["avisar"]
    agir(esc, i, "avisei")
    assert meus(esc) == [] and campos_de(esc, i)["avisada_em"] == hoje().isoformat()
    # vigência nova apaga a decisão da antiga
    agir(esc, i, "nova_data", data=daqui(500))
    c = campos_de(esc, i)
    assert c["situacao"] == "conferido" and not {"decisao", "avisada_em"} & set(c)


def test_longe_da_data_nao_incomoda(esc):
    conferido(esc, fim=daqui(300), aviso="80 dias")
    assert meus(esc) == []


def test_passou_da_data_nao_some(esc):
    """O pior caso: ninguém decidiu e o contrato renovou sozinho."""
    i = conferido(esc, fim=daqui(30), aviso="60 dias")
    assert meus(esc) == ["renovar"]
    socia = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert any("com Bruno: Locação da loja" in a and "renovado sozinho" in a for a in socia)
    grupos = {g["titulo"]: g["itens"] for g in painel.ver(esc.banco, esc.ana)["atencao"]}
    assert grupos["Contrato esperando decisão"][0]["id"] == i
    with pytest.raises(Invalido):
        agir(esc, i, "nova_data", data=daqui(1))
    with pytest.raises(Invalido):
        agir(esc, i, "nova_data", data="amanhã")
    agir(esc, i, "encerrar")
    assert meus(esc) == [] and conexao.onde_estamos(esc.banco, esc.ana)["alertas"] == []


def test_data_nao_conferida_tambem_alerta(esc):
    novo(esc, fim=daqui(30), aviso="60 dias")
    alertas = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert any("ainda não foram conferidas" in a for a in alertas)


def test_combinada_vai_renovar_cobra_a_assinatura(esc):
    i = conferido(esc, renovacao="combinada", fim=daqui(20))
    assert meus(esc) == ["decidir"]
    agir(esc, i, "renovar")
    assert meus(esc) == ["renovar"]
    agir(esc, i, "nova_data", data=daqui(400))
    assert meus(esc) == []


def test_combinada_que_acaba_pede_para_encerrar(esc):
    i = conferido(esc, renovacao="combinada", fim=daqui(20))
    agir(esc, i, "nao_renovar")
    assert meus(esc) == []
    with db.transacao(esc.banco) as con:
        caderno.regravar(con, esc.bruno, i, {"fim": daqui(-1)}, "teste")
    assert meus(esc) == ["encerrar"]


def test_reajuste_vai_para_o_ano_seguinte_uma_vez_so(esc):
    quando = daqui(10)
    i = conferido(esc, renovacao=None, aviso=None, reajuste_em=quando, indice="IPCA")
    assert meus(esc) == ["reajustar"]
    agir(esc, i, "reajustei", data=quando)
    with pytest.raises(Conflito):  # dois toques não pulam dois anos
        agir(esc, i, "reajustei", data=quando)
    c = campos_de(esc, i)
    seguinte = contagem.somar_meses(date.fromisoformat(quando), 12).isoformat()
    assert c["reajuste_em"] == seguinte and c["situacao"] == "conferido"
    assert meus(esc) == []
    mudar(esc, esc.bruno, i, reajuste_em=daqui(40))
    assert meus(esc) == ["conferir"]


def test_o_mesmo_contrato_nao_entra_duas_vezes(esc):
    i = novo(esc, link=DRIVE + "1")["id"]
    with pytest.raises(Conflito, match=i):  # a IA leu a pasta de novo
        novo(esc, o_que="Aluguel da loja", link=DRIVE + "1")
    with pytest.raises(Conflito, match=i):
        novo(esc, o_que="LOCAÇÃO DA LOJA", link=DRIVE + "2")
    agir(esc, i, "encerrar")
    novo(esc, link=DRIVE + "1")


def test_ia_registra_mas_nao_decide(esc):
    i = novo(esc, esc.robo, fim=daqui(20))["id"]
    for campos in ({"decisao": "renovar"}, {"encerrado_em": hoje().isoformat()}):
        with pytest.raises(SemPermissao):
            mudar(esc, esc.robo, i, **campos)
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.robo, i, True)
    with pytest.raises(Invalido):
        mudar(esc, esc.bruno, i, avisada_em=hoje().isoformat())
    with pytest.raises(Invalido):
        mudar(esc, esc.bruno, i, encerrado_em=daqui(3))


def test_sigilo_e_cliente_do_caso(esc):
    cliente, caso, _ = esc.caso_completo(sigiloso=True)
    i = novo(esc, caso=caso["id"], fim=daqui(5))["id"]
    assert campos_de(esc, i)["cliente"] == cliente["id"]
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.carla, i)
    assert not contratos.ver(esc.banco, esc.carla)["ativos"]
    with pytest.raises(Invalido):
        caderno.registrar(esc.banco, esc.bruno, "contrato", {"o_que": "X"}, visibilidade="privado")


def test_tela(esc, tmp_path):
    cfg = Config(banco=esc.banco, pasta_arquivos=tmp_path / "arq")
    web = TestClient(criar_app(cfg))
    caderno.registrar(
        esc.banco, esc.eva, "cliente", {"nome": "Padaria Sol", "telefone": "84 99999-0001"}
    )
    i = conferido(esc, cliente="Padaria Sol", fim=daqui(20), link=DRIVE + "1")
    base = "/v/" + views.gerar(esc.banco, esc.bruno, "caixa")["url"].split("/")[2]
    assert "1 para decidir" in web.get(base + "/caixa").text
    pagina = web.get(base + "/contratos").text
    assert "https://wa.me/5584999990001?text=Ol%C3%A1" in pagina and DRIVE + "1" in pagina
    r = web.post(base + "/contrato", json={"id": i, "acao": "nao_renovar"})
    assert r.status_code == 200 and "Já avisei a outra parte" in web.get(base + "/contratos").text
    assert web.post(base + "/contrato", json={"id": i, "acao": "errado"}).status_code == 422
    assert web.post(base + "/contrato", json={"id": i, "acao": "apagar"}).status_code == 422


def test_pela_ia(esc):
    from pauta.servidor_mcp import INSTRUCOES

    assert "tipo contrato" in INSTRUCOES
    from pauta.markdown import onde_estamos

    novo(esc, fim=daqui(20))
    texto = onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Lima")
    assert "Contratos (`conferir`" in texto and "Compare as datas" in texto
