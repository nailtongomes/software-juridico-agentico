"""Contratos de honorários (R-175 a R-178) e os modelos do escritório, com o arquivo no Drive."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from pauta import caderno, conexao, contagem, contexto, contratos, db, markdown, painel, views
from pauta.config import Config
from pauta.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from pauta.main import criar_app
from pauta.relogio import hoje

DRIVE = "https://example.com/drive/"


def daqui(dias):
    return (hoje() + timedelta(days=dias)).isoformat()


def novo(esc, quem=None, **campos):
    campos = {"o_que": "Propor a ação", **campos}
    return caderno.registrar(esc.banco, quem or esc.bruno, "contrato", campos)


def campos_de(esc, i):
    return caderno.ler(esc.banco, esc.ana, i)["campos"]


def mudar(esc, quem, i, **campos):
    versao = caderno.ler(esc.banco, quem, i)["versao"]
    return caderno.atualizar(esc.banco, quem, i, versao, campos=campos)


def meus(esc, quem=None):
    d = conexao.onde_estamos(esc.banco, quem or esc.bruno)["contratos"]
    return [x["passo"] for x in d["pendentes"]], [
        k["id"] for x in d["sem_contrato"] for k in x["casos"]
    ]


def mais_um_caso(esc, cliente, **extra):
    campos = {"titulo": "Trabalhista", "cliente": cliente, "responsavel": "bruno", **extra}
    return conexao.registrar(
        esc.banco,
        esc.bruno,
        "caso",
        campos={**campos, "responsavel": esc.bruno.pessoa_id},
    )


def test_do_caso_sem_contrato_ate_o_contrato_assinado(esc):
    cliente, caso, _ = esc.caso_completo()
    assert meus(esc) == ([], [caso["id"]])
    i = novo(esc, casos=[caso["id"]], honorarios="20% do êxito", link=DRIVE + "1")["id"]
    c = campos_de(esc, i)
    assert (c["cliente"], c["abrange"], c["situacao"]) == (cliente["id"], "casos", "a_assinar")
    assert meus(esc) == (["assinar"], [])
    contratos.agir(esc.banco, esc.bruno, i, "assinado")
    assert meus(esc) == ([], []) and campos_de(esc, i)["assinado_em"] == hoje().isoformat()
    # o contrato do caso chega a quem vai trabalhar nele, e não ao resumo do cliente
    texto = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso["id"]))
    assert "20% do êxito" in texto and DRIVE + "1" in texto
    para_ele = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso["id"], "cliente"))
    assert "20% do êxito" not in para_ele


def test_um_contrato_por_caso_varios_casos_ou_a_carteira(esc):
    cliente, um, _ = esc.caso_completo()
    r = mais_um_caso(esc, cliente["id"])
    assert any("contrato de honorários" in a for a in r["alertas"])
    i = novo(esc, casos=[um["id"]], situacao="assinado", link=DRIVE + "1")["id"]
    assert meus(esc)[1] == [r["id"]]
    mudar(esc, esc.bruno, i, casos=[um["id"], r["id"]])
    assert meus(esc)[1] == []
    outro = mais_um_caso(esc, cliente["id"], titulo="Inventário")["id"]
    assert meus(esc)[1] == [outro]
    novo(esc, o_que="Cuidar da carteira", cliente=cliente["id"], abrange="carteira")
    assert meus(esc)[1] == []
    assert meus(esc)[0] == ["assinar"]  # cliente sem responsável: cabe a quem registrou
    r = mais_um_caso(esc, cliente["id"], titulo="Mais um")
    assert not any("honorários" in a for a in r["alertas"])


def test_consultivo_nao_cobre_processo(esc):
    cliente, caso, _ = esc.caso_completo()
    novo(esc, o_que="Pareceres", cliente=cliente["id"], abrange="consultivo")
    assert meus(esc)[1] == [caso["id"]]
    ctx = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, cliente["id"]))
    assert "Contratos de honorários" in ctx and "Pareceres" in ctx


def test_recusa_o_que_nao_e_contrato_com_cliente(esc):
    cliente, caso, _ = esc.caso_completo()
    outro = caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Padaria"})
    for campos in (
        {},  # sem cliente, não é contrato do escritório
        {"cliente": cliente["id"]},  # não diz o que cobre
        {"cliente": cliente["id"], "abrange": "casos"},
        {"casos": [caso["id"]], "abrange": "carteira"},
        {"casos": [caso["id"]], "cliente": outro["id"]},
        {"casos": [caso["id"]], "link": "javascript:alert(1)"},
        {"casos": [caso["id"]], "assinado_em": daqui(2)},
    ):
        with pytest.raises(Invalido):
            novo(esc, **campos)
    with pytest.raises(Invalido):
        caderno.registrar(
            esc.banco,
            esc.bruno,
            "contrato",
            {"o_que": "X", "casos": [caso["id"]]},
            visibilidade="privado",
        )


def test_ia_que_le_a_pasta_de_novo_nao_duplica(esc):
    _, caso, _ = esc.caso_completo()
    i = novo(esc, casos=[caso["id"]], link=DRIVE + "1")["id"]
    with pytest.raises(Conflito, match=i):
        novo(esc, o_que="Honorários", casos=[caso["id"]], link=DRIVE + "1")
    with pytest.raises(Conflito, match=i):
        novo(esc, o_que="PROPOR A AÇÃO", casos=[caso["id"]], link=DRIVE + "2")
    contratos.agir(esc.banco, esc.bruno, i, "encerrar")
    assert meus(esc)[1] == [caso["id"]]
    novo(esc, casos=[caso["id"]], link=DRIVE + "1")


def test_ia_organiza_mas_nao_dispensa(esc):
    _, caso, _ = esc.caso_completo()
    with pytest.raises(NaoEncontrado):  # sem a triagem, só vê o que as tarefas dela pedem
        novo(esc, esc.robo, casos=[caso["id"]])
    with db.transacao(esc.banco) as con:
        con.execute(
            "INSERT OR REPLACE INTO ia (pessoa_id, responsavel_id, faz, triagem, criada_em) "
            "VALUES (?, ?, 'organiza', 1, '2026-01-01')",
            (esc.robo.pessoa_id, esc.ana.pessoa_id),
        )
    i = novo(esc, esc.robo, casos=[caso["id"]], situacao="assinado", link=DRIVE + "1")["id"]
    for s in ("dispensado", "encerrado"):
        with pytest.raises(SemPermissao):
            mudar(esc, esc.robo, i, situacao=s)


def test_link_colado_na_tela(esc):
    cliente, caso, _ = esc.caso_completo()
    outro = mais_um_caso(esc, cliente["id"])["id"]
    with pytest.raises(Invalido):
        contratos.ligar(esc.banco, esc.bruno, [caso["id"]], " ", "")
    i = contratos.ligar(esc.banco, esc.bruno, [caso["id"]], DRIVE + "1", "")["id"]
    assert campos_de(esc, i)["situacao"] == "assinado"
    # o mesmo arquivo para outro caso: é o mesmo contrato
    assert contratos.ligar(esc.banco, esc.bruno, [outro], DRIVE + "1", "")["id"] == i
    assert campos_de(esc, i)["casos"] == [caso["id"], outro] and meus(esc)[1] == []


def test_caso_que_nao_tera_contrato(esc):
    _, caso, _ = esc.caso_completo()
    i = contratos.ligar(esc.banco, esc.bruno, [caso["id"]], "", "Dativo")["id"]
    assert "Dativo" in campos_de(esc, i)["o_que"] and meus(esc) == ([], [])


def test_reajuste_e_fim(esc):
    _, caso, _ = esc.caso_completo()
    quando = daqui(10)
    i = novo(esc, casos=[caso["id"]], situacao="assinado", link=DRIVE + "1", reajuste_em=quando)[
        "id"
    ]
    assert meus(esc)[0] == ["reajustar"]
    contratos.agir(esc.banco, esc.bruno, i, "reajustei", quando)
    with pytest.raises(Conflito):  # dois toques não pulam dois anos
        contratos.agir(esc.banco, esc.bruno, i, "reajustei", quando)
    seguinte = contagem.somar_meses(date.fromisoformat(quando), 12).isoformat()
    assert campos_de(esc, i)["reajuste_em"] == seguinte and meus(esc)[0] == []
    mudar(esc, esc.bruno, i, fim=daqui(-1))
    assert meus(esc)[0] == ["vencer"]
    alerta = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert any("Contrato de honorários com Bruno: João da Silva" in a for a in alerta)
    for ruim in ("amanhã", daqui(-5)):
        with pytest.raises(Invalido):
            contratos.agir(esc.banco, esc.bruno, i, "nova_data", ruim)
    contratos.agir(esc.banco, esc.bruno, i, "nova_data", daqui(300))
    assert meus(esc)[0] == []


@pytest.mark.parametrize(
    ("de", "meses", "para"),
    [
        ("2026-12-15", 1, "2027-01-15"),
        ("2024-02-29", 12, "2025-02-28"),
        ("2026-01-31", -2, "2025-11-30"),
        ("2026-06-10", -6, "2025-12-10"),
    ],
)
def test_somar_meses(de, meses, para):
    assert contagem.somar_meses(date.fromisoformat(de), meses) == date.fromisoformat(para)


def test_socio_ve_o_que_parou_e_caso_encerrado_nao_cobra(esc):
    _, caso, _ = esc.caso_completo()
    i = novo(esc, casos=[caso["id"]])["id"]
    assert conexao.onde_estamos(esc.banco, esc.ana)["alertas"] == []
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET criada_em = '2026-01-05T12:00:00+00:00' WHERE id = ?", (i,))
    alertas = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert any("Sem assinatura há" in a for a in alertas)
    grupos = {g["titulo"]: g["itens"] for g in painel.ver(esc.banco, esc.ana)["atencao"]}
    assert grupos["Contrato de honorários pendente"][0]["id"] == i
    mudar(esc, esc.bruno, caso["id"], situacao="encerrado")
    assert meus(esc) == ([], []) and conexao.onde_estamos(esc.banco, esc.ana)["alertas"] == []


def test_sigilo(esc):
    cliente, caso, _ = esc.caso_completo(sigiloso=True)
    i = novo(esc, casos=[caso["id"]], link=DRIVE + "1")["id"]
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.carla, i)
    d = contratos.ver(esc.banco, esc.carla)
    assert not d["ativos"] and not d["sem_contrato"]
    outro = mais_um_caso(esc, cliente["id"])["id"]
    with pytest.raises(Invalido, match="sigiloso"):
        novo(esc, o_que="Os dois", casos=[outro, caso["id"]])


def test_modelos_e_o_que_falta(esc):
    with db.leitura(esc.banco) as con:
        assert len(contratos.modelos(con, esc.bruno)["faltam"]) == 3
    for titulo in ("Contrato de honorários", "Procuração ad judicia"):
        campos = {"titulo": titulo, "categoria": "modelo", "link": DRIVE + "m"}
        caderno.registrar(esc.banco, esc.bruno, "conhecimento", campos)
    with db.leitura(esc.banco) as con:
        assert contratos.modelos(con, esc.bruno)["faltam"] == ["petição inicial"]


def test_link_do_drive_vai_junto_do_pedido(esc):
    campos = {"o_que": "Revisar", "para": esc.carla.pessoa_id, "link": DRIVE + "peca"}
    caderno.registrar(esc.banco, esc.bruno, "pedido", campos)
    d = conexao.onde_estamos(esc.banco, esc.carla)
    assert d["pedidos_para_mim"][0]["link"] == DRIVE + "peca"
    assert DRIVE + "peca" in markdown.onde_estamos(d, "Lima")


def test_tela(esc, tmp_path):
    web = TestClient(criar_app(Config(banco=esc.banco, pasta_arquivos=tmp_path / "arq")))
    cliente, caso, _ = esc.caso_completo()
    outro = mais_um_caso(esc, cliente["id"])["id"]
    mudar(esc, esc.bruno, cliente["id"], telefone="84 99999-0001")
    i = novo(esc, casos=[caso["id"]], link=DRIVE + "1")["id"]
    base = "/v/" + views.gerar(esc.banco, esc.bruno, "caixa")["url"].split("/")[2]
    assert "1 sem assinatura, 1 cliente sem contrato" in web.get(base + "/caixa").text
    pagina = web.get(base + "/contratos").text
    assert "https://wa.me/5584999990001?text=Ol%C3%A1" in pagina and DRIVE + "1" in pagina
    assert "0 de 1 cliente com contrato" in pagina
    r = web.post(base + "/contrato", json={"id": i, "acao": "assinado"})
    assert r.status_code == 200
    r = web.post(base + "/contrato", json={"acao": "ligar", "casos": [outro], "link": DRIVE + "2"})
    assert r.status_code == 200
    assert "1 de 1 cliente com contrato" in web.get(base + "/contratos").text
    ruim = {"acao": "ligar", "casos": [outro], "link": "javascript:alert(1)"}
    assert web.post(base + "/contrato", json=ruim).status_code == 422


def test_muitos_parados_viram_um_alerta_por_pessoa(esc):
    cliente, _, _ = esc.caso_completo()
    for n in range(3):
        k = mais_um_caso(esc, cliente["id"], titulo=f"Caso {n}")["id"]
        novo(esc, o_que=f"Ação {n}", casos=[k], situacao="assinado", link=f"{DRIVE}{n}")
    with db.transacao(esc.banco) as con:
        for x in con.execute("SELECT id FROM nota WHERE tipo = 'contrato'").fetchall():
            caderno.regravar(con, esc.bruno, x["id"], {"fim": daqui(-2)}, "teste")
    alertas = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert "3 contratos de honorários parados com Bruno." in alertas
