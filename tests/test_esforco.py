"""Onde o trabalho espera, quanto leva e quanto cada cliente exige (R-351 a R-355)."""

from datetime import date, timedelta

import pytest
from conftest import soltar_historico
from fastapi.testclient import TestClient
from test_relatorios import dia, linha, parte, reg, rel

from temis import (
    caderno,
    conexao,
    db,
    documentos,
    esforco,
    markdown,
    meu_painel,
    relatorios,
    trabalho,
    views,
)
from temis.acesso import Ator
from temis.config import Config
from temis.erros import Conflito, Invalido, SemPermissao
from temis.main import criar_app
from temis.relogio import hoje

LINK = "https://drive.google.com/file/d/abc"


def ler(esc, nota_id) -> dict:
    return caderno.ler(esc.banco, esc.ana, nota_id)["campos"]


def mudar(esc, nota_id, campos) -> None:
    versao = caderno.ler(esc.banco, esc.ana, nota_id)["versao"]
    caderno.atualizar(esc.banco, esc.ana, nota_id, versao, campos=campos)


def atrasar(esc, nota_id, dias: int, situacao: str | None = None) -> None:
    """Como se tivesse acontecido há tantos dias: a criação, ou a chegada a uma situação."""
    desloca = f"-{dias} days"
    with db.transacao(esc.banco) as con:
        if situacao is None:
            con.execute(
                "UPDATE nota SET criada_em = strftime('%Y-%m-%dT%H:%M:%S+00:00', criada_em, ?) "
                "WHERE id = ?",
                (desloca, nota_id),
            )
            return
        soltar_historico(con)
        con.execute(
            "UPDATE evento SET quando = strftime('%Y-%m-%dT%H:%M:%S+00:00', quando, ?) "
            "WHERE nota_id = ? AND json_extract(depois_json, '$.situacao') = ?",
            (desloca, nota_id, situacao),
        )


@pytest.fixture
def base(esc):
    cliente, caso, processo = esc.caso_completo()
    contrato = reg(
        *(esc, esc.ana, "contrato"),
        o_que="Cuidar da carteira",
        cliente=cliente["id"],
        abrange="carteira",
        honorarios="R$ 3.000 por mês",
        mensal=3000,
        situacao="assinado",
    )
    return {"cliente": cliente, "caso": caso, "processo": processo, "contrato": contrato}


def tarefa(esc, base, quem=None, **campos) -> dict:
    quem = quem or esc.bruno
    campos = {"o_que": "Escrever o parecer", "caso": base["caso"]["id"]} | campos
    return reg(esc, quem, "tarefa", quem=quem.pessoa_id, **campos)


def clientes(esc, ator=None, /, **p) -> dict:
    return rel(esc, ator or esc.ana, "clientes", **p)


# ---------------------------------------------------------------- horas


def test_a_entrega_pergunta_uma_vez_e_aceita_so_as_horas(esc, base):
    t = tarefa(esc, base)
    r = trabalho.entregar(esc.banco, esc.bruno, t["id"], link=LINK)
    assert "quanto tempo levou" in r["pergunte"]
    r = trabalho.entregar(esc.banco, esc.bruno, t["id"], horas=1.5)
    assert r["mensagem"] == "Anotado: 1,5 h em Escrever o parecer."
    r = trabalho.entregar(esc.banco, esc.bruno, t["id"], horas=2)  # é o total: não soma
    assert "(antes, 1,5 h)" in r["mensagem"] and ler(esc, t["id"])["horas"] == 2


def test_horas_junto_da_entrega_nao_perguntam(esc, base):
    t = tarefa(esc, base)
    r = trabalho.entregar(esc.banco, esc.bruno, t["id"], link=LINK, horas=3)
    assert "pergunte" not in r and ler(esc, t["id"])["horas"] == 3
    # a conexão caiu e a IA repetiu, agora com outra conta: não se perde
    trabalho.entregar(esc.banco, esc.bruno, t["id"], link=LINK, horas=4)
    assert ler(esc, t["id"])["horas"] == 4


def test_sem_contrato_ninguem_pergunta(esc):
    _, caso, _ = esc.caso_completo()
    t = tarefa(esc, {"caso": caso})
    assert "pergunte" not in trabalho.entregar(esc.banco, esc.bruno, t["id"], link=LINK)


def test_contrato_de_um_caso_so_pergunta_nele(esc):
    cliente, caso, _ = esc.caso_completo()
    outro = reg(esc, esc.bruno, "caso", titulo="Outra ação", cliente=cliente["id"])
    reg(esc, esc.ana, "contrato", o_que="Só a primeira", casos=[caso["id"]])
    dentro, fora = tarefa(esc, {"caso": caso}), tarefa(esc, {"caso": outro})
    assert "pergunte" in trabalho.entregar(esc.banco, esc.bruno, dentro["id"], link=LINK)
    assert "pergunte" not in trabalho.entregar(esc.banco, esc.bruno, fora["id"], link=LINK + "d")


def test_so_horas_no_que_nao_foi_entregue_nao_conclui(esc, base):
    t = tarefa(esc, base)
    with pytest.raises(Invalido, match="Falta o que entregar"):
        trabalho.entregar(esc.banco, esc.bruno, t["id"], horas=2)
    assert "horas" not in ler(esc, t["id"])


def test_hora_de_prazo_no_comprovante_e_de_audiencia_depois(esc, base):
    p = reg(
        *(esc, esc.bruno, "prazo"),
        descricao="Contestação",
        processo=base["processo"]["id"],
        data_fatal=dia(5),
    )
    texto = "0801234-56.2025.8.20.0001"
    trabalho.entregar(esc.banco, esc.bruno, p["id"], link=LINK, comprovante=True, texto=texto)
    trabalho.entregar(esc.banco, esc.bruno, p["id"], horas=6)
    assert ler(esc, p["id"])["horas"] == 6 and ler(esc, p["id"])["situacao"] == "cumprido"
    c = reg(esc, esc.bruno, "compromisso", o_que="Audiência", quando=f"{dia(-1)}T09:00")
    r = trabalho.entregar(esc.banco, esc.bruno, c["id"], horas=2.5)
    assert r["mensagem"] == "Anotado: 2,5 h em Audiência."


def test_so_quem_fez_ou_quem_cuida_diz_as_horas(esc, base):
    t = tarefa(esc, base)
    trabalho.entregar(esc.banco, esc.bruno, t["id"], link=LINK)
    with pytest.raises(SemPermissao, match="Bruno"):
        trabalho.entregar(esc.banco, esc.carla, t["id"], horas=1)
    trabalho.entregar(esc.banco, esc.dora, t["id"], horas=1)


def test_ia_que_trabalha_sozinha_nao_informa_horas(esc, base):
    ator = Ator("pes_x", "Robô", "agente", "prepara", "ia")
    with pytest.raises(SemPermissao, match="não conta as dela"):
        esforco.conferir(ator, {"horas": 2}, {})
    esforco.conferir(ator, {"horas": 2, "o_que": "x"}, {"horas": 2})  # não mexeu nelas


# ---------------------------------------------------------------- onde espera


def test_o_gargalo_e_onde_se_espera_e_nao_onde_se_trabalha(esc, base):
    entregue = tarefa(esc, base, quem=esc.bruno, o_que="Parecer")
    trabalho.entregar(esc.banco, esc.bruno, entregue["id"], link=LINK, revisor="Ana")
    with db.leitura(esc.banco) as con:
        doc = trabalho.entregas_de(con, esc.ana, entregue["id"], "entrega")[0]
    atrasar(esc, doc["id"], 9)
    fazendo = tarefa(esc, base, o_que="Peça longa")
    trabalho.pegar(esc.banco, esc.bruno, fazendo["id"])
    atrasar(esc, fazendo["id"], 40, "fazendo")
    folgada = tarefa(esc, base, o_que="Para o mês que vem", ate_quando=dia(30))
    atrasar(esc, folgada["id"], 60)
    r = rel(esc, esc.ana, "equipe")
    etapas = {x[0]: x[1:] for x in parte(r, "Onde o trabalho espera agora")}
    assert etapas["Esperando conferência"] == (1, "9 dias", "9 dias", "Parecer")
    assert etapas["Fazendo"][:2] == (1, "40 dias")
    assert etapas["Ninguém começou"][0] == 1
    frase = "Onde mais se espera agora: esperando conferência (1 item, há 9 dias)."
    assert r["destaque"] == frase and frase in markdown.relatorio(r, "x")


def test_aprovado_sem_protocolo_e_travado_sao_etapas(esc, base):
    p = reg(
        *(esc, esc.bruno, "prazo"),
        descricao="Réplica",
        processo=base["processo"]["id"],
        data_fatal=dia(6),
    )
    trabalho.conferir(esc.banco, esc.dora, p["id"], True)
    r = trabalho.entregar(esc.banco, esc.bruno, p["id"], link=LINK, revisor="Ana")
    trabalho.conferir(esc.banco, esc.ana, r["id"], True)
    t = tarefa(esc, base, travou="Falta o laudo")
    assert t["id"]
    etapas = [x[0] for x in parte(rel(esc, esc.ana, "equipe"), "Onde o trabalho espera agora")]
    assert etapas == ["Aprovado, falta protocolar", "Travado"]


def test_quanto_leva_cada_etapa_e_as_devolucoes(esc, base):
    t = tarefa(esc, base, estimativa=2)
    atrasar(esc, t["id"], 10)
    trabalho.pegar(esc.banco, esc.bruno, t["id"])
    atrasar(esc, t["id"], 6, "fazendo")
    r = trabalho.entregar(esc.banco, esc.bruno, t["id"], link=LINK, revisor="Ana", horas=3)
    atrasar(esc, r["id"], 4)
    trabalho.conferir(esc.banco, esc.ana, r["id"], False, "Falta a data")
    r = trabalho.entregar(esc.banco, esc.bruno, t["id"], link=LINK, revisor="Ana")
    trabalho.conferir(esc.banco, esc.ana, r["id"], True)
    r = rel(esc, esc.ana, "equipe")
    (x,) = parte(r, "Quanto tempo leva, no período")
    d = dict(zip(esforco.QUANTO_LEVA, x, strict=True))
    assert d["Trabalho"] == "Tarefas" and d["Concluídos"] == 1
    assert (d["Até alguém pegar"], d["Fazendo"]) == ("4 dias", "2 dias")
    assert d["Esperando conferência"] == "4 dias" and d["Devoluções"] == 1
    assert d["Horas previstas e feitas"] == "2 h e 3 h" and d["Sem horas"] == 0


def test_trabalho_que_se_repete_ganha_linha(esc, base):
    for _ in range(3):
        t = reg(esc, esc.bruno, "tarefa", o_que="Relatório mensal", quem=esc.bruno.pessoa_id)
        conexao.concluir_tarefa(esc.banco, esc.bruno, t["id"])
    nomes = [x[0] for x in parte(rel(esc, esc.ana, "equipe"), "Quanto tempo leva, no período")]
    assert nomes == ["Tarefas", "Relatório mensal"]


def test_quem_nao_e_socio_ve_so_o_seu(esc, base):
    tarefa(esc, base, o_que="Do Bruno", travou="x")
    r = rel(esc, esc.carla, "equipe")
    assert not parte(r, "Onde o trabalho espera agora") and "Do Bruno" not in str(r)


# ---------------------------------------------------------------- entregue conta como feito


def test_entregue_a_conferir_conta_como_feito_no_periodo(esc, base):
    t = tarefa(esc, base)
    trabalho.entregar(esc.banco, esc.bruno, t["id"], link=LINK, revisor="Ana")
    r = rel(esc, esc.ana)
    assert [(x[1], x[-1]) for x in parte(r, "Tarefas feitas")] == [
        ("Escrever o parecer", "a conferir")
    ]
    assert linha(rel(esc, esc.ana, "equipe"), "Bruno Costa", "Por pessoa")["Tarefas feitas"] == 1


def test_conferencia_demorada_nao_muda_o_mes_nem_vira_atraso(esc, base):
    t = tarefa(esc, base, ate_quando=dia(-3))
    r = trabalho.entregar(esc.banco, esc.bruno, t["id"], link=LINK, revisor="Ana")
    atrasar(esc, r["id"], 5)
    trabalho.conferir(esc.banco, esc.ana, r["id"], True)
    assert parte(rel(esc, esc.ana, ate=dia(-4)), "Tarefas feitas")
    da_equipe = linha(rel(esc, esc.ana, "equipe"), "Bruno Costa", "Por pessoa")
    assert da_equipe["Tarefas feitas"] == 1 and da_equipe["Feitas com atraso"] == 0


def test_minuta_sem_protocolo_aparece_a_parte(esc, base):
    p = reg(
        *(esc, esc.bruno, "prazo"),
        descricao="Apelação",
        processo=base["processo"]["id"],
        data_fatal=dia(6),
    )
    trabalho.entregar(esc.banco, esc.bruno, p["id"], link=LINK, revisor="Ana")
    r = rel(esc, esc.ana)
    ((_, o_que, *_, detalhe),) = parte(r, "Minutas prontas, ainda sem protocolo")
    assert o_que == "Apelação" and detalhe.startswith("a conferir; vence em")
    assert not parte(r, "Prazos cumpridos")


# ---------------------------------------------------------------- por cliente


def mes_cheio() -> dict:
    """O mês passado, inteiro."""
    fim = hoje().replace(day=1) - timedelta(days=1)
    return {"de": fim.replace(day=1).isoformat(), "ate": fim.isoformat()}


def test_quanto_o_cliente_exige_e_quanto_rende_a_hora(esc, base):
    t = tarefa(esc, base, horas=6)
    conexao.concluir_tarefa(esc.banco, esc.bruno, t["id"])
    reg(
        *(esc, esc.bruno, "compromisso"),
        o_que="Audiência",
        quando=f"{dia(-1)}T09:00",
        caso=base["caso"]["id"],
    )
    r = clientes(esc, de=dia(-1))
    d = linha(r, "João da Silva")
    assert (d["Trabalhos"], d["Tarefas"], d["Compromissos"]) == (2, 1, 1)
    assert (d["Horas"], d["Sem horas"]) == ("6 h", 1)
    assert d["Por hora"].startswith("até R$ ")  # falta a hora da audiência
    assert d["Contrato"] == "R$ 3.000 por mês"


def test_mensalidade_segue_os_dias_e_a_vigencia(esc, base):
    def valor(**p) -> str:
        r = clientes(esc, **p)
        return linha(r, "João da Silva")["Honorários do período"]

    p = mes_cheio()
    ontem = reg(esc, esc.bruno, "compromisso", o_que="A", quando=f"{p['de']}T09:00",
                caso=base["caso"]["id"])  # fmt: skip
    assert ontem["id"] and valor(**p) == "R$ 3.000,00"
    de = date.fromisoformat(p["de"])
    assert valor(de=p["de"], ate=p["de"]) == f"R$ {_br(3000 / _dias_do_mes(de))}"
    mudar(esc, base["contrato"]["id"], {"fim": p["de"]})
    assert valor(**p) == f"R$ {_br(3000 / _dias_do_mes(de))}"


def _dias_do_mes(d: date) -> int:
    return ((d.replace(day=28) + timedelta(days=4)).replace(day=1) - d).days


def _br(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def test_sem_mensalidade_valem_as_parcelas_e_exito_fica_fora(esc, base):
    mudar(esc, base["contrato"]["id"], {"mensal": None})
    for natureza, valor in (("honorario_contratual", 900), ("honorario_exito", 50000)):
        reg(
            *(esc, esc.ana, "valor"),
            descricao=natureza,
            natureza=natureza,
            caso=base["caso"]["id"],
            valor=valor,
            data_prevista=dia(0),
            situacao="devido",
        )
    t = tarefa(esc, base, horas=3)
    conexao.concluir_tarefa(esc.banco, esc.bruno, t["id"])
    d = linha(clientes(esc), "João da Silva")
    assert (d["Honorários do período"], d["Por hora"]) == ("R$ 900,00", "R$ 300,00")


def test_valor_e_do_socio_e_o_relatorio_tambem_da_controladoria(esc, base):
    t = tarefa(esc, base, horas=3)
    conexao.concluir_tarefa(esc.banco, esc.bruno, t["id"])
    r = clientes(esc, esc.dora)
    assert "Por hora" not in r["colunas"] and "3.000" not in str(r)
    assert linha(r, "João da Silva")["Horas"] == "3 h"
    with pytest.raises(SemPermissao, match="sócios e da controladoria"):
        clientes(esc, esc.bruno)
    assert "clientes" not in relatorios.disponiveis(esc.bruno)
    with pytest.raises(Invalido, match="por cliente, e não por quem"):
        clientes(esc, quem="Bruno")


def test_ordem_por_horas_so_quando_a_maioria_tem(esc, base):
    outro = reg(esc, esc.ana, "cliente", nome="Célia Prado")
    for _ in range(3):
        t = reg(esc, esc.ana, "tarefa", o_que="Ligar", quem=esc.ana.pessoa_id, cliente=outro["id"])
        conexao.concluir_tarefa(esc.banco, esc.ana, t["id"])
    grande = tarefa(esc, base, horas=20)
    conexao.concluir_tarefa(esc.banco, esc.bruno, grande["id"])
    r = clientes(esc)
    assert parte(r, "")[0][0] == "Célia Prado" and "quantidade" in r["destaque"]
    for _ in range(3):
        t = tarefa(esc, base, horas=1)
        conexao.concluir_tarefa(esc.banco, esc.bruno, t["id"])
    r = clientes(esc)
    assert parte(r, "")[0][0] == "João da Silva" and "horas" in r["destaque"]


def test_documentos_cobrados_e_trabalho_interno(esc, base):
    reg(esc, esc.dora, "chegada", resumo="Ligação sem nome")
    documentos.link_de_envio(esc.banco, esc.bruno, base["caso"]["id"], "RG; CPF", canal="WhatsApp")
    r = clientes(esc)
    assert linha(r, "João da Silva")["Documentos cobrados"] == 2
    assert parte(r, "")[-1][0] == esforco.SEM_CLIENTE


# ---------------------------------------------------------------- no painel e na tela


def test_painel_do_socio_mostra_os_clientes(esc, base):
    t = tarefa(esc, base, horas=3)
    conexao.concluir_tarefa(esc.banco, esc.bruno, t["id"])
    p = meu_painel.ver(esc.banco, esc.ana)
    (b,) = [x for x in p["blocos"] if x["chave"] == "clientes"]
    assert b["itens"][0]["nome"] == "João da Silva" and b["itens"][0]["valor"] == "3 h"
    assert "João da Silva: 3 h (1 tarefa)" in markdown.painel(p)
    dela = meu_painel.ver(esc.banco, esc.dora)["blocos"]
    assert not [x for x in dela if x["chave"] == "clientes"]


def test_telas_e_planilha(esc, base, tmp_path):
    t = tarefa(esc, base, horas=3)
    conexao.concluir_tarefa(esc.banco, esc.bruno, t["id"])
    web = TestClient(criar_app(Config(banco=esc.banco)))
    raiz = views.gerar(esc.banco, esc.ana, "caixa")["caminho"].removesuffix("/caixa")
    caixa = web.get(f"{raiz}/caixa").text
    assert "Clientes que mais exigem" in caixa and "tipo=clientes" in caixa
    pagina = web.get(f"{raiz}/relatorio", params={"tipo": "clientes"}).text
    assert "Em ordem de horas informadas" in pagina and "Por hora" in pagina
    pagina = web.get(f"{raiz}/relatorio", params={"tipo": "equipe"}).text
    assert "Quanto tempo leva, no período" in pagina
    csv = web.get(f"{raiz}/relatorio.csv", params={"tipo": "equipe"}).content.decode("utf-8-sig")
    assert "Devoluções" in csv and "Prazos cumpridos" in csv


def test_so_horas_em_prazo_dispensado_nao_reabre(esc, base):
    p = reg(
        *(esc, esc.bruno, "prazo"),
        descricao="Recurso",
        processo=base["processo"]["id"],
        data_fatal=dia(6),
    )
    trabalho.encerrar(esc.banco, esc.bruno, p["id"], "dispensado", "Acordo")
    trabalho.entregar(esc.banco, esc.bruno, p["id"], horas=1)
    assert ler(esc, p["id"])["situacao"] == "dispensado"
    with pytest.raises(Conflito):
        trabalho.entregar(esc.banco, esc.bruno, p["id"], link=LINK, horas=1)
