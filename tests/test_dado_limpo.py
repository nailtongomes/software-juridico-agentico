"""O dado do tribunal chega sujo: o que se limpa, o que se pergunta e o que fica de lado
(R-483 a R-487)."""

import pytest
from conftest import Escritorio
from test_diario import item
from test_guia import HOJE, antigo, clientes, historico, n

from prumo import captura, chegou, db, diario, markdown, partes
from prumo.erros import Invalido
from prumo.plural import conta


@pytest.fixture(autouse=True)
def no_dia_das_publicacoes(monkeypatch):
    """As publicações de exemplo têm data fixa, e depois de dois anos contariam como paradas."""
    monkeypatch.setenv("PRUMO_HOJE", HOJE)


@pytest.mark.parametrize(
    ("veio", "sai"),
    [
        ("1. EMPRESA EXEMPLO S A (AGRAVANTE)", "EMPRESA EXEMPLO S A"),
        ("2 - MARIA DE SOUZA (RÉU)", "MARIA DE SOUZA"),
        ("AGRAVADO: JOSÉ (AGRAVADO)", "JOSÉ"),
        ("CONSTRUçõES LTDA", "CONSTRUÇÕES LTDA"),
        ("3ª VARA CíVEL", "3ª VARA CÍVEL"),
        ("FULANO (EMBARGANTE/EMBARGADO)", "FULANO"),
        # o que é do nome fica
        ("1º OFÍCIO DE NOTAS", "1º OFÍCIO DE NOTAS"),
        ("3 IRMÃOS LTDA", "3 IRMÃOS LTDA"),
        ("José da Silva", "José da Silva"),
        ("REINALDO ALVES", "REINALDO ALVES"),
        ("BANCO SOL S.A.", "BANCO SOL S.A."),
        ("LOJA (FILIAL NATAL)", "LOJA (FILIAL NATAL)"),
        ("", ""),
        (None, ""),
    ],
)
def test_nome_de_parte_sai_limpo(veio, sai):
    assert partes.limpar(veio) == sai


@pytest.mark.parametrize(
    ("nome", "advoga"),
    [
        ("DEFENSORIA PÚBLICA DO ESTADO", True),
        ("Ministério Público do Estado", True),
        ("PROCURADORIA GERAL DO MUNICÍPIO", True),
        ("ADVOCACIA-GERAL DA UNIÃO", True),
        ("MUNICÍPIO DE NATAL", False),
        ("MARIA PROCURADORA DE SOUZA", False),
    ],
)
def test_orgao_que_advoga_nao_e_parte_a_perguntar(nome, advoga):
    assert partes.orgao_que_advoga(nome) is advoga


def dito(esc: Escritorio) -> dict:
    return captura.processos(esc.banco, esc.ana)


def test_o_advogado_da_casa_nunca_vira_cliente_sozinho(esc):
    """Era a única parte, com só advogado nosso: virava cliente certo e contaminava os outros."""
    historico(
        esc,
        antigo(1, "", "", destinatarios=[{"nome": "BRUNO COSTA", "polo": "A"}]),
        antigo(2, "BRUNO COSTA", "EMPRESA X"),
        antigo(3, "MARIA", "EMPRESA X"),
    )
    d = dito(esc)
    assert d["com_cliente"] == 0 and d["provaveis"] == []
    assert d["da_casa"] == [{"nome": "BRUNO COSTA", "processos": 2}]
    assert len(d["quem"]) == 1  # só do processo que não é dele
    assert "Causa própria" in markdown.processos_achados(d)

    # foi erro do diário: a pergunta passa a ser sobre os outros nomes
    captura.trazer_processos(esc.banco, esc.ana, {"contrarias": ["Bruno Costa"]})
    assert dito(esc)["da_casa"] == []


def test_causa_propria_dita_pela_pessoa_entra(esc):
    historico(esc, antigo(2, "BRUNO COSTA", "EMPRESA X"))
    captura.trazer(esc.banco, esc.ana, {"clientes": ["BRUNO COSTA"]})
    assert clientes(esc) == ["BRUNO COSTA"]


def test_colega_e_defensoria_ficam_fora_das_perguntas(esc):
    dois = [
        {"advogado": {"nome": "X", "numero_oab": "2002", "uf_oab": "RN"}},
        {"advogado": {"nome": "COLEGA TAL", "numero_oab": "999", "uf_oab": "RN"}},
    ]
    historico(
        esc,
        antigo(
            1,
            "",
            "",
            destinatarios=[{"nome": "COLEGA TAL", "polo": "A"}],
            destinatarioadvogados=dois,
        ),
        antigo(2, "1. ROSA DANTAS (AGRAVANTE)", "DEFENSORIA PÚBLICA DO ESTADO"),
        antigo(3, "MINISTÉRIO PÚBLICO", "PEDRO"),
    )
    d = dito(esc)
    nomes = {p["nome"] for p in d["quem"]} | {p["nome"] for p in d["provaveis"]}
    assert nomes == {"ROSA DANTAS", "PEDRO"} and d["sem_partes"] == 1
    assert d["com_cliente"] == 0  # provável não é certo


def test_a_oab_so_liga_a_parte_que_o_texto_nomeia(esc):
    historico(
        esc,
        antigo(1, "JOANA", "LOJA", "AUTOR: JOANA ADVOGADO: FULANO (OAB RN2002) REU: LOJA"),
        # o nome no texto é de outra pessoa
        antigo(2, "PEDRO", "BANCO", "AUTOR: OUTRA GENTE ADVOGADO: FULANO (OAB RN2002)"),
        # quem vem com o nosso advogado é o terceiro
        antigo(
            3,
            "CARLA",
            "SEGURADORA",
            "AUTOR: CARLA ADVOGADO: SICRANO (OAB RN5) TERCEIRO INTERESSADO: UNIAO "
            "ADVOGADO: FULANO (OAB RN2002)",
        ),
    )
    assert [p["nome"] for p in dito(esc)["provaveis"]] == ["JOANA"]


def test_o_que_ja_estava_lido_sujo_tambem_sai_limpo(esc):
    historico(esc, antigo(1, "MARIA", "BANCO"))
    with db.transacao(esc.banco) as con:
        con.execute(
            "UPDATE processo_achado SET partes = '1. MARIA (AUTORA) (A); CONSTRUçõES Y (P)', "
            "orgao = '3ª VARA CíVEL', cliente = 'Bruno Costa'"
        )
    d = dito(esc)
    assert d["com_cliente"] == 0
    texto = markdown.processos_achados(d)
    assert "CONSTRUÇÕES Y" in texto and "MARIA" in texto and "1. MARIA" not in texto


# ---------------------------------------------------------------- deixar de lado


def carteira(esc) -> None:
    historico(
        esc,
        antigo(1, "EX CLIENTE", "BANCO GRANDE"),
        antigo(2, "EX CLIENTE", "LOJA"),
        antigo(3, "MARIA", "BANCO GRANDE"),
        antigo(4, "JOANA", "BANCO GRANDE"),
    )


def test_cliente_antigo_e_processo_ignorado_saem_da_conta(esc):
    carteira(esc)
    r = captura.trazer(
        esc.banco,
        esc.ana,
        {
            "contrarias": ["BANCO GRANDE"],
            "antigos": ["Ex Cliente"],
            "substabelecidos": [n(4)],
            "motivo": "passou para a Dra. Fulana",
        },
    )
    assert "2 nomes ou processos" in str(r)
    assert clientes(esc) == ["MARIA"]  # os outros não entraram na carteira
    d = dito(esc)
    assert d["fora_da_carteira"] == 0 and d["quem"] == []
    assert dict(d["deixados"]) == {"cliente antigo": 2, "substabelecido": 1}
    assert "cliente antigo 2" in markdown.processos_achados(d)
    lista = markdown.processos_achados(captura.processos(esc.banco, esc.ana, "deixados"))
    assert n(4) in lista and "substabelecido" in lista
    with db.leitura(esc.banco) as con:
        dados = con.execute(
            "SELECT * FROM evento WHERE acao = 'separou o que não se acompanha'"
        ).fetchone()
    assert "passou para a Dra. Fulana" in str(tuple(dados))

    # mudou de ideia: volta a perguntar
    captura.trazer_processos(esc.banco, esc.ana, {"desfazer": ["ex cliente", n(4)]})
    assert dito(esc)["deixados"] == [] and dito(esc)["fora_da_carteira"] == 3


def test_ex_cliente_que_hoje_e_parte_contraria_de_um_cliente(esc):
    historico(esc, antigo(1, "MARIA", "EX CLIENTE"), antigo(2, "MARIA", "LOJA"))
    captura.trazer(esc.banco, esc.ana, {"clientes": ["MARIA"], "antigos": ["EX CLIENTE"]})
    assert dito(esc)["deixados"] == [] and clientes(esc) == ["MARIA"]


def test_publicacao_nova_de_processo_deixado_de_lado_nao_some(esc):
    carteira(esc)
    captura.trazer_processos(esc.banco, esc.ana, {"antigos": ["EX CLIENTE"]})
    r = {"novas": 0, "repetidas": 0, "falhas": []}
    novo = item(
        900,
        "Intime-se para réplica em 15 dias.",
        numero=n(1),
        destinatarios=[{"nome": "EX CLIENTE", "polo": "A"}],
    )
    with db.leitura(esc.banco) as con:
        robo = diario.quem_registra(con)
    diario.guardar(esc.banco, robo, [(novo, "OAB RN 2002")], r)
    assert r["novas"] == 1
    assert "cliente antigo" in str(chegou.ver_esteira(esc.banco, esc.bruno))


def test_resposta_torta_nao_grava(esc):
    carteira(esc)
    for ruim in (
        {"antigos": ["Ninguém"]},
        {"clientes": [n(1)]},
        {"ex": ["EX CLIENTE"]},
        {"antigos": "EX CLIENTE"},
        {"numeros": [n(77)]},
    ):
        with pytest.raises(Invalido):
            captura.trazer_processos(esc.banco, esc.ana, ruim)
    assert dito(esc)["deixados"] == []


def test_parado_ha_mais_de_dois_anos_aparece_e_se_traz(esc):
    velho = {"data_disponibilizacao": "2022-05-10"}
    historico(esc, antigo(1, "MARIA", "BANCO"), antigo(2, "ROSA", "BANCO", **velho))
    d = dito(esc)
    assert d["fora_da_carteira"] == 1 and d["parados"] == 1
    assert "1 processo sem publicação há mais de 2 anos" in markdown.processos_achados(d)
    lista = captura.processos(esc.banco, esc.ana, "parados")
    assert n(2) in markdown.processos_achados(lista)
    captura.trazer(esc.banco, esc.ana, {"clientes": ["MARIA", "ROSA"], "numeros": [n(2)]})
    assert clientes(esc) == ["MARIA", "ROSA"]
    with pytest.raises(Invalido):
        captura.processos(esc.banco, esc.ana, "outra")


def test_contagem_concorda():
    assert conta(1, "processo") == "1 processo" and conta(2, "processo") == "2 processos"
    assert conta(0, "publicação", "publicações") == "0 publicações"
