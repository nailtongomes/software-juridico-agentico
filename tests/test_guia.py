"""O norte da IA (R-185 a R-189): um passo por vez e a base inicial tirada do diário."""

import pytest
from conftest import soltar_historico
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_captura import _todas
from test_diario import item, oab
from test_mcp import servir, texto

from prumo import (
    achados,
    assentos,
    captura,
    conexao,
    conferencia,
    convites,
    db,
    diario,
    escritorio,
    fluxos,
    guia,
    importacao,
    markdown,
    pessoas,
    triagem,
)
from prumo.acesso import Ator
from prumo.erros import Conflito, Invalido, SemPermissao

HOJE = "2026-03-12"
ANTIGO = "2025-06-10"


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", HOJE)


def abertura(esc, quem) -> str:
    return markdown.onde_estamos(conexao.onde_estamos(esc.banco, quem), "Lima")


def usa(esc, quem, nome="Gmail"):
    conexao.registrar(esc.banco, quem, "ferramenta", campos={"nome": nome})


def passo(esc, quem=None):
    return (conexao.onde_estamos(esc.banco, quem or esc.ana)["passo"] or {}).get("id")


# ---------------------------------------------------------------- um passo de cada vez


def test_um_passo_por_vez_do_comeco_ao_fim(esc, monkeypatch):
    for q in (esc.ana, esc.bruno, esc.carla, esc.dora, esc.eva, esc.caio):
        with db.transacao(esc.banco) as con:
            con.execute("UPDATE token SET ultimo_uso = ? WHERE pessoa_id = ?", (HOJE, q.pessoa_id))
    a = abertura(esc, esc.ana)
    assert "(1 de 5): Seus processos" in a and "falta a OAB" in a
    assert "faça já a pergunta do passo" in a and "Sugira experimentar" not in a
    assert "Nunca peça senha" not in a  # só o passo de agora
    oab(esc, esc.ana, "RN 2002")
    assert "falta ler os últimos 45 dias" in abertura(esc, esc.ana)
    diario.marcar(esc.banco, "OAB RN 2002")
    assert passo(esc) == "sistema" and "cinco_anos" in abertura(esc, esc.ana)
    esc.caso_completo()  # a carteira existe, e a equipe já está conectada
    assert "(5 de 5): As IAs que trabalham com você" in abertura(esc, esc.ana)
    assentos.ocupar(esc.banco, esc.ana, "cadastro", "Muse")
    assert passo(esc) == "rotinas"
    fluxos.salvar(esc.banco, esc.ana, "todo dia 5", "Cobrar os honorários", confirmar=True)
    assert passo(esc) == "modelos"
    pasta = {"titulo": "Modelos e referências", "categoria": "pasta", "link": "https://d.exemplo/m"}
    conexao.registrar(esc.banco, esc.ana, "conhecimento", campos=pasta)
    # o essencial acabou: daqui em diante é oferta, sem número nem pressa
    a = abertura(esc, esc.ana)
    assert "Quando houver tempo" not in a and "Passo de agora" not in a  # o dia não tem oferta
    assert passo(esc) == "ferramentas" or passo(esc)
    usa(esc, esc.ana)
    assert "Usa: Gmail" in abertura(esc, esc.ana) and passo(esc) == "pastas"


def test_equipe_ja_gravada_so_pede_o_convite(banco):
    """Esperar todos conectarem prenderia o sócio; perguntar tudo de novo, também."""
    p = pessoas.criar_pessoa(banco, "Ana Lima", "socio", "ana@teste.adv.br")
    ana = Ator(p["id"], "Ana Lima", "socio", "total", "ia")
    pessoas.criar_token(banco, p["id"])

    def agora():
        return conexao.onde_estamos(banco, ana)["passo"]

    assert agora()["id"] == "publicacoes"
    eu = escritorio.montar_equipe(banco, ana, [{"nome": "Ana Lima", "oab": "RN 1001"}], True)
    assert eu["alertas"] == []  # é ela dizendo a própria OAB: nada a confirmar
    escritorio.pular(banco, ana, "publicacoes")
    escritorio.pular(banco, ana, "sistema")
    escritorio.pular(banco, ana, "planilha")
    assert (agora()["id"], agora()["n"], agora()["pagina"]) == ("equipe", 4, "equipe")
    time = [{"nome": "Bruno Costa", "papel": "advogado", "oab": "RN 2002"}]
    escritorio.montar_equipe(banco, ana, time, True)
    assert agora()["pagina"] == "convites" and "falta convidar: Bruno Costa" in agora()["detalhe"]
    assert "não pergunte de novo" in markdown.onde_estamos(conexao.onde_estamos(banco, ana), "L")
    convites.convidar_todos(banco, ana)
    assert agora()["id"] == "ias"
    assert "falta conectar: Bruno Costa" in markdown.montagem(escritorio.situacao(banco, ana))
    # o convite venceu sem uso: o passo volta sozinho
    with db.transacao(banco) as con:
        con.execute("UPDATE link SET expira_em = '2026-01-01T00:00:00+00:00'")
    assert agora()["id"] == "equipe"


def test_o_que_e_do_servidor_vai_num_recado_so(esc):
    falta = [
        conferencia.Item("aviso", "Falta X", "Faça X.", "pessoa"),
        conferencia.Item("aviso", "As cópias ficam só aqui", "PRUMO_Y no .env", "servidor"),
        conferencia.Item("aviso", "Nenhum processo", "Peça.", "passo"),
    ]
    dito = markdown.montagem(escritorio.situacao(esc.banco, esc.ana), falta)
    assert "Falta X. Faça X." in dito and "as cópias ficam só aqui" in dito
    assert "PRUMO_Y" not in dito and "Nenhum processo" not in dito and "prumo conferir" in dito


def test_agora_nao_volta_em_uma_semana_e_na_segunda_vez_nao(esc, monkeypatch):
    escritorio.pular(esc.banco, esc.ana, "publicacoes")
    assert passo(esc) == "sistema"
    with db.transacao(esc.banco) as con:
        soltar_historico(con)
        con.execute("UPDATE evento SET quando = '2026-01-01T00:00:00+00:00'")
    assert passo(esc) == "publicacoes"
    escritorio.pular(esc.banco, esc.ana, "publicacoes")
    with db.transacao(esc.banco) as con:
        soltar_historico(con)
        con.execute("UPDATE evento SET quando = '2026-01-01T00:00:00+00:00'")
    assert passo(esc) == "sistema"


def test_quem_nao_e_socio_so_conta_o_que_usa(esc):
    a = abertura(esc, esc.bruno)
    assert "O que você já usa" in a and "montar_escritorio" not in a
    usa(esc, esc.bruno, "nenhuma")
    a = abertura(esc, esc.bruno)
    assert passo(esc, esc.bruno) is None and "Usa:" not in a
    for q in (esc.carla, esc.dora, esc.eva, esc.caio):  # todo papel consegue responder
        assert passo(esc, q) == "ferramentas"
        usa(esc, q)
        assert passo(esc, q) is None
    assert passo(esc, esc.robo) is None  # IA do escritório não passa por isso
    assert not escritorio.situacao(esc.banco, esc.ana)["etapas"][4]["pronta"]  # cada um diz o seu


async def test_ferramenta_fora_da_fase_devolve_o_passo(esc):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as ana:
            antes = {f.name for f in await ana.list_tools()}
            with pytest.raises(ToolError, match="ainda está vazio.*Seus processos"):
                await ana.call_tool("painel")
            campos = {"nome": "Maria Alves"}
            await ana.call_tool("registrar", {"tipo": "cliente", "campos": campos})
            assert "Painel" in texto(await ana.call_tool("painel"))
            # a lista não muda: há aplicativo que guarda a da primeira conexão (D-91)
            assert {f.name for f in await ana.list_tools()} == antes


def test_fase_so_segura_o_que_nao_teria_sobre_o_que_agir(esc):
    for livre in ("registrar", "diario", "importar", "montar_escritorio", "agenda", "pendencias"):
        guia.exigir_fase(esc.banco, esc.ana, livre)
    usa(esc, esc.ana)
    with pytest.raises(Conflito, match="vazio"):
        guia.exigir_fase(esc.banco, esc.ana, "triar")
    esc.caso_completo()
    guia.exigir_fase(esc.banco, esc.ana, "triar")


def test_todo_passo_tem_como_conduzir(esc):
    for etapa in escritorio.ETAPAS:
        dito = guia.como(etapa)
        assert dito and "{papeis}" not in dito and "{glossario}" not in dito
    texto_ = markdown.montagem(escritorio.situacao(esc.banco, esc.ana))
    assert "Passo de agora: publicacoes" in texto_ and "**termos**" in texto_
    # só o passo de agora: os outros se pedem pelo nome
    assert guia.como("publicacoes") in texto_ and guia.como("sistema") not in texto_
    assert len(texto_) < 4_000


# ---------------------------------------------------------------- o que o texto mostra


@pytest.mark.parametrize(
    ("teor", "esperado"),
    [
        ("Intime-se para réplica no prazo de 15 (quinze) dias.", "fala em 15 dias"),
        (
            "Audiência de conciliação designada para 10/04/2027, às 9h.",
            "audiência ou perícia em 10/04/2027 às 9h",
        ),
        ("Ante o exposto, JULGO PROCEDENTE o pedido.", "sentença procedente"),
        ("ACORDAM os desembargadores em negar provimento ao recurso.", "acórdão"),
        ("Defiro a tutela. Prazo de 5 dias.", "fala em 5 dias, liminar concedida"),
        ("Arquivem-se os autos.", "fim do processo"),
        ("Juntada de petição do autor.", triagem.SO_ANDAMENTO),
    ],
)
def test_sinal_da_publicacao(teor, esperado):
    assert triagem.ler(teor).rotulo == esperado


@pytest.mark.parametrize(
    ("textos", "esperado"),
    [
        (("TRT21", "2ª Vara do Trabalho", "Ação"), "Trabalhista"),
        (("TRF5", "3ª Vara Federal", "Procedimento", "MARIA (A); INSS (P)"), "Previdenciário"),
        (("TJRN", "Vara Única", "Execução Fiscal"), "Tributário"),
        (("TJRN", "1ª Vara de Família", ""), "Família e sucessões"),
        (("TJRN", "3ª Vara Cível", None), "Cível"),
        (("TJRN", "Vara Única", ""), ""),
    ],
)
def test_area_pelo_nome(textos, esperado):
    assert achados.area(*textos) == esperado


PARTES = [{"nome": "MARIA", "polo": "A"}, {"nome": "BANCO", "polo": "P"}]


@pytest.mark.parametrize(
    ("teor", "esperado"),
    [
        ("Advogado do(a) AUTOR: FULANO - RN2002-A Advogado do(a) REU: OUTRO - SP99", "MARIA"),
        ("ADVOGADO do(a) AUTOR: OUTRO - SP99 ADVOGADO do(a) REU: FULANO - RN2002", "BANCO"),
        ("AUTOR: MARIA ADVOGADO(A): FULANO (OAB RN002002) RÉU: BANCO", "MARIA"),
        ("AUTOR: MARIA ADVOGADO(A): X (OAB SP99) RÉU: BANCO ADVOGADO(A): F (OAB RN2002)", "BANCO"),
        # todos os advogados juntos no fim: não dá para saber
        ("Apelante: Maria - Apelado: Banco - Advs: Fulano (OAB: 2002/RN) - X (OAB: 99/SP)", None),
        ("Intime-se o réu. Fulano, OAB/RN 2002.", None),
        ("AUTOR: MARIA ADVOGADO: FULANO (OAB RN22002)", None),  # outra OAB
    ],
)
def test_de_que_lado_estamos(teor, esperado):
    x = item(1, teor, destinatarios=PARTES, oabs=[("2002", "RN"), ("99", "SP")])
    assert achados.ler_processo(x, {"RN 2002"}, False)["provavel"] == esperado


# ---------------------------------------------------------------- a base inicial


def n(i: int) -> str:
    return f"08{i:05d}-11.2025.8.20.0001"


def historico(esc, *itens):
    oab(esc, esc.bruno, "RN 2002")
    captura.pedir_historico(esc.banco, esc.ana)
    alvo = next(j for j in _todas(esc) if j["de"] <= ANTIGO <= j["ate"])
    corpo = {k: alvo[k] for k in ("oab", "de", "ate")}
    captura.receber(esc.banco, esc.dora, **corpo, itens=list(itens), total=len(itens))


def antigo(i, autor, reu, teor="Intime-se.", **mais):
    partes = [{"nome": autor, "polo": "A"}, {"nome": reu, "polo": "P"}]
    base = {"numero": n(i), "data_disponibilizacao": ANTIGO, "destinatarios": partes}
    return item(i, teor, **{**base, **mais})


def clientes(esc):
    with db.leitura(esc.banco) as con:
        linhas = con.execute("SELECT titulo FROM nota WHERE tipo = 'cliente' AND arquivada = 0")
        return sorted(x["titulo"] for x in linhas)


def test_poucas_perguntas_resolvem_muitos_processos(esc):
    historico(
        esc,
        *(antigo(i, f"CLIENTE {i}", "BANCO GRANDE") for i in range(1, 6)),
        antigo(7, "JOANA", "LOJA", "Advogado do(a) AUTOR: FULANO - RN2002"),
        antigo(8, "EMPRESA X", "PEDRO"),
        antigo(9, "PEDRO", "", destinatarios=[{"nome": "PEDRO", "polo": "A"}]),
    )
    d = captura.processos(esc.banco, esc.ana)
    assert d["fora_da_carteira"] == 8 and d["com_cliente"] == 1
    assert [p["nome"] for p in d["provaveis"]] == ["JOANA", "PEDRO"]
    assert [(p["nome"], p["processos"]) for p in d["quem"]] == [("BANCO GRANDE", 5)]
    dito = markdown.processos_achados(d)
    assert "BANCO GRANDE: 5 processos" in dito and "Cível 8" in dito

    # uma resposta tira a parte contrária de cinco processos; nada entra sem a conferência
    respostas = {"contrarias": ["Banco Grande"], "provaveis": True}
    imp = captura.trazer_processos(esc.banco, esc.ana, respostas)
    assert clientes(esc) == [] and imp["resultado"]["entram"] == 8
    importacao.gravar(esc.banco, esc.ana, imp["id"])
    assert clientes(esc) == [*(f"CLIENTE {i}" for i in range(1, 6)), "JOANA", "PEDRO"]
    assert captura.processos(esc.banco, esc.ana)["fora_da_carteira"] == 0
    with pytest.raises(Invalido, match="Não há processo novo"):
        captura.trazer_processos(esc.banco, esc.ana)


def test_conferencia_velha_sai_quando_vem_resposta_nova(esc):
    historico(esc, antigo(1, "MARIA", "BANCO"))
    velha = captura.trazer_processos(esc.banco, esc.ana)
    assert velha["resultado"]["fora"] == 1
    nova = captura.trazer_processos(esc.banco, esc.ana, {"clientes": ["maria"]})
    assert nova["resultado"]["entram"] == 1
    assert [x["id"] for x in importacao.listar(esc.banco, esc.ana)] == [nova["id"]]


def test_resposta_errada_e_quem_nao_e_socio(esc):
    historico(esc, antigo(1, "MARIA", "BANCO"))
    for ruim in ({"clientes": ["NINGUÉM"]}, {"clientes": "MARIA"}, {"outro": 1}):
        with pytest.raises(Invalido):
            captura.trazer_processos(esc.banco, esc.ana, ruim)
    with pytest.raises(SemPermissao):
        captura.trazer_processos(esc.banco, esc.dora, {"clientes": ["MARIA"]})
    with db.leitura(esc.banco) as con:
        assert not con.execute("SELECT 1 FROM parte_dita").fetchone()


def test_segredo_de_justica_so_o_socio_ve(esc):
    historico(esc, antigo(1, "MARIA", "JOSÉ", "Tramita em segredo de justiça."))
    d = captura.processos(esc.banco, esc.dora)
    assert d["restritos"] == 1 and "MARIA" not in markdown.processos_achados(d)
    assert "MARIA" in markdown.processos_achados(captura.processos(esc.banco, esc.ana))


def test_publicacao_recente_vira_carteira_e_acha_o_seu_caso(esc):
    """O processo mais ativo é o que publicou agora: também entra, e a publicação vai com ele."""
    oab(esc, esc.bruno, "RN 2002")
    r = {"novas": 0, "repetidas": 0, "falhas": []}
    com_prazo = item(1, "Réplica em 15 dias.", numero=n(1))
    diario.guardar(esc.banco, esc.dora, [(com_prazo, "OAB RN 2002")], r)
    diario.guardar(esc.banco, esc.dora, [(item(2, "Vista.", numero=n(2)), "OAB RN 2002")], r)
    assert captura.processos(esc.banco, esc.ana)["com_cliente"] == 2
    a = abertura(esc, esc.dora)
    assert "[fala em 15 dias]" in a and a.index("15 dias]") < a.index("só andamento]")

    imp = captura.trazer_processos(esc.banco, esc.ana)
    feito = importacao.gravar(esc.banco, esc.ana, imp["id"])
    assert "2 publicações que esperavam destino" in feito["mensagem"]
    chegou_ = conexao.onde_estamos(esc.banco, esc.dora)["chegou"]
    assert len(chegou_) == 2 and all(x["processo"] and x["caso"] for x in chegou_)

    # desfazer solta as publicações, que continuam esperando destino
    r = importacao.desfazer(esc.banco, esc.ana, imp["id"])
    assert r["ficaram"] == 0 and clientes(esc) == []
    chegou_ = conexao.onde_estamos(esc.banco, esc.dora)["chegou"]
    assert len(chegou_) == 2 and not any(x["processo"] or x["caso"] for x in chegou_)


def test_escritorio_de_uma_pessoa_ja_sabe_quem_controla(banco):
    p = pessoas.criar_pessoa(banco, "Ana Lima", "socio", "ana@teste.adv.br")
    ana = Ator(p["id"], "Ana Lima", "socio", "total", "ia")
    tabela = "Número do processo,Nome do cliente\n0801234-56.2025.8.20.0001,Maria\n"
    imp = importacao.transcrever(banco, ana, "planilha", tabela)
    assert not imp["faltam"] and imp["ajustes"]["controlador"] == ana.pessoa_id


def test_muitas_publicacoes_viram_uma_conta(esc):
    oab(esc, esc.bruno, "RN 2002")
    r = {"novas": 0, "repetidas": 0, "falhas": []}
    lote = [
        (item(i, "Prazo de 5 dias." if i % 3 else "Vista.", numero=n(i)), "OAB RN 2002")
        for i in range(1, 13)
    ]
    diario.guardar(esc.banco, esc.dora, lote, r)
    a = abertura(esc, esc.dora)
    assert "e mais 4. Ao todo: 8 com prazo no texto, 4 só andamento" in a
