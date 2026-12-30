"""IAs que trabalham: acesso mínimo, fila, regras e precedentes da casa (R-134 a R-140)."""

from datetime import timedelta

import pytest
from conftest import Escritorio
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir

from prumo import (
    caderno,
    chegou,
    conexao,
    convites,
    db,
    escritorio,
    fluxos,
    markdown,
    precedentes,
    trabalho,
)
from prumo.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from prumo.relogio import hoje

NUMERO = "0801234-56.2025.8.20.0001"
SENTENCA = (
    f"Processo {NUMERO}. SENTENÇA. Ante o exposto, JULGO IMPROCEDENTE o pedido de indenização "
    "por danos morais decorrentes de negativação indevida, com resolução do mérito."
)
PADRAO = r"julgo (improcedente|parcialmente)"
OUTRO = {"titulo": "Outro caso", "responsavel": "Bruno", "controlador": "Dora"}
INSTRUCOES = "Análise do recurso e mensagem ao cliente, com estes dois títulos."


def ia(esc: Escritorio, **campos) -> dict:
    dados = {"nome": esc.robo.nome, "papel": "ia", **campos}
    return escritorio.montar_equipe(esc.banco, esc.ana, [dados], confirmar=True)["ias"][0]


def regra(esc: Escritorio, quem: str | None = "Agente do Escritório", **mais) -> dict:
    return fluxos.salvar(
        esc.banco,
        esc.dora,
        mais.pop("quando", PADRAO),
        INSTRUCOES,
        quem,
        nome=mais.pop("nome", "Sentença desfavorável"),
        confirmar=mais.pop("confirmar", True),
        **mais,
    )


def publicar(esc: Escritorio, teor: str = SENTENCA, dias: int = 0, quem=None) -> dict:
    dia = (hoje() - timedelta(days=dias)).isoformat()
    return chegou.registrar_publicacao(esc.banco, quem or esc.dora, {"teor": teor, "data": dia})


def tarefas(esc: Escritorio, quem=None) -> list[dict]:
    return conexao.onde_estamos(esc.banco, quem or esc.robo)["minhas_tarefas"]


def dar_tarefa(esc: Escritorio, caso: str, o_que: str = "Minutar") -> dict:
    return caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": o_que, "quem": esc.robo.pessoa_id, "caso": caso}
    )


# ---------------------------------------------------------------- o critério da semana


async def test_cenario_b_do_comeco_ao_fim(esc: Escritorio):
    """A controladora cria a regra, a sentença chega, a IA faz e o advogado aprova."""
    _, caso, _ = esc.caso_completo()
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["dora"]) as dora:
            pedido = {
                "nome": "Sentença desfavorável",
                "quando": PADRAO,
                "instrucoes": INSTRUCOES,
                "quem": "Agente do Escritório",
            }
            ensaio = (await dora.call_tool("fluxos", pedido)).content[0].text
            assert "Nada foi gravado" in ensaio
            await dora.call_tool("fluxos", {**pedido, "confirmar": True})
            r = await dora.call_tool(
                "registrar",
                {"tipo": "publicacao", "campos": {"teor": SENTENCA, "data": hoje().isoformat()}},
            )
            assert "para Agente do Escritório" in r.content[0].text
            assert "Já abriu 1 vez" in (await dora.call_tool("fluxos", {})).content[0].text

        # o prazo do recurso continua por fora: a publicação ainda espera uma pessoa
        assert len(conexao.onde_estamos(esc.banco, esc.dora)["chegou"]) == 1

        async with Client(url, auth=esc.tokens["robo"]) as robo:
            caixa = (await robo.call_tool("onde_estamos", {})).content[0].text
            assert "trabalha sozinha" in caixa and "Bruno Costa" in caixa
            tarefa = tarefas(esc)[0]["id"]
            assert tarefa in caixa
            pego = (await robo.call_tool("pegar_trabalho", {"id": tarefa})).content[0].text
            assert INSTRUCOES in pego and "JULGO IMPROCEDENTE" in pego
            await robo.call_tool(
                "entregar",
                {"id": tarefa, "texto": "# Análise do recurso\n\n# Mensagem ao cliente\n\nOi."},
            )
            assert tarefas(esc) == []  # espera uma pessoa: não é mais fila

    conferir = conexao.onde_estamos(esc.banco, esc.bruno)["para_conferir"]
    assert len(conferir) == 1
    feito = trabalho.conferir(esc.banco, esc.bruno, conferir[0]["id"], True)
    assert "quem envia é uma pessoa" in feito["mensagem"]
    with pytest.raises(NaoEncontrado):  # aprovou, o acesso ao caso acabou
        caderno.ler(esc.banco, esc.robo, caso["id"])


# ---------------------------------------------------------------- cadastro (R-134)


def test_ia_tem_quem_responda_por_ela(esc: Escritorio):
    novo = {"nome": "Triadora", "papel": "ia", "faz": "Organiza o que chega"}
    with pytest.raises(Invalido, match="Quem responde"):
        ia(esc, **novo)
    for quem in ("Caio", "Agente do Escritório"):
        with pytest.raises(Invalido, match="não pode responder"):
            ia(esc, **novo, responsavel=quem)
    with pytest.raises(Invalido, match="chamada"):
        ia(esc, nome="Bruno Costa", responsavel="Ana", faz="x")
    with pytest.raises(SemPermissao):
        escritorio.montar_equipe(esc.banco, esc.bruno, [{**novo, "responsavel": "Bruno"}], True)
    assert ia(esc, **novo, responsavel="Bruno")["situacao"] == "nova"
    assert ia(esc, **novo, responsavel="Bruno")["situacao"] == "igual"


def test_ensaia_ia_junto_com_quem_responde_por_ela(esc: Escritorio):
    equipe = [
        {"nome": "Gil Souza", "papel": "advogado"},
        {"nome": "Triadora", "papel": "ia", "responsavel": "Gil Souza", "faz": "Organiza"},
    ]
    r = escritorio.montar_equipe(esc.banco, esc.ana, equipe)
    assert r["ias"][0]["responsavel"] == "Gil Souza" and not r["confirmado"]
    escritorio.montar_equipe(esc.banco, esc.ana, equipe, confirmar=True)
    nomes = {p["nome"]: p for p in convites.equipe(esc.banco, esc.ana)}
    assert nomes["Triadora"]["ia"]["responsavel"] == "Gil Souza"


def test_ia_sem_responsavel_nao_recebe_trabalho(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    with db.transacao(esc.banco) as con:
        con.execute("DELETE FROM ia")
    with pytest.raises(Invalido, match="Ninguém responde"):
        dar_tarefa(esc, caso["id"])
    with pytest.raises(Invalido, match="Ninguém responde"):
        convites.convidar(esc.banco, esc.ana, esc.robo.pessoa_id)


def test_convite_da_ia_vai_a_quem_responde_e_cai_junto(esc: Escritorio):
    c = convites.convidar(esc.banco, esc.ana, esc.robo.pessoa_id)
    assert "Oi, Bruno" in c["mensagem"] and "Agente do Escritório" in c["mensagem"]
    r = convites.tirar_acesso(esc.banco, esc.ana, esc.bruno.pessoa_id)
    assert "Agente do Escritório" in r["mensagem"]
    with db.leitura(esc.banco) as con:
        vivos = con.execute(
            "SELECT count(*) AS n FROM token WHERE pessoa_id = ? AND revogado_em IS NULL",
            (esc.robo.pessoa_id,),
        ).fetchone()
    assert vivos["n"] == 0


# ---------------------------------------------------------------- acesso mínimo (R-135)


def test_ia_so_ve_os_casos_das_tarefas_abertas(esc: Escritorio):
    cliente, caso, processo = esc.caso_completo()
    outro = caderno.registrar(
        esc.banco,
        esc.bruno,
        "caso",
        {**OUTRO, "cliente": cliente["id"]},
    )
    for nota in (cliente, caso, processo, outro):
        with pytest.raises(NaoEncontrado):
            caderno.ler(esc.banco, esc.robo, nota["id"])
    assert caderno.buscar(esc.banco, esc.robo, tipo="caso")["itens"] == []

    t = dar_tarefa(esc, caso["id"])
    for nota in (cliente, caso, processo):
        assert caderno.ler(esc.banco, esc.robo, nota["id"])
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.robo, outro["id"])

    r = trabalho.entregar(esc.banco, esc.robo, t["id"], texto="Minuta.")
    trabalho.conferir(esc.banco, esc.bruno, r["id"], True)
    for nota in (cliente, caso, processo):
        with pytest.raises(NaoEncontrado):
            caderno.ler(esc.banco, esc.robo, nota["id"])


def test_ia_nao_amplia_o_proprio_acesso(esc: Escritorio):
    cliente, caso, _ = esc.caso_completo()
    outro = caderno.registrar(
        esc.banco,
        esc.bruno,
        "caso",
        {**OUTRO, "cliente": cliente["id"]},
    )
    ia(esc, triagem=True)  # com a triagem ela conhece os casos, o que facilitaria o desvio
    t = dar_tarefa(esc, caso["id"])
    eu = {"o_que": "x", "quem": esc.robo.pessoa_id, "caso": outro["id"]}
    with pytest.raises(SemPermissao, match="a si mesma"):
        caderno.registrar(esc.banco, esc.robo, "tarefa", eu)
    with pytest.raises(SemPermissao, match="próprios prazos internos"):
        caderno.atualizar(esc.banco, esc.robo, t["id"], 1, {"caso": outro["id"]})
    r = trabalho.entregar(esc.banco, esc.robo, t["id"], texto="Minuta.")
    trabalho.conferir(esc.banco, esc.bruno, r["id"], True)
    versao = caderno.ler(esc.banco, esc.robo, t["id"])["versao"]
    with pytest.raises(SemPermissao, match="próprios prazos internos"):
        caderno.atualizar(esc.banco, esc.robo, t["id"], versao, {"situacao": "fazendo"})


def test_ia_nunca_entra_em_caso_sigiloso(esc: Escritorio):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    with pytest.raises(Invalido, match="não enxergaria"):
        dar_tarefa(esc, caso["id"])
    regra(esc)
    publicar(esc, quem=esc.bruno)
    # o pedido não se perde: fica com quem responde pelo caso
    assert tarefas(esc) == [] and len(tarefas(esc, esc.bruno)) == 1


# ---------------------------------------------------------------- fila (R-136)


def test_tarefa_volta_a_fila_quando_respondem(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    t = dar_tarefa(esc, caso["id"])
    trabalho.pegar(esc.banco, esc.robo, t["id"])
    caderno.registrar(
        esc.banco,
        esc.robo,
        "comentario",
        {"sobre": t["id"]},
        corpo_md="@Bruno Costa falta o contrato.",
    )
    versao = caderno.ler(esc.banco, esc.robo, t["id"])["versao"]
    caderno.atualizar(esc.banco, esc.robo, t["id"], versao, {"situacao": "aguardando"})
    assert tarefas(esc) == []
    assert any(
        x["motivo"] == "mencao" for x in conexao.onde_estamos(esc.banco, esc.bruno)["novidades"]
    )
    caderno.registrar(
        esc.banco, esc.bruno, "comentario", {"sobre": t["id"]}, corpo_md="Anexei agora."
    )
    assert [x["id"] for x in tarefas(esc)] == [t["id"]]


def test_avisa_quando_a_ia_para(esc: Escritorio, monkeypatch):
    def avisos_de(quem):
        return [a for a in conexao.onde_estamos(esc.banco, quem)["alertas"] if "A IA " in a]

    _, caso, _ = esc.caso_completo()
    dar_tarefa(esc, caso["id"])
    assert avisos_de(esc.bruno) == []  # acabou de receber
    monkeypatch.setenv("PRUMO_HOJE", (hoje() + timedelta(days=3)).isoformat())
    assert "1 trabalho na fila" in avisos_de(esc.bruno)[0]
    assert avisos_de(esc.carla) == []


# ---------------------------------------------------------------- regras (R-137 a R-139)


def test_regra_ensaia_antes_e_recusa_o_que_nao_serve(esc: Escritorio):
    esc.caso_completo()
    publicar(esc)
    publicar(esc, f"Processo {NUMERO}. Intime-se para réplica.")
    ensaio = regra(esc, confirmar=False)
    assert (ensaio["olhadas"], ensaio["total"]) == (2, 1)
    assert all(x["do_prumo"] for x in fluxos.listar(esc.banco, esc.dora)["fluxos"])
    for ruim in ("(", ".*", ""):
        with pytest.raises(Invalido):
            regra(esc, quando=ruim)
    with pytest.raises(Invalido, match="pessoa"):
        regra(esc, quem_confere=esc.robo.pessoa_id)
    with pytest.raises(SemPermissao):
        fluxos.salvar(esc.banco, esc.bruno, "x", "y")
    with pytest.raises(SemPermissao):
        fluxos.listar(esc.banco, esc.robo)
    # criar depois não pede nada sobre o que já tinha chegado
    regra(esc)
    assert tarefas(esc) == []


def test_regra_dispara_uma_vez_e_para_quando_pausado(esc: Escritorio):
    esc.caso_completo()
    regra(esc)
    publicar(esc)
    with pytest.raises(Conflito):
        publicar(esc)
    assert len(tarefas(esc)) == 1
    publicar(esc, SENTENCA + " Custas pelo autor.", dias=40)  # carga antiga não vira trabalho
    assert len(tarefas(esc)) == 1
    fluxos.ligar(esc.banco, esc.dora, "Sentença desfavorável", False)
    publicar(esc, SENTENCA + " Publique-se.")
    assert len(tarefas(esc)) == 1
    fluxos.ligar(esc.banco, esc.dora, "Sentença desfavorável", True)
    publicar(esc, SENTENCA + " Registre-se.")
    assert len(tarefas(esc)) == 2


def test_regra_sem_acento_e_sem_quem_vai_ao_responsavel(esc: Escritorio):
    esc.caso_completo()
    regra(esc, None, quando="sentenca", quem_confere="Dora")
    publicar(esc)
    assert len(tarefas(esc, esc.bruno)) == 1


def test_regra_espera_a_publicacao_ganhar_caso(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    regra(esc)
    r = publicar(esc, "SENTENÇA sem número. Julgo improcedente o pedido.")
    assert tarefas(esc) == []
    chegou.triar(esc.banco, esc.dora, r["id"], "ciencia", {"processo": processo["id"]}, "Ciente.")
    assert len(tarefas(esc)) == 1


def test_regra_com_defeito_nao_impede_a_publicacao(esc: Escritorio, monkeypatch):
    esc.caso_completo()
    regra(esc)

    def quebra(*_):
        raise RuntimeError("defeito")

    monkeypatch.setattr(fluxos, "_abrir", quebra)
    r = publicar(esc)
    assert any("não rodou" in a for a in r["alertas"])
    assert caderno.ler(esc.banco, esc.dora, r["id"])
    assert any("não rodou em" in a for a in conexao.onde_estamos(esc.banco, esc.dora)["alertas"])


def test_regra_amplo_demais_para_e_avisa(esc: Escritorio, monkeypatch):
    monkeypatch.setattr(fluxos, "MAX_POR_DIA", 2)
    esc.caso_completo()
    regra(esc)
    for i in range(3):
        publicar(esc, f"{SENTENCA} Evento {i}.")
    assert len(tarefas(esc)) == 2
    assert any("mais específico" in a for a in conexao.onde_estamos(esc.banco, esc.ana)["alertas"])


# ---------------------------------------------------------------- parecidas (R-140)


def test_parecidas_mostram_no_que_deu(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    antiga = publicar(esc, dias=20)
    prazo = chegou.triar(
        esc.banco,
        esc.dora,
        antiga["id"],
        "prazo",
        {
            "descricao": "Apelação",
            "data_fatal": (hoje() + timedelta(days=5)).isoformat(),
            "processo": processo["id"],
        },
    )
    trabalho.entregar(
        esc.banco,
        esc.bruno,
        prazo["id"],
        comprovante=True,
        link="https://pje.exemplo.jus.br/1",
        protocolado_em=(hoje() - timedelta(days=11)).isoformat(),
    )
    publicar(esc, f"Processo {NUMERO}. Designada audiência de conciliação para março.", dias=5)
    nova = publicar(esc, SENTENCA + " Sem custas.")
    r = precedentes.parecidas(esc.banco, esc.carla, nova["id"])
    assert [x["id"] for x in r["itens"]] == [antiga["id"]]
    assert r["itens"][0]["virou"] == "prazo de Apelação" and r["itens"][0]["levou"] == 9
    with pytest.raises(Invalido):
        precedentes.parecidas(esc.banco, esc.ana, processo["id"])


def test_parecidas_respeitam_o_sigilo(esc: Escritorio):
    _, _, processo = esc.caso_completo(sigiloso=True)
    antiga = publicar(esc, dias=20, quem=esc.bruno)
    chegou.triar(esc.banco, esc.bruno, antiga["id"], "ciencia", {}, "Cliente não quis recorrer.")
    nova = publicar(esc, SENTENCA.replace(NUMERO, "0809999-11.2025.8.20.0001"))
    assert precedentes.parecidas(esc.banco, esc.carla, nova["id"])["itens"] == []
    itens = precedentes.parecidas(esc.banco, esc.ana, nova["id"])["itens"]
    assert itens[0]["virou"] == "só ciência"


async def test_ferramentas_novas_respeitam_o_papel(esc: Escritorio):
    esc.caso_completo()  # com o escritório vazio, a recusa seria outra (R-187)
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            # rotina própria, sim; mandar na equipe, não (R-274)
            meu = {"quando": "toda segunda", "instrucoes": "Rever a pauta", "confirmar": True}
            assert "criado" in str((await bruno.call_tool("fluxos", meu)).content)
            for args in (
                {**meu, "quem": "Dora"},
                {**meu, "quando": "sentença"},
                {"leitura": "ver"},
            ):
                with pytest.raises(ToolError, match="controladoria"):
                    await bruno.call_tool("fluxos", args)


def test_desfavoravel_depende_do_lado_e_a_pessoa_fica_sabendo(esc: Escritorio):
    """Para quem defende o réu, ruim é a procedente: a regra pega toda sentença."""
    esc.caso_completo()
    ensaio = regra(esc, quando="Sentença desfavorável", confirmar=False)
    dito = markdown.ensaio_do_fluxo(ensaio)
    assert ensaio["quando"] == "Sentença" and "de que lado o cliente está" in dito
    regra(esc, quando="sentença desfavorável")
    publicar(esc, SENTENCA)
    tarefa = caderno.ler(esc.banco, esc.robo, tarefas(esc)[0]["id"])
    assert tarefa["titulo"].startswith("Sentença desfavorável")
    assert "Primeiro diga se é desfavorável ao nosso cliente" in tarefa["corpo_md"]
    assert INSTRUCOES in tarefa["corpo_md"]
    assert "de que lado" not in markdown.ensaio_do_fluxo(regra(esc, confirmar=False))
    with pytest.raises(Invalido, match="Falta o `quando`"):
        regra(esc, quando="desfavorável")


def test_quem_faz_e_confere_ouve_o_que_fazer(esc: Escritorio):
    with pytest.raises(Invalido) as erro:
        regra(esc, "Caio", quem_confere="Caio")
    assert "Deixe `quem_confere` vazio" in erro.value.como_texto()
