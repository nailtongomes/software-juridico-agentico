"""Triagem: do que trata a publicação e que prazos o texto traz (R-202 a R-204, R-207)."""

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_diario import item, oab
from test_ias import publicar, regra
from test_mcp import servir, texto

from pauta import chegou, conexao, db, diario, markdown, painel, regras, triagem
from pauta.erros import Conflito, Invalido, SemPermissao

HOJE = "2026-03-12"
LONGA = "Relatório do feito e das provas. " * 200


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", HOJE)


def rotulo(teor: str) -> str:
    return triagem.ler(teor).rotulo


@pytest.mark.parametrize(
    ("teor", "esperado"),
    [
        # os exemplos da issue 21
        (
            "DESPACHO. O réu juntou decisão e o acórdão citado diz: 'HOMOLOGO O ACORDO firmado "
            "entre as partes'. Intime-se para réplica em 15 dias.",
            "fala em 15 dias",
        ),
        (
            "Relatório. A parte ré cita ementa 'JULGO PROCEDENTE o pedido de revisão' em caso "
            "análogo. Ante o exposto, JULGO IMPROCEDENTES os pedidos.",
            "sentença improcedente",
        ),
        (
            "CERTIDÃO. Certifico que decorreu o prazo sem manifestação da parte autora quanto à "
            "sentença.",
            "só andamento",
        ),
        # os da issue 22
        ("Não concedo a liminar pleiteada.", "liminar negada"),
        ("Defiro em parte a tutela de urgência.", "liminar concedida em parte"),
        ("Defiro a tutela de urgência para suspender a cobrança.", "liminar concedida"),
        ("Indefiro a tutela e defiro a gratuidade.", "liminar negada"),
        ("HOMOLOGO os cálculos apresentados pela contadoria.", "decisão"),
        (
            "HOMOLOGO a transação de fls. 120 e julgo extinto o processo.",
            "acordo homologado",
        ),
        (
            "Designo audiência de conciliação para 10/02/2027 às 14h30.",
            "audiência ou perícia em 10/02/2027 às 14h30",
        ),
        (
            "Cancelo a audiência designada; nova data será informada.",
            "audiência ou perícia cancelada",
        ),
        (
            "Redesigno a audiência do dia 10/02/2027 para 20/03/2027, às 9h.",
            "audiência ou perícia remarcada em 20/03/2027 às 9h",
        ),
        ("Determino o desarquivamento dos autos.", "voltou a andar"),
        ("Levantada a suspensão, prossiga-se.", "voltou a andar"),
        ("Arquivem-se os autos.", "fim do processo"),
        # os da issue 23
        ("Cite-se para contestar no prazo de 15 (quinze) dias úteis.", "fala em 15 dias úteis"),
        ("Prazo de 5 dias corridos para pagamento.", "fala em 5 dias corridos"),
        (
            "Manifestem-se no prazo de 10 dias, em dobro, por se tratar de litisconsortes com "
            "procuradores distintos.",
            "fala em 10 dias, em dobro",
        ),
        ("Apresente contestação no prazo legal.", "fala em prazo legal, sem número"),
        # manda fazer algo e não diz o prazo: nunca é "só andamento"
        ("Intime-se a parte agravada.", "manda fazer algo, sem prazo no texto"),
        ("Expedida intimação para a parte autora.", "manda fazer algo, sem prazo no texto"),
        ("Diga a parte autora.", "manda fazer algo, sem prazo no texto"),
        ("Defiro a gratuidade. Intimem-se.", "decisão"),
        ("Não homologo o acordo de fls. 3.", "homologação negada"),
        ("Intimo o advogado para ciência da sentença.", "manda fazer algo, sem prazo no texto"),
        ("Manifeste-se a parte autora em 48h.", "fala em 48 horas"),
        ("Revogo a liminar anteriormente concedida.", "liminar revogada"),
        ("Rejeito os embargos de declaração.", "decisão"),
        (
            "Partes intimadas: processo incluído na sessão virtual de 10/03/2026 a 17/03/2026.",
            "audiência ou perícia",
        ),
        ("Juntada de petição.", "só andamento"),
        ("Conclusos para despacho.", "só andamento"),
        # o que parece prazo e não é
        ("Condeno o réu a 10 dias-multa.", "só andamento"),
        ("Manifeste-se em quinze dias.", "fala em 15 dias"),
        ("Cumpra-se em 48 horas.", "fala em 48 horas"),
        (
            "Condeno a restituir em dobro o valor. Intime-se para pagar em 15 dias.",
            "fala em 15 dias",
        ),
    ],
)
def test_do_que_trata(teor, esperado):
    assert rotulo(teor) == esperado


def test_sem_marca_olha_so_o_fim():
    assert rotulo("Julgo procedente o pedido. " + LONGA + "Vista às partes.") == (
        "manda fazer algo, sem prazo no texto, a conferir: só em citação ou fora do dispositivo "
        "(sentença procedente)"
    )
    assert rotulo(LONGA + "Julgo procedente o pedido.") == "sentença procedente"


def test_prazo_nunca_some():
    """Olhar menos texto não pode esconder prazo: fora do dispositivo, aparece com aviso."""
    antes = "Fica a parte intimada para contestar em 15 dias.\nAnte o exposto, defiro a gratuidade."
    assert rotulo(antes) == "fala em 15 dias (fora do dispositivo), decisão"
    citada = 'Intimado do teor: "Ante o exposto, JULGO IMPROCEDENTE o pedido inicial."'
    assert "a conferir: só em citação" in rotulo(citada)
    assert triagem.ler(citada).grupo != triagem.SO_ANDAMENTO
    # história do relatório não é ordem
    solto = f"O contrato dura 30 dias. {LONGA} Vista às partes."
    assert rotulo(solto).endswith("(30 dias)")
    velho = "Citado, o réu juntou papéis 20 dias depois. Ante o exposto, julgo extinto o feito."
    assert rotulo(velho) == "sentença de extinção"


# ---------------------------------------------------------------- as regras do escritório

NOSSA = {"regras": {"penhora": {"padrao": r"\bpenhora\b", "dias": 5}}}


def test_ensaiar_ativar_e_voltar(esc):
    esc.caso_completo()
    publicar(esc, "Defiro a penhora de valores nas contas do executado.")

    def sinal():
        return conexao.onde_estamos(esc.banco, esc.dora)["chegou"][0]["sinal"]

    antes = sinal()
    r = triagem.mudar_leitura(esc.banco, esc.dora, NOSSA)
    assert (r["olhadas"], r["mudam"]) == (1, 1) and "penhora" in r["exemplos"][0]["ficaria"]
    assert sinal() == antes and not triagem.ver(esc.banco, esc.dora)["da_casa"]

    triagem.mudar_leitura(esc.banco, esc.dora, NOSSA, True)
    assert sinal() == "fala em 5 dias úteis, penhora, decisão"
    d = triagem.ver(esc.banco, esc.ana)
    assert d["da_casa"] and d["por"] == "Dora Melo" and d["voltar"]["mudam"] == 1

    triagem.mudar_leitura(esc.banco, esc.ana, "padrao", True)
    assert sinal() == antes
    with db.leitura(esc.banco) as con:
        acoes = [
            x["acao"] for x in con.execute("SELECT acao FROM evento WHERE acao LIKE '%triagem%'")
        ]
    assert acoes == ["mudou as regras da triagem", "voltou à triagem padrão"]


def test_so_controladoria_e_socio(esc):
    for quem in (esc.bruno, esc.eva, esc.caio, esc.robo):
        with pytest.raises(SemPermissao):
            triagem.ver(esc.banco, quem)
        with pytest.raises(SemPermissao):
            triagem.mudar_leitura(esc.banco, quem, NOSSA, True)


def test_atualizar_o_pauta_avisa_e_nao_mexe_nas_da_casa(esc, monkeypatch):
    triagem.mudar_leitura(esc.banco, esc.dora, NOSSA, True)
    assert not any("triagem" in a for a in painel.ver(esc.banco, esc.ana)["alertas"])
    novo = triagem.montar(triagem.PADRAO_JSON.replace('"versao": 1', '"versao": 2', 1))
    monkeypatch.setattr(triagem, "PADRAO", novo)
    assert any("triagem padrão" in a for a in conexao.onde_estamos(esc.banco, esc.dora)["alertas"])
    assert not any("triagem" in a for a in conexao.onde_estamos(esc.banco, esc.bruno)["alertas"])
    d = triagem.ver(esc.banco, esc.dora)
    assert d["mudou_o_padrao"] and d["regras"]["regras"][0]["nome"] == "penhora"
    triagem.mudar_leitura(esc.banco, esc.dora, "manter")
    assert not any("triagem" in a for a in conexao.onde_estamos(esc.banco, esc.dora)["alertas"])


@pytest.mark.parametrize(
    "mudar",
    [
        {"regras": {"x": {"padrao": "("}}},
        {"regras": {"x": {"padrao": "a*"}}},  # pega tudo
        {"regras": {"x": {"padrao": "(?<!nao )defiro"}}},  # o RE2 não tem
        {"regras": {"x": {"exceto": "y"}}},
        {"regras": {"x": {"padrao": "y", "dias": 900}}},
        {"regras": {"não existe": None}},
        {"ultimas_letras": 10},
        {"outra": 1},
        {},
    ],
)
def test_regra_ruim_e_recusada(esc, mudar):
    with pytest.raises(Invalido):
        triagem.mudar_leitura(esc.banco, esc.dora, mudar, True)
    assert not triagem.ver(esc.banco, esc.dora)["da_casa"]


def test_regra_da_casa_nao_esconde_prazo_e_o_ensaio_avisa_o_que_perde(esc):
    publicar(esc, "Manifeste-se em 15 dias.")
    publicar(esc, "Apresente contestação no prazo legal. Autos 2.")
    r = triagem.mudar_leitura(esc.banco, esc.dora, {"prazo_legal": {"padrao": "nunca aparece"}})
    assert (r["mudam"], r["perdem"]) == (1, 1) and r["exemplos"][0]["perde"]
    with pytest.raises(Conflito):
        triagem.mudar_leitura(esc.banco, esc.dora, "padrao")


async def test_pela_ia(esc):
    esc.caso_completo()
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["dora"]) as dora:
            assert "Como o Pauta lê" in texto(await dora.call_tool("regras", {"leitura": "ver"}))
            r = texto(await dora.call_tool("regras", {"leitura": NOSSA}))
            assert "Ensaio: nada mudou" in r
            r = await dora.call_tool("regras", {"leitura": NOSSA, "confirmar": True})
            assert "Valendo" in texto(r)
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            with pytest.raises(ToolError):
                await bruno.call_tool("regras", {"leitura": "ver"})


# ---------------------------------------------------------------- regras e diário


def test_regra_olha_so_o_dispositivo(esc):
    esc.caso_completo()
    regra(esc, quando="homologo o acordo")
    numero = "Processo 0801234-56.2025.8.20.0001. "
    citado = numero + "O acórdão diz: 'HOMOLOGO O ACORDO firmado entre as partes'. Réplica."
    publicar(esc, citado)
    assert not conexao.onde_estamos(esc.banco, esc.robo)["minhas_tarefas"]
    assert not any("deixou de pedir" in a for a in painel.ver(esc.banco, esc.ana)["alertas"])

    assert regra(esc, quando="homologo o acordo")["pegaria"] == 0
    assert regras.listar(esc.banco, esc.dora)["regras"][0]["vezes"] == 0


def test_regra_pelo_nome_do_que_o_pauta_reconhece(esc):
    esc.caso_completo()
    numero = "Processo 0801234-56.2025.8.20.0001. "
    regra(esc, quando="Sentença Improcedente", nome="")
    # a palavra aparece, mas a publicação não é uma sentença
    publicar(esc, numero + "Manifeste-se sobre a sentença improcedente juntada, em 5 dias.")
    assert regras.listar(esc.banco, esc.dora)["regras"][0]["vezes"] == 0
    publicar(esc, numero + "SENTENÇA. Ante o exposto, julgo improcedente o pedido.")
    (x,) = regras.listar(esc.banco, esc.dora)["regras"]
    assert (x["nome"], x["vezes"]) == ("Sentença Improcedente", 1)
    # grupo e prazo também têm nome; e o que não pega nada mostra o que existe
    assert regra(esc, quando="sentença", confirmar=False)["pegaria"] == 1
    assert regra(esc, quando="com prazo no texto", confirmar=False)["pegaria"] == 1
    ensaio = markdown.ensaio_da_regra(regra(esc, quando="sentença ruim", confirmar=False))
    assert "pegaria 0" in ensaio and "sentença improcedente" in ensaio
    ensaio = markdown.ensaio_da_regra(regra(esc, quando="liminar negada", confirmar=False))
    assert "só não saiu nenhuma" in ensaio and "Talvez" not in ensaio


def test_diario_sem_texto_nao_entra_na_fila_nem_some(esc):
    oab(esc, esc.bruno, "RN 2002")
    r = {"novas": 0, "repetidas": 0, "falhas": []}
    lote = [(item(1, "h"), "OAB"), (item(2, "..."), "OAB"), (item(3, "Cite-se."), "OAB")]
    diario.guardar(esc.banco, esc.dora, lote, r)
    assert (r["novas"], r["vazias"], r["falhas"]) == (1, 2, [])
    with db.leitura(esc.banco) as con:
        assert diario.sem_texto(con) == ["0809999-11.2025.8.20.0001"]
        assert len(chegou.pendentes(con, esc.dora)) == 1
    diario.guardar(esc.banco, esc.dora, lote, r)  # lida de novo: não conta duas vezes
    assert r["vazias"] == 2


def test_advogado_nao_e_parte(esc):
    from pauta import achados

    x = item(1)
    x["destinatarios"] = [
        {"nome": "MARIA DE TESTE", "polo": "A"},
        {"nome": "Bruno Costa", "polo": "A"},
    ]
    x["destinatarioadvogados"] = [
        {"advogado": {"nome": "BRUNO COSTA", "numero_oab": "2002", "uf_oab": "RN"}}
    ]
    assert achados.ler_processo(x, {"RN 2002"}, False)["partes"] == "MARIA DE TESTE (A)"
    x["destinatarios"].pop(0)  # em causa própria: é parte
    assert achados.ler_processo(x, {"RN 2002"}, False)["partes"] == "Bruno Costa (A)"
